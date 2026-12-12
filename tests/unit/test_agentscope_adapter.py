"""AgentScope adapter header and API contract via MockTransport."""

from __future__ import annotations

import base64

import httpx
import pytest

from agentscope_extensions.adapters.agentscope.client import (
    AgentScopeClient,
    AgentScopeError,
)

pytestmark = pytest.mark.unit


def test_create_agent_sends_trusted_user_header() -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["user"] = request.headers.get("X-User-ID", "")
        seen["accept"] = request.headers.get("Accept", "")
        seen["path"] = request.url.path
        return httpx.Response(201, json={"agent_id": "a1"})

    client = AgentScopeClient(
        "http://agentscope.test",
        transport=httpx.MockTransport(handler),
    )
    agent_id = client.create_agent("trusted-sub", name="N")
    assert agent_id == "a1"
    assert seen["user"] == "trusted-sub"
    assert seen["accept"] == "application/json"
    assert seen["path"] == "/agent/"
    client.close()


def test_gateway_service_account_sends_basic_and_origin() -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("Authorization", "")
        seen["origin"] = request.headers.get("Origin", "")
        seen["user"] = request.headers.get("X-User-ID", "")
        seen["accept"] = request.headers.get("Accept", "")
        return httpx.Response(201, json={"agent_id": "rec_1"})

    client = AgentScopeClient(
        "https://gateway.test",
        transport=httpx.MockTransport(handler),
        identity_mode="gateway_service_account",
        basic_user="admin",
        basic_password="secret",
        tls_verify=False,
        origin="https://gateway.test",
    )
    agent_id = client.create_agent("ignored-subject", name="N")
    assert agent_id == "rec_1"
    expected = "Basic " + base64.b64encode(b"admin:secret").decode()
    assert seen["auth"] == expected
    assert seen["origin"] == "https://gateway.test"
    assert seen["user"] == ""
    assert seen["accept"] == "application/json"
    client.close()


def test_agent_visible_matches_record_id_only() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "agents": [
                    {"id": "rec_1", "user_id": "u1", "data": {"id": "data_only"}},
                ],
                "total": 1,
            },
        )

    client = AgentScopeClient(
        "http://agentscope.test",
        transport=httpx.MockTransport(handler),
    )
    assert client.agent_visible("u1", "rec_1") is True
    assert client.agent_visible("u1", "data_only") is False
    assert client.agent_visible("u1", "nope") is False
    client.close()


def test_auth_failed_maps_to_error_code() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text="unauthorized")

    client = AgentScopeClient(
        "https://gateway.test",
        transport=httpx.MockTransport(handler),
        identity_mode="gateway_service_account",
        basic_user="admin",
        basic_password="wrong",
        tls_verify=False,
        origin="https://gateway.test",
    )
    with pytest.raises(AgentScopeError) as exc_info:
        client.list_agents("u")
    assert exc_info.value.error_code == "AGENTSCOPE_AUTH_FAILED"
    assert exc_info.value.status_code == 502
    client.close()


def test_timeout_maps_to_504() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    client = AgentScopeClient(
        "http://agentscope.test",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(AgentScopeError) as exc_info:
        client.list_agents("u")
    assert exc_info.value.error_code == "AGENTSCOPE_TIMEOUT"
    assert exc_info.value.status_code == 504
    client.close()
