"""HTTP client for AgentScope native Agent APIs.

Identity is always the server-trusted subject. Callers must never pass a
client-supplied X-User-ID into this client.
"""

from __future__ import annotations

from typing import Any

import httpx


class AgentScopeError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class AgentScopeClient:
    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._client = httpx.Client(
            base_url=self._base_url,
            timeout=timeout,
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def _headers(self, user_id: str) -> dict[str, str]:
        return {"X-User-ID": user_id, "Content-Type": "application/json"}

    def get_agent_schema_v2(self) -> dict[str, Any]:
        try:
            response = self._client.get("/agent/schema/v2")
        except httpx.HTTPError as exc:
            raise AgentScopeError(f"schema v2 transport error: {exc}") from exc
        if response.status_code >= 400:
            raise AgentScopeError(
                f"schema v2 failed: {response.text}",
                status_code=response.status_code,
            )
        return response.json()

    def list_agents(self, user_id: str) -> list[dict[str, Any]]:
        try:
            response = self._client.get("/agent/", headers=self._headers(user_id))
        except httpx.HTTPError as exc:
            raise AgentScopeError(f"list agents transport error: {exc}") from exc
        if response.status_code >= 400:
            raise AgentScopeError(
                f"list agents failed: {response.text}",
                status_code=response.status_code,
            )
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
                headers=self._headers(user_id),
                json=body,
            )
        except httpx.HTTPError as exc:
            raise AgentScopeError(f"create agent transport error: {exc}") from exc
        if response.status_code >= 400:
            raise AgentScopeError(
                f"create agent failed: {response.text}",
                status_code=response.status_code,
            )
        payload = response.json()
        agent_id = payload.get("agent_id")
        if not agent_id:
            raise AgentScopeError("create agent response missing agent_id")
        return str(agent_id)

    def delete_agent(self, user_id: str, agent_id: str) -> None:
        try:
            response = self._client.delete(
                f"/agent/{agent_id}",
                headers=self._headers(user_id),
            )
        except httpx.HTTPError as exc:
            raise AgentScopeError(f"delete agent transport error: {exc}") from exc
        if response.status_code >= 400 and response.status_code != 404:
            raise AgentScopeError(
                f"delete agent failed: {response.text}",
                status_code=response.status_code,
            )

    def agent_visible(self, user_id: str, agent_id: str) -> bool:
        agents = self.list_agents(user_id)
        for agent in agents:
            if str(agent.get("id") or agent.get("agent_id") or "") == agent_id:
                return True
            data = agent.get("data") or {}
            if str(data.get("id") or "") == agent_id:
                return True
        return False
