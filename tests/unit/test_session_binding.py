"""Session binding service and HTTP tests."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from agentscope_extensions.auth.principal import Principal, Role
from agentscope_extensions.authz.decision import AuthzDecisionService
from agentscope_extensions.authz.epoch import AuthEpochService
from agentscope_extensions.authz.service import AuthzService
from agentscope_extensions.authz.store import AuthzStore
from agentscope_extensions.experts.db import ConnectionGuard
from agentscope_extensions.runtime.checkpoints import RuntimeAuthChecker
from agentscope_extensions.sessions.binding import SessionBindingService

pytestmark = pytest.mark.unit


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _create_expert(client: TestClient, admin_token: str) -> tuple[str, str]:
    resp = client.post(
        "/api/v1/experts",
        headers=_auth_headers(admin_token),
        json={
            "name": "Session Expert",
            "description": "",
            "status": "active",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    return data["expert_id"], data["agent_id"]


def test_session_binding_http_flow(
    client: TestClient,
    admin_token: str,
    employee_token: str,
    approver_token: str,
    mock_verifier,
) -> None:
    expert_id, agent_id = _create_expert(client, admin_token)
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
    bind = client.post(
        "/api/v1/sessions/bindings",
        headers=_auth_headers(employee_token),
        json={"expert_id": expert_id, "agent_id": agent_id},
    )
    assert bind.status_code == 201
    session_id = bind.json()["session_id"]
    workspace_id = bind.json()["workspace_id"]
    auth = client.post(
        f"/api/v1/sessions/{session_id}/authorize",
        headers=_auth_headers(employee_token),
    )
    assert auth.status_code == 200
    assert auth.json()["status"] == "ACTIVE"
    ws = client.get(
        f"/api/v1/workspaces/{workspace_id}/binding",
        headers=_auth_headers(admin_token),
    )
    assert ws.status_code == 200
    assert ws.json()["session_id"] == session_id
    other = mock_verifier.issue(subject="other-user", roles=[Role.EMPLOYEE])
    hijack = client.post(
        f"/api/v1/sessions/{session_id}/authorize",
        headers=_auth_headers(other),
    )
    assert hijack.status_code == 403


def test_runtime_auth_checker(tmp_path) -> None:
    from agentscope_extensions.experts.db import connect, migrate

    conn = connect(tmp_path / "rt.db")
    migrate(conn)
    store = AuthzStore(ConnectionGuard(conn))
    authz = AuthzService(store, AuthzDecisionService(store))
    sessions = SessionBindingService(store, authz, AuthEpochService(store, None))
    checker = RuntimeAuthChecker(sessions, authz)
    admin = Principal(subject="adm", roles=[Role.PLATFORM_ADMIN])
    employee = Principal(subject="emp", roles=[Role.EMPLOYEE])
    expert_id = "exp_bind01"
    authz.request_subscription(employee, expert_id)
    authz.approve(admin, authz.store.list_subscriptions()[0].request_id)
    binding = sessions.create_binding(employee, expert_id, "agent-1")
    checker.before_start(employee, binding.session_id)
    checker.before_tool(employee, binding.session_id)
