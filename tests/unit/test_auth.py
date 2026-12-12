"""Auth: JWT mock, roles, X-User-ID override ban."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.unit


def test_me_requires_bearer(client: TestClient) -> None:
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401


def test_me_with_admin_token(client: TestClient, admin_token: str) -> None:
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["subject"] == "user-admin"
    assert body["can_manage_experts"] is True
    assert "platform_admin" in body["roles"]


def test_invalid_token_rejected(client: TestClient) -> None:
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer not-a-jwt"},
    )
    assert response.status_code == 401


def test_x_user_id_mismatch_rejected(
    client: TestClient,
    admin_token: str,
) -> None:
    response = client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": f"Bearer {admin_token}",
            "X-User-ID": "attacker",
        },
    )
    assert response.status_code == 400
    assert "must not override" in response.json()["detail"]


def test_x_user_id_matching_subject_allowed(
    client: TestClient,
    admin_token: str,
) -> None:
    response = client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": f"Bearer {admin_token}",
            "X-User-ID": "user-admin",
        },
    )
    assert response.status_code == 200


def test_employee_cannot_list_experts(
    client: TestClient,
    employee_token: str,
) -> None:
    response = client.get(
        "/api/v1/experts",
        headers={"Authorization": f"Bearer {employee_token}"},
    )
    assert response.status_code == 403
