"""Invocation service and HTTP API (mocked AgentScope)."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from agentscope_extensions.runtime.models import InvocationStatus

pytestmark = pytest.mark.unit


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _grant_invoke(
    client: TestClient,
    admin_token: str,
    employee_token: str,
    approver_token: str,
) -> tuple[str, str]:
    resp = client.post(
        "/api/v1/experts",
        headers=_auth_headers(admin_token),
        json={"name": "Invoke Expert", "description": "", "status": "active"},
    )
    assert resp.status_code == 201
    data = resp.json()
    expert_id, agent_id = data["expert_id"], data["agent_id"]
    sub = client.post(
        "/api/v1/subscription-requests",
        headers=_auth_headers(employee_token),
        json={"expert_id": expert_id},
    )
    request_id = sub.json()["request_id"]
    client.post(
        f"/api/v1/subscription-requests/{request_id}/approve",
        headers=_auth_headers(approver_token),
        json={},
    )
    return expert_id, agent_id


def test_create_invocation_happy_path(
    client: TestClient,
    admin_token: str,
    employee_token: str,
    approver_token: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expert_id, _agent_id = _grant_invoke(
        client,
        admin_token,
        employee_token,
        approver_token,
    )
    as_client = client.app.state.agentscope_client

    def fake_create_session(
        user_id: str,
        agent_id: str,
        *,
        workspace_id: str | None = None,
        name: str | None = None,
        knowledge_config: dict[str, Any] | None = None,
        chat_model_config: dict[str, Any] | None = None,
        fallback_chat_model_config: dict[str, Any] | None = None,
    ) -> str:
        assert user_id == "user-employee"
        assert chat_model_config is not None
        assert chat_model_config["credential_id"] == "cred_test_fake"
        return "native_sess_1"

    def fake_send_chat(
        user_id: str,
        agent_id: str,
        session_id: str,
        input_text: str,
        *,
        message_id: str | None = None,
    ) -> dict[str, Any]:
        assert session_id == "native_sess_1"
        assert input_text == "Hello expert"
        return {
            "status": "queued",
            "session_id": session_id,
            "queue_item_id": "q_other",
        }

    def fake_wait(
        user_id: str,
        session_id: str,
        message_id: str,
        *,
        agent_id: str,
        timeout_seconds: float = 120.0,
        poll_interval: float = 1.0,
    ) -> dict[str, Any]:
        return {"state": "finished", "reply_id": "r1", "message_id": message_id}

    def fake_get_message(
        user_id: str,
        session_id: str,
        message_id: str,
        *,
        agent_id: str,
        timeout_seconds: float = 120.0,
    ) -> dict[str, Any]:
        assert message_id == "r1"
        return {
            "id": "r1",
            "role": "assistant",
            "finished_reason": "completed",
            "content": [{"type": "text", "text": "hello back"}],
        }

    monkeypatch.setattr(as_client, "create_session", fake_create_session)
    monkeypatch.setattr(as_client, "send_chat", fake_send_chat)
    monkeypatch.setattr(as_client, "wait_input_result", fake_wait)
    monkeypatch.setattr(as_client, "get_session_message", fake_get_message)

    resp = client.post(
        "/api/v1/invocations",
        headers=_auth_headers(employee_token),
        json={
            "expert_id": expert_id,
            "input": "Hello expert",
            "request_id": "req-1",
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == InvocationStatus.COMPLETED.value
    assert body["native_session_id"] == "native_sess_1"
    assert body["session_id"]

    get_resp = client.get(
        f"/api/v1/invocations/{body['invocation_id']}",
        headers=_auth_headers(employee_token),
    )
    assert get_resp.status_code == 200
    assert get_resp.json()["request_id"] == "req-1"

    dup = client.post(
        "/api/v1/invocations",
        headers=_auth_headers(employee_token),
        json={
            "expert_id": expert_id,
            "input": "Hello expert",
            "request_id": "req-1",
        },
    )
    assert dup.status_code == 201
    assert dup.json()["invocation_id"] == body["invocation_id"]


def test_session_message_reuses_binding(
    client: TestClient,
    admin_token: str,
    employee_token: str,
    approver_token: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expert_id, agent_id = _grant_invoke(
        client,
        admin_token,
        employee_token,
        approver_token,
    )
    bind = client.post(
        "/api/v1/sessions/bindings",
        headers=_auth_headers(employee_token),
        json={"expert_id": expert_id, "agent_id": agent_id},
    )
    session_id = bind.json()["session_id"]
    as_client = client.app.state.agentscope_client

    monkeypatch.setattr(
        as_client,
        "create_session",
        lambda *a, **k: "native_existing",
    )
    monkeypatch.setattr(
        as_client,
        "send_chat",
        lambda *_a, **_k: {
            "status": "queued",
            "session_id": "native_existing",
            "queue_item_id": "q_other",
        },
    )
    monkeypatch.setattr(
        as_client,
        "wait_input_result",
        lambda *_a, **_k: {"state": "finished", "reply_id": "r1"},
    )
    monkeypatch.setattr(
        as_client,
        "get_session_message",
        lambda *_a, **_k: {
            "id": "r1",
            "role": "assistant",
            "finished_reason": "completed",
            "content": [{"type": "text", "text": "follow-up ok"}],
        },
    )

    resp = client.post(
        f"/api/v1/sessions/{session_id}/messages",
        headers=_auth_headers(employee_token),
        json={"input": "follow up"},
    )
    assert resp.status_code == 201
    assert resp.json()["session_id"] == session_id
    assert resp.json()["status"] == InvocationStatus.COMPLETED.value


def test_invocation_requires_runtime_actor(
    client: TestClient,
    admin_token: str,
) -> None:
    resp = client.post(
        "/api/v1/invocations",
        headers=_auth_headers(admin_token),
        json={"expert_id": "exp_missing", "input": "hi"},
    )
    assert resp.status_code == 403


def test_auth_revoke_interrupts(
    client: TestClient,
    admin_token: str,
    employee_token: str,
    approver_token: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expert_id, _ = _grant_invoke(
        client,
        admin_token,
        employee_token,
        approver_token,
    )
    as_client = client.app.state.agentscope_client
    invocations = client.app.state.invocation_service
    authz = invocations._authz
    interrupted: list[str] = []
    phase = {"after_wait": False}
    original_ensure = authz.ensure_can

    def ensure_with_post_wait_revoke(*args, **kwargs):
        if phase["after_wait"]:
            from agentscope_extensions.authz.service import AuthzError

            raise AuthzError("authorization revoked during wait")
        return original_ensure(*args, **kwargs)

    monkeypatch.setattr(authz, "ensure_can", ensure_with_post_wait_revoke)
    monkeypatch.setattr(as_client, "create_session", lambda *a, **k: "ns1")
    monkeypatch.setattr(
        as_client,
        "send_chat",
        lambda *_a, **_k: {"status": "queued", "queue_item_id": "q_other"},
    )

    def fake_wait(*_a, **_k) -> dict[str, Any]:
        phase["after_wait"] = True
        return {"state": "finished", "reply_id": "r1"}

    monkeypatch.setattr(as_client, "wait_input_result", fake_wait)
    monkeypatch.setattr(
        as_client,
        "get_session_message",
        lambda *_a, **_k: {
            "id": "r1",
            "role": "assistant",
            "finished_reason": "completed",
            "content": [{"type": "text", "text": "bye"}],
        },
    )

    def fake_interrupt(user_id, session_id, *, agent_id: str) -> None:
        interrupted.append(session_id)

    monkeypatch.setattr(as_client, "interrupt_session", fake_interrupt)

    resp = client.post(
        "/api/v1/invocations",
        headers=_auth_headers(employee_token),
        json={"expert_id": expert_id, "input": "bye"},
    )
    assert resp.status_code == 403
    assert interrupted == ["ns1"]
