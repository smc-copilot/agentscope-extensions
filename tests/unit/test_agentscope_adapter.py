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


def _client(handler) -> AgentScopeClient:  # noqa: ANN001
    return AgentScopeClient(
        "http://agentscope.test",
        transport=httpx.MockTransport(handler),
    )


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


def test_list_result_projects_minimal_fields() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "agents": [
                    {
                        "id": "rec_1",
                        "user_id": "u1",
                        "source": "native",
                        "editable": True,
                        "data": {
                            "id": "data_1",
                            "name": "Analyst",
                            "system_prompt": "secret",
                        },
                    }
                ],
                "total": 1,
            },
        )

    client = _client(handler)
    result = client.list_agents_result("u1")
    assert result.state == "ok"
    assert result.complete is True
    assert result.visible_count == 1
    assert result.agents == [
        {
            "id": "rec_1",
            "name": "Analyst",
            "user_id": "u1",
            "source": "native",
            "editable": True,
        }
    ]
    client.close()


def test_list_result_marks_truncated_responses_partial() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"agents": [{"id": "rec_1", "data": {"name": "A"}}], "total": 12},
        )

    client = _client(handler)
    result = client.list_agents_result("u1")
    assert result.state == "partial"
    assert result.complete is False
    assert result.visible_count is None
    assert len(result.agents) == 1
    client.close()


@pytest.mark.parametrize(
    ("status_code", "expected"),
    [(401, "forbidden"), (403, "forbidden"), (500, "unavailable"), (404, "invalid")],
)
def test_list_result_classifies_http_failures(
    status_code: int,
    expected: str,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, text="nope")

    client = _client(handler)
    result = client.list_agents_result("u1")
    assert result.state == expected
    assert result.complete is False
    assert result.agents == []
    assert result.visible_count is None
    client.close()


def test_list_result_timeout_is_unavailable_not_empty() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    client = _client(handler)
    result = client.list_agents_result("u1")
    assert result.state == "unavailable"
    assert result.agents == []
    client.close()


@pytest.mark.parametrize(
    "payload",
    [
        {"agents": "not-a-list"},
        {"total": 0},
        {"agents": ["string-instead-of-record"]},
        {"agents": [{"data": {"name": "missing id"}}]},
    ],
)
def test_list_result_rejects_unusable_payloads(payload: dict) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    client = _client(handler)
    result = client.list_agents_result("u1")
    assert result.state == "invalid"
    assert result.complete is False
    client.close()


def test_list_result_empty_is_a_real_answer() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"agents": [], "total": 0})

    client = _client(handler)
    result = client.list_agents_result("u1")
    assert result.state == "ok"
    assert result.complete is True
    assert result.visible_count == 0
    client.close()
