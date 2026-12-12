"""HTTP tests for Phase 2 authorization routes."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from agentscope_extensions.authz.models import Permission, SubjectType

pytestmark = pytest.mark.unit


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _create_expert(client: TestClient, admin_token: str) -> str:
    resp = client.post(
        "/api/v1/experts",
        headers=_auth_headers(admin_token),
        json={
            "name": "Authz Expert",
            "description": "for authz tests",
            "status": "active",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["expert_id"]


def test_subscription_approve_and_catalog(
    client: TestClient,
    admin_token: str,
    employee_token: str,
    approver_token: str,
) -> None:
    expert_id = _create_expert(client, admin_token)
    sub = client.post(
        "/api/v1/subscription-requests",
        headers=_auth_headers(employee_token),
        json={"expert_id": expert_id, "reason": "need access"},
    )
    assert sub.status_code == 201
    request_id = sub.json()["request_id"]
    bad = client.post(
        f"/api/v1/subscription-requests/{request_id}/approve",
        headers=_auth_headers(employee_token),
        json={"comment": "self"},
    )
    assert bad.status_code == 403
    ok = client.post(
        f"/api/v1/subscription-requests/{request_id}/approve",
        headers=_auth_headers(approver_token),
        json={"comment": "approved"},
    )
    assert ok.status_code == 200
    catalog = client.get(
        "/api/v1/experts/catalog",
        headers=_auth_headers(employee_token),
    )
    assert catalog.status_code == 200
    items = {e["expert_id"]: e for e in catalog.json()}
    assert expert_id in items
    assert items[expert_id]["callable"] is True
    assert items[expert_id]["requestable"] is False
    summary = client.get(
        f"/api/v1/authz/experts/{expert_id}",
        headers=_auth_headers(employee_token),
    )
    assert summary.status_code == 200
    body = summary.json()
    assert body["discover"]["result"] == "ALLOW"
    assert body["invoke"]["result"] == "ALLOW"


def test_grant_admin_crud(
    client: TestClient,
    admin_token: str,
    employee_token: str,
) -> None:
    expert_id = _create_expert(client, admin_token)
    create = client.post(
        f"/api/v1/experts/{expert_id}/grants",
        headers=_auth_headers(admin_token),
        json={
            "subject_type": SubjectType.EMPLOYEE.value,
            "subject_id": "user-employee",
            "permission": Permission.DISCOVER.value,
        },
    )
    assert create.status_code == 201
    grant_id = create.json()["grant_id"]
    listed = client.get(
        f"/api/v1/experts/{expert_id}/grants",
        headers=_auth_headers(admin_token),
    )
    assert listed.status_code == 200
    assert any(g["grant_id"] == grant_id for g in listed.json())
    denied = client.get(
        f"/api/v1/experts/{expert_id}/grants",
        headers=_auth_headers(employee_token),
    )
    assert denied.status_code == 403
    deleted = client.delete(
        f"/api/v1/grants/{grant_id}",
        headers=_auth_headers(admin_token),
    )
    assert deleted.status_code == 204


def test_authz_check_denied(
    client: TestClient,
    admin_token: str,
    employee_token: str,
) -> None:
    expert_id = _create_expert(client, admin_token)
    check = client.post(
        "/api/v1/authz/check",
        headers=_auth_headers(employee_token),
        json={
            "expert_id": expert_id,
            "permission": Permission.INVOKE.value,
        },
    )
    assert check.status_code == 200
    assert check.json()["result"] == "DENY"
