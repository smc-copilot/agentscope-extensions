"""HTTP client for AgentScope native Agent APIs.

Identity modes:
- ``forward_subject``: send the trusted principal as ``X-User-ID`` (direct API).
- ``gateway_service_account``: HTTP Basic; gateway injects ``X-User-ID`` from
  ``$remote_user``. Do not send a client ``X-User-ID``.

Callers must never pass a browser-supplied X-User-ID into this client.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Literal

import httpx

ErrorCode = Literal[
    "AGENTSCOPE_UNAVAILABLE",
    "AGENTSCOPE_TIMEOUT",
    "AGENTSCOPE_AUTH_FAILED",
]

NativeListState = Literal["ok", "forbidden", "unavailable", "invalid", "partial"]


@dataclass
class NativeListResult:
    """Classified ``GET /agent/`` outcome for the current viewer.

    An empty list, a refusal and an outage are three different answers; the
    caller must never collapse them into one.
    """

    state: NativeListState
    complete: bool
    # Projected records: id, name (from data.name), user_id, source, editable.
    agents: list[dict[str, Any]] = field(default_factory=list)
    visible_count: int | None = None


class AgentScopeError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_code: ErrorCode | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code


class AgentScopeClient:
    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 30.0,
        transport: httpx.BaseTransport | None = None,
        identity_mode: Literal[
            "forward_subject",
            "gateway_service_account",
        ] = "forward_subject",
        basic_user: str | None = None,
        basic_password: str | None = None,
        tls_verify: bool | str = True,
        origin: str | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._identity_mode = identity_mode
        self._origin = origin.rstrip("/") if origin else None
        auth: httpx.Auth | None = None
        if identity_mode == "gateway_service_account":
            if not basic_user or basic_password is None:
                raise ValueError(
                    "basic_user and basic_password required for "
                    "gateway_service_account mode"
                )
            auth = httpx.BasicAuth(basic_user, basic_password)
        self._client = httpx.Client(
            base_url=self._base_url,
            timeout=timeout,
            transport=transport,
            verify=tls_verify,
            auth=auth,
        )

    def close(self) -> None:
        self._client.close()

    def _headers(self, user_id: str, *, writing: bool = False) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        if self._identity_mode == "forward_subject":
            headers["X-User-ID"] = user_id
        if writing and self._origin:
            headers["Origin"] = self._origin
        return headers

    def _map_transport(self, exc: httpx.HTTPError) -> AgentScopeError:
        if isinstance(exc, httpx.TimeoutException):
            return AgentScopeError(
                f"AgentScope timeout: {exc}",
                status_code=504,
                error_code="AGENTSCOPE_TIMEOUT",
            )
        return AgentScopeError(
            f"AgentScope unavailable: {exc}",
            status_code=502,
            error_code="AGENTSCOPE_UNAVAILABLE",
        )

    def _raise_http(self, response: httpx.Response, *, action: str) -> None:
        if response.status_code in (401, 403):
            raise AgentScopeError(
                f"{action} auth failed: {response.status_code}",
                status_code=502,
                error_code="AGENTSCOPE_AUTH_FAILED",
            )
        if response.status_code >= 500:
            raise AgentScopeError(
                f"{action} upstream error: {response.status_code}",
                status_code=502,
                error_code="AGENTSCOPE_UNAVAILABLE",
            )
        if response.status_code >= 400:
            raise AgentScopeError(
                f"{action} failed: {response.text}",
                status_code=response.status_code,
            )

    def get_agent_schema_v2(self) -> dict[str, Any]:
        try:
            response = self._client.get(
                "/agent/schema/v2",
                headers={"Accept": "application/json"},
            )
        except httpx.HTTPError as exc:
            raise self._map_transport(exc) from exc
        if response.status_code >= 400:
            self._raise_http(response, action="schema v2")
        return response.json()

    def list_agents(
        self, user_id: str, *, require_complete: bool = False
    ) -> list[dict[str, Any]]:
        try:
            response = self._client.get(
                "/agent/",
                headers=self._headers(user_id),
            )
        except httpx.HTTPError as exc:
            raise self._map_transport(exc) from exc
        if response.status_code >= 400:
            self._raise_http(response, action="list agents")
        payload = response.json()
        if require_complete:
            entries = payload.get("agents")
            count = payload.get("total")
            if (
                not isinstance(entries, list)
                or type(count) is not int
                or count != len(entries)
            ):
                raise ValueError("native list incomplete")
        return list(payload.get("agents") or [])

    @staticmethod
    def _project_agent(record: dict[str, Any]) -> dict[str, Any] | None:
        """Minimal summary of one list record; no prompts, tools or sessions."""
        record_id = record.get("id")
        if not isinstance(record_id, str) or not record_id:
            return None
        data = record.get("data")
        data = data if isinstance(data, dict) else {}
        name = data.get("name")
        if not isinstance(name, str):
            name = record.get("name") if isinstance(record.get("name"), str) else None
        user_id = record.get("user_id")
        source = record.get("source")
        editable = record.get("editable")
        return {
            "id": record_id,
            "name": name,
            "user_id": str(user_id) if isinstance(user_id, str) else None,
            "source": str(source) if isinstance(source, str) else None,
            "editable": editable if isinstance(editable, bool) else None,
        }

    def list_agents_result(self, user_id: str) -> NativeListResult:
        """``GET /agent/`` with response validation and failure classification."""
        try:
            response = self._client.get(
                "/agent/",
                headers=self._headers(user_id),
            )
        except httpx.HTTPError:
            return NativeListResult(state="unavailable", complete=False)
        if response.status_code in (401, 403):
            return NativeListResult(state="forbidden", complete=False)
        if response.status_code >= 500:
            return NativeListResult(state="unavailable", complete=False)
        if response.status_code >= 400:
            return NativeListResult(state="invalid", complete=False)
        try:
            payload = response.json()
        except ValueError:
            return NativeListResult(state="invalid", complete=False)
        if not isinstance(payload, dict) or not isinstance(payload.get("agents"), list):
            return NativeListResult(state="invalid", complete=False)
        agents: list[dict[str, Any]] = []
        for item in payload["agents"]:
            if not isinstance(item, dict):
                return NativeListResult(state="invalid", complete=False)
            projected = self._project_agent(item)
            if projected is None:
                return NativeListResult(state="invalid", complete=False)
            agents.append(projected)
        total = payload.get("total")
        counted = isinstance(total, int) and not isinstance(total, bool)
        if counted and total != len(agents):
            return NativeListResult(state="partial", complete=False, agents=agents)
        return NativeListResult(
            state="ok",
            complete=True,
            agents=agents,
            visible_count=len(agents),
        )

    def create_agent(
        self,
        user_id: str,
        *,
        name: str,
        system_prompt: str = "You're a helpful assistant.",
    ) -> str:
        body = {"name": name, "system_prompt": system_prompt}
        try:
            response = self._client.post(
                "/agent/",
                headers=self._headers(user_id, writing=True),
                json=body,
            )
        except httpx.HTTPError as exc:
            raise self._map_transport(exc) from exc
        if response.status_code >= 400:
            self._raise_http(response, action="create agent")
        payload = response.json()
        agent_id = payload.get("agent_id")
        if not agent_id:
            raise AgentScopeError("create agent response missing agent_id")
        return str(agent_id)

    def delete_agent(self, user_id: str, agent_id: str) -> None:
        try:
            response = self._client.delete(
                f"/agent/{agent_id}",
                headers=self._headers(user_id, writing=True),
            )
        except httpx.HTTPError as exc:
            raise self._map_transport(exc) from exc
        if response.status_code == 404:
            return
        if response.status_code >= 400:
            self._raise_http(response, action="delete agent")

    def agent_visible(self, user_id: str, agent_id: str) -> bool:
        """Match list record ``id`` only (not nested ``data.id``)."""
        agents = self.list_agents(user_id)
        return any(str(agent.get("id") or "") == agent_id for agent in agents)

    def create_session(
        self,
        user_id: str,
        agent_id: str,
        *,
        workspace_id: str | None = None,
        name: str | None = None,
        knowledge_config: dict[str, Any] | None = None,
        chat_model_config: dict[str, Any] | None = None,
        fallback_chat_model_config: dict[str, Any] | None = None,
    ) -> str:
        body: dict[str, Any] = {"agent_id": agent_id}
        if workspace_id is not None:
            body["workspace_id"] = workspace_id
        if name is not None:
            body["name"] = name
        if knowledge_config is not None:
            body["knowledge_config"] = knowledge_config
        if chat_model_config is not None:
            body["chat_model_config"] = chat_model_config
        if fallback_chat_model_config is not None:
            body["fallback_chat_model_config"] = fallback_chat_model_config
        try:
            response = self._client.post(
                "/sessions/",
                headers=self._headers(user_id, writing=True),
                json=body,
            )
        except httpx.HTTPError as exc:
            raise self._map_transport(exc) from exc
        if response.status_code >= 400:
            self._raise_http(response, action="create session")
        payload = response.json()
        session_id = payload.get("session_id")
        if not session_id:
            raise AgentScopeError("create session response missing session_id")
        return str(session_id)

    def list_sessions(self, user_id: str, agent_id: str) -> list[dict[str, Any]]:
        """GET /sessions/?agent_id= and normalize ownership fields."""
        try:
            response = self._client.get(
                "/sessions/",
                headers=self._headers(user_id),
                params={"agent_id": agent_id},
            )
        except httpx.HTTPError as exc:
            raise self._map_transport(exc) from exc
        if response.status_code >= 400:
            self._raise_http(response, action="list sessions")
        payload = response.json()
        if isinstance(payload, list):
            rows = payload
        elif isinstance(payload, dict):
            rows = payload.get("sessions") or payload.get("items") or []
        else:
            rows = []
        listed: list[dict[str, Any]] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            session_id = row.get("session_id") or row.get("id")
            listed.append(
                {
                    "id": session_id,
                    "session_id": session_id,
                    "user_id": row.get("user_id"),
                    "agent_id": row.get("agent_id"),
                    "workspace_id": row.get("workspace_id"),
                }
            )
        return listed

    def get_session_status(
        self,
        user_id: str,
        session_id: str,
        *,
        agent_id: str,
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        """Probe native session status without mutating it."""
        deadline = (
            None if timeout_seconds is None else time.monotonic() + timeout_seconds
        )
        timeout_options: dict[str, Any] = {}
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AgentScopeError(
                    "session status timed out",
                    status_code=504,
                    error_code="AGENTSCOPE_TIMEOUT",
                )
            timeout_options["timeout"] = self._bounded_timeout(remaining)
        try:
            response = self._client.get(
                f"/sessions/{session_id}/status",
                headers=self._headers(user_id),
                params={"agent_id": agent_id},
                **timeout_options,
            )
        except httpx.HTTPError as exc:
            raise self._map_transport(exc) from exc
        if deadline is not None and time.monotonic() >= deadline:
            raise AgentScopeError(
                "session status timed out",
                status_code=504,
                error_code="AGENTSCOPE_TIMEOUT",
            )
        if response.status_code >= 400:
            self._raise_http(response, action="get session status")
        return response.json()

    def send_chat(
        self,
        user_id: str,
        agent_id: str,
        session_id: str,
        input_text: str,
        *,
        message_id: str | None = None,
    ) -> dict[str, Any]:
        """POST /chat/ with AgentScope ``ChatRequest`` user ``Msg`` shape."""
        msg: dict[str, Any] = {
            "name": "user",
            "role": "user",
            "content": [{"type": "text", "text": input_text}],
        }
        if message_id is not None:
            msg["id"] = message_id
        body = {
            "agent_id": agent_id,
            "session_id": session_id,
            "input": msg,
        }
        try:
            response = self._client.post(
                "/chat/",
                headers=self._headers(user_id, writing=True),
                json=body,
            )
        except httpx.HTTPError as exc:
            raise self._map_transport(exc) from exc
        if response.status_code >= 400:
            self._raise_http(response, action="send chat")
        return response.json()

    def _bounded_timeout(self, remaining: float) -> httpx.Timeout:
        """Cap every HTTP timeout phase at the remaining operation budget."""
        configured = self._client.timeout
        return httpx.Timeout(
            connect=min(configured.connect, remaining)
            if configured.connect is not None
            else remaining,
            read=min(configured.read, remaining)
            if configured.read is not None
            else remaining,
            write=min(configured.write, remaining)
            if configured.write is not None
            else remaining,
            pool=min(configured.pool, remaining)
            if configured.pool is not None
            else remaining,
        )

    def wait_input_result(
        self,
        user_id: str,
        session_id: str,
        message_id: str,
        *,
        agent_id: str,
        timeout_seconds: float = 120.0,
        poll_interval: float = 1.0,
    ) -> dict[str, Any]:
        """Poll ``GET /sessions/{session_id}/inputs/{message_id}/result``.

        Continues while state is ``unknown`` / ``reply`` / pending-class.
        Succeeds only on ``finished`` with a ``reply_id``. Other terminal
        states (exception / interrupt / finished without reply) raise.
        Timeout always raises ``AGENTSCOPE_TIMEOUT`` (never returns last poll).
        """
        deadline = time.monotonic() + timeout_seconds
        waiting_states = frozenset(
            {
                "pending",
                "started",
                "queued",
                "steering",
                "unknown",
                "reply",
            }
        )
        failure_states = frozenset(
            {
                "exception",
                "error",
                "failed",
                "interrupt",
                "interrupted",
                "cancelled",
                "canceled",
            }
        )
        while (remaining := deadline - time.monotonic()) > 0:
            try:
                response = self._client.get(
                    f"/sessions/{session_id}/inputs/{message_id}/result",
                    headers=self._headers(user_id),
                    params={"agent_id": agent_id},
                    timeout=self._bounded_timeout(remaining),
                )
            except httpx.HTTPError as exc:
                raise self._map_transport(exc) from exc
            if time.monotonic() >= deadline:
                break
            if response.status_code >= 400:
                self._raise_http(response, action="input result")
            last = response.json()
            state = str(last.get("state") or "").lower()
            if not state or state in waiting_states:
                time.sleep(min(poll_interval, max(0.0, deadline - time.monotonic())))
                continue
            if state in failure_states:
                raise AgentScopeError(
                    f"input result failed with state={state}",
                    status_code=502,
                    error_code="AGENTSCOPE_UNAVAILABLE",
                )
            if state == "finished":
                reply_id = last.get("reply_id")
                if not reply_id:
                    raise AgentScopeError(
                        "input finished without reply_id",
                        status_code=502,
                        error_code="AGENTSCOPE_UNAVAILABLE",
                    )
                return last
            raise AgentScopeError(
                f"unexpected input result state={state}",
                status_code=502,
                error_code="AGENTSCOPE_UNAVAILABLE",
            )
        raise AgentScopeError(
            "input result poll timed out",
            status_code=504,
            error_code="AGENTSCOPE_TIMEOUT",
        )

    def get_session_message(
        self,
        user_id: str,
        session_id: str,
        message_id: str,
        *,
        agent_id: str,
        timeout_seconds: float = 120.0,
    ) -> dict[str, Any]:
        """Find a reply by ID across chronological native message pages."""
        deadline = time.monotonic() + timeout_seconds
        before: str | None = None
        seen: set[str] = set()
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AgentScopeError(
                    "session message lookup timed out",
                    status_code=504,
                    error_code="AGENTSCOPE_TIMEOUT",
                )
            params = {"agent_id": agent_id}
            if before is not None:
                params["before"] = before
            timeout = self._bounded_timeout(remaining)
            try:
                response = self._client.get(
                    f"/sessions/{session_id}/messages",
                    headers=self._headers(user_id),
                    params=params,
                    timeout=timeout,
                )
            except httpx.HTTPError as exc:
                raise self._map_transport(exc) from exc
            if time.monotonic() >= deadline:
                raise AgentScopeError(
                    "session message lookup timed out",
                    status_code=504,
                    error_code="AGENTSCOPE_TIMEOUT",
                )
            if response.status_code >= 400:
                self._raise_http(response, action="list session messages")
            payload = response.json()
            messages: list[Any]
            if isinstance(payload, list):
                messages = payload
            elif isinstance(payload, dict):
                raw = payload.get("messages")
                messages = list(raw) if isinstance(raw, list) else []
            else:
                messages = []
            for item in messages:
                if not isinstance(item, dict):
                    continue
                mid = item.get("id") or item.get("message_id")
                if mid is not None and str(mid) == str(message_id):
                    return item
            if (
                not isinstance(payload, dict)
                or payload.get("has_more") is not True
                or not messages
            ):
                break
            first = messages[0]
            if not isinstance(first, dict):
                break
            cursor = first.get("id") or first.get("message_id")
            if not cursor or str(cursor) in seen:
                break
            before = str(cursor)
            seen.add(before)
        raise AgentScopeError(
            f"session message not found: {message_id}",
            status_code=404,
            error_code="AGENTSCOPE_UNAVAILABLE",
        )

    @staticmethod
    def extract_message_text(message: dict[str, Any]) -> str:
        """Extract non-empty text from a native Msg-like payload."""
        content = message.get("content")
        if isinstance(content, str) and content.strip():
            return content.strip()
        parts: list[str] = []
        if isinstance(content, list):
            for block in content:
                if isinstance(block, dict):
                    text = block.get("text")
                    if isinstance(text, str) and text.strip():
                        parts.append(text.strip())
                elif isinstance(block, str) and block.strip():
                    parts.append(block.strip())
        return "\n".join(parts).strip()

    def interrupt_session(
        self,
        user_id: str,
        session_id: str,
        *,
        agent_id: str,
    ) -> None:
        try:
            response = self._client.post(
                f"/sessions/{session_id}/interrupt",
                headers=self._headers(user_id, writing=True),
                params={"agent_id": agent_id},
            )
        except httpx.HTTPError as exc:
            raise self._map_transport(exc) from exc
        if response.status_code == 404:
            return
        if response.status_code >= 400:
            self._raise_http(response, action="interrupt session")

    def list_workspace_skills(
        self,
        user_id: str,
        agent_id: str,
        session_id: str,
    ) -> list[Any]:
        try:
            response = self._client.get(
                "/workspace/skill",
                headers=self._headers(user_id),
                params={"agent_id": agent_id, "session_id": session_id},
            )
        except httpx.HTTPError as exc:
            raise self._map_transport(exc) from exc
        if response.status_code >= 400:
            self._raise_http(response, action="list workspace skills")
        payload = response.json()
        return list(payload) if isinstance(payload, list) else []

    def upload_workspace_skill(
        self,
        user_id: str,
        agent_id: str,
        session_id: str,
        *,
        files: list[tuple[str, bytes]],
        manifest: dict[str, Any],
    ) -> None:
        multipart: list[tuple[str, Any]] = [
            ("manifest", (None, json.dumps(manifest), "application/json")),
        ]
        for path, content in files:
            multipart.append(("files", (path, content)))
        try:
            response = self._client.post(
                "/workspace/skill/upload",
                headers={
                    k: v
                    for k, v in self._headers(user_id, writing=True).items()
                    if k != "Content-Type"
                },
                params={"agent_id": agent_id, "session_id": session_id},
                files=multipart,
            )
        except httpx.HTTPError as exc:
            raise self._map_transport(exc) from exc
        if response.status_code >= 400:
            self._raise_http(response, action="upload workspace skill")

    def add_workspace_mcp(
        self,
        user_id: str,
        agent_id: str,
        session_id: str,
        mcp: dict[str, Any],
    ) -> None:
        try:
            response = self._client.post(
                "/workspace/mcp",
                headers=self._headers(user_id, writing=True),
                json=mcp,
                params={"agent_id": agent_id, "session_id": session_id},
            )
        except httpx.HTTPError as exc:
            raise self._map_transport(exc) from exc
        if response.status_code >= 400:
            self._raise_http(response, action="add workspace mcp")

    def remove_workspace_mcp(
        self,
        user_id: str,
        agent_id: str,
        session_id: str,
        mcp_name: str,
    ) -> None:
        try:
            response = self._client.delete(
                f"/workspace/mcp/{mcp_name}",
                headers=self._headers(user_id, writing=True),
                params={"agent_id": agent_id, "session_id": session_id},
            )
        except httpx.HTTPError as exc:
            raise self._map_transport(exc) from exc
        if response.status_code == 404:
            return
        if response.status_code >= 400:
            self._raise_http(response, action="remove workspace mcp")
