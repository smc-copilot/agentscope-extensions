"""HTTP client for AgentScope native Agent APIs.

Identity modes:
- ``forward_subject``: send the trusted principal as ``X-User-ID`` (direct API).
- ``gateway_service_account``: HTTP Basic; gateway injects ``X-User-ID`` from
  ``$remote_user``. Do not send a client ``X-User-ID``.

Callers must never pass a browser-supplied X-User-ID into this client.
"""

from __future__ import annotations

from typing import Any, Literal

import httpx

ErrorCode = Literal[
    "AGENTSCOPE_UNAVAILABLE",
    "AGENTSCOPE_TIMEOUT",
    "AGENTSCOPE_AUTH_FAILED",
]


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

    def list_agents(self, user_id: str) -> list[dict[str, Any]]:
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
        return list(payload.get("agents") or [])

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
