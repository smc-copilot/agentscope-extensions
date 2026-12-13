"""Regression coverage for native cursor-based message lookup."""

import httpx
import pytest

from agentscope_extensions.adapters.agentscope.client import (
    AgentScopeClient,
    AgentScopeError,
)


def test_reply_on_second_page():
    requests = []

    def handler(request):
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(
                200,
                json={
                    "messages": [{"id": f"m{i}"} for i in range(50)],
                    "has_more": True,
                },
            )
        return httpx.Response(
            200,
            json={
                "messages": [{"id": "reply", "content": "correct"}],
                "has_more": False,
            },
        )

    client = AgentScopeClient(
        "https://example.test", transport=httpx.MockTransport(handler)
    )
    assert (
        client.get_session_message("user", "session", "reply", agent_id="agent")[
            "content"
        ]
        == "correct"
    )
    assert len(requests) == 2
    assert requests[0].url.path == requests[1].url.path == "/sessions/session/messages"
    assert dict(requests[0].url.params) == {"agent_id": "agent"}
    assert dict(requests[1].url.params) == {"agent_id": "agent", "before": "m0"}
    assert all(r.headers["X-User-ID"] == "user" for r in requests)


@pytest.mark.parametrize(
    "pages,expected",
    [
        (
            [
                {"messages": [{"id": "a"}], "has_more": True},
                {"messages": [{"id": "b"}], "has_more": False},
            ],
            2,
        ),
        ([{"messages": [{"id": "a"}], "has_more": True}] * 3, 2),
        ([{"messages": [], "has_more": True}], 1),
    ],
)
def test_missing_stalled_and_empty_pages(pages, expected):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json=pages[len(requests) - 1])

    client = AgentScopeClient(
        "https://example.test", transport=httpx.MockTransport(handler)
    )
    with pytest.raises(AgentScopeError) as exc:
        client.get_session_message("user", "session", "reply", agent_id="agent")
    assert exc.value.status_code == 404
    assert len(requests) == expected


def test_budget_exhausted_between_pages(monkeypatch):
    from agentscope_extensions.adapters.agentscope import client as client_module

    now = [0.0]
    monkeypatch.setattr(client_module.time, "monotonic", lambda: now[0])
    requests = []

    def handler(request):
        requests.append(request)
        now[0] = 2.0
        return httpx.Response(200, json={"messages": [{"id": "a"}], "has_more": True})

    client = AgentScopeClient(
        "https://example.test", transport=httpx.MockTransport(handler)
    )
    with pytest.raises(AgentScopeError) as exc:
        client.get_session_message(
            "user", "session", "reply", agent_id="agent", timeout_seconds=1.0
        )
    assert exc.value.error_code == "AGENTSCOPE_TIMEOUT"
    assert len(requests) == 1


def test_reply_arriving_after_deadline_is_not_delivered(monkeypatch):
    from agentscope_extensions.adapters.agentscope import client as client_module

    now = [0.0]
    monkeypatch.setattr(client_module.time, "monotonic", lambda: now[0])

    def handler(request):
        now[0] = 2.0
        return httpx.Response(
            200, json={"messages": [{"id": "reply", "content": "late"}]}
        )

    client = AgentScopeClient(
        "https://example.test", transport=httpx.MockTransport(handler)
    )
    with pytest.raises(AgentScopeError) as exc:
        client.get_session_message(
            "user", "session", "reply", agent_id="agent", timeout_seconds=1.0
        )
    assert exc.value.error_code == "AGENTSCOPE_TIMEOUT"


def test_poll_request_timeout_and_late_finished(monkeypatch):
    from agentscope_extensions.adapters.agentscope import client as client_module

    now = [0.0]
    monkeypatch.setattr(client_module.time, "monotonic", lambda: now[0])
    observed = []

    def handler(request):
        observed.append(request.extensions["timeout"])
        now[0] = 0.3
        return httpx.Response(200, json={"state": "finished", "reply_id": "r"})

    client = AgentScopeClient(
        "https://example.test", transport=httpx.MockTransport(handler)
    )
    with pytest.raises(AgentScopeError) as exc:
        client.wait_input_result(
            "user", "session", "input", agent_id="agent", timeout_seconds=0.2
        )
    assert exc.value.error_code == "AGENTSCOPE_TIMEOUT"
    assert len(observed) == 1
    assert all(value <= 0.2 for value in observed[0].values())


def test_poll_sleep_does_not_exceed_remaining_budget(monkeypatch):
    from agentscope_extensions.adapters.agentscope import client as client_module

    now = [0.0]
    sleeps = []
    monkeypatch.setattr(client_module.time, "monotonic", lambda: now[0])

    def sleep(duration):
        sleeps.append(duration)
        now[0] += duration

    monkeypatch.setattr(client_module.time, "sleep", sleep)
    client = AgentScopeClient(
        "https://example.test",
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"state": "unknown"})
        ),
    )
    with pytest.raises(AgentScopeError) as exc:
        client.wait_input_result(
            "user",
            "session",
            "input",
            agent_id="agent",
            timeout_seconds=0.2,
            poll_interval=1.0,
        )
    assert exc.value.error_code == "AGENTSCOPE_TIMEOUT"
    assert sleeps == [0.2]


@pytest.mark.parametrize(
    "status", ["awaiting_permission", "awaiting_external_result", "running", "idle"]
)
def test_status_probe_is_read_only_and_preserves_native_status(status):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json={"status": status})

    client = AgentScopeClient(
        "https://example.test", transport=httpx.MockTransport(handler)
    )
    assert client.get_session_status(
        "user", "session", agent_id="agent", timeout_seconds=0.2
    ) == {"status": status}
    assert len(requests) == 1
    assert requests[0].method == "GET"
    assert requests[0].url.path == "/sessions/session/status"
    assert dict(requests[0].url.params) == {"agent_id": "agent"}
    assert requests[0].headers["X-User-ID"] == "user"
    assert all(value <= 0.2 for value in requests[0].extensions["timeout"].values())


def test_status_probe_rejects_late_response_and_zero_budget(monkeypatch):
    from agentscope_extensions.adapters.agentscope import client as client_module

    now = [0.0]
    calls = []
    monkeypatch.setattr(client_module.time, "monotonic", lambda: now[0])

    def handler(request):
        calls.append(request)
        now[0] = 0.3
        return httpx.Response(200, json={"status": "idle"})

    client = AgentScopeClient(
        "https://example.test", transport=httpx.MockTransport(handler)
    )
    with pytest.raises(AgentScopeError) as exc:
        client.get_session_status(
            "user", "session", agent_id="agent", timeout_seconds=0.2
        )
    assert exc.value.error_code == "AGENTSCOPE_TIMEOUT"
    with pytest.raises(AgentScopeError) as exc:
        client.get_session_status(
            "user", "session", agent_id="agent", timeout_seconds=0
        )
    assert exc.value.error_code == "AGENTSCOPE_TIMEOUT"
    assert len(calls) == 1
