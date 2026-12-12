"""PRD-02 V1.1 dual identity chain guards."""

from __future__ import annotations

from fastapi.testclient import TestClient

from agentscope_extensions.auth.principal import ActorContext, Role
from agentscope_extensions.auth.verifiers import MockJwtVerifier


def test_runtime_token_cannot_create_grant(
    client: TestClient,
    mock_verifier: MockJwtVerifier,
) -> None:
    token = mock_verifier.issue(
        subject="runtime-admin-spoof",
        roles=[Role.PLATFORM_ADMIN],
        actor_context=ActorContext.RUNTIME,
    )
    resp = client.post(
        "/api/v1/experts/exp_x/grants",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "subject_type": "employee",
            "subject_id": "e1",
            "permission": "expert:invoke",
        },
    )
    assert resp.status_code == 403
    assert "admin actor" in resp.json()["detail"].lower()


def test_admin_token_cannot_authz_check(
    client: TestClient,
    admin_token: str,
) -> None:
    resp = client.post(
        "/api/v1/authz/check",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"expert_id": "exp_x", "permission": "expert:invoke"},
    )
    assert resp.status_code == 403
    assert "runtime" in resp.json()["detail"].lower()


def test_me_exposes_actor_context(client: TestClient, admin_token: str) -> None:
    resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["actor_context"] == "admin"
