"""AgentScope adapter header and API contract via MockTransport."""

from __future__ import annotations

import httpx
import pytest

from agentscope_extensions.adapters.agentscope.client import AgentScopeClient

pytestmark = pytest.mark.unit


def test_create_agent_sends_trusted_user_header() -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["user"] = request.headers.get("X-User-ID", "")
        seen["path"] = request.url.path
        return httpx.Response(201, json={"agent_id": "a1"})

    client = AgentScopeClient(
        "http://agentscope.test",
        transport=httpx.MockTransport(handler),
    )
    agent_id = client.create_agent("trusted-sub", name="N")
    assert agent_id == "a1"
    assert seen["user"] == "trusted-sub"
    assert seen["path"] == "/agent/"
    client.close()


def test_agent_visible_matches_id() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "agents": [
                    {"id": "a1", "user_id": "u1", "data": {"id": "a1"}},
                ],
                "total": 1,
            },
        )

    client = AgentScopeClient(
        "http://agentscope.test",
        transport=httpx.MockTransport(handler),
    )
    assert client.agent_visible("u1", "a1") is True
    assert client.agent_visible("u1", "nope") is False
    client.close()
