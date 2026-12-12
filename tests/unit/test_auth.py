"""Auth: consume trusted identity; Expert role gate; no X-User-ID spoof."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from agentscope_extensions.adapters.agentscope.client import AgentScopeClient
from agentscope_extensions.api.app import create_app
from agentscope_extensions.config import Settings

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


def test_employee_cannot_list_experts(
    client: TestClient,
    employee_token: str,
) -> None:
    response = client.get(
        "/api/v1/experts",
        headers={"Authorization": f"Bearer {employee_token}"},
    )
    assert response.status_code == 403


def test_forwarded_identity_from_agentscope(tmp_path: Path) -> None:
    """Extension consumes AgentScope-forwarded principal (no Casdoor re-login)."""
    settings = Settings(
        auth_mode="forwarded",
        identity_forward_secret="forward-secret-for-tests",
        sqlite_path=tmp_path / "fwd.db",
        agentscope_base_url="http://agentscope.test",
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/agent/" and request.method == "GET":
            return httpx.Response(200, json={"agents": [], "total": 0})
        return httpx.Response(404)

    app = create_app(
        settings,
        agentscope_client=AgentScopeClient(
            settings.agentscope_base_url,
            transport=httpx.MockTransport(handler),
        ),
        sqlite_path=settings.sqlite_path,
    )
    with TestClient(app) as client:
        denied = client.get("/api/v1/auth/me")
        assert denied.status_code == 401

        ok = client.get(
            "/api/v1/auth/me",
            headers={
                "X-AS-Identity-Proof": "forward-secret-for-tests",
                "X-AS-User-Subject": "as-user-1",
                "X-AS-User-Roles": "expert_developer",
                "X-AS-User-Name": "Dev From AS",
            },
        )
        assert ok.status_code == 200
        assert ok.json()["subject"] == "as-user-1"
        assert ok.json()["can_manage_experts"] is True
        assert ok.json()["auth_source"] == "agentscope_forwarded"

        spoof = client.get(
            "/api/v1/auth/me",
            headers={
                "X-AS-Identity-Proof": "forward-secret-for-tests",
                "X-AS-User-Subject": "as-user-1",
                "X-AS-User-Roles": "expert_developer",
                "X-User-ID": "other",
            },
        )
        assert spoof.status_code == 400

        employee = client.get(
            "/api/v1/experts",
            headers={
                "X-AS-Identity-Proof": "forward-secret-for-tests",
                "X-AS-User-Subject": "emp-1",
                "X-AS-User-Roles": "",
            },
        )
        assert employee.status_code == 403


def test_identity_contract_documents_boundary(client: TestClient) -> None:
    response = client.get("/api/v1/auth/identity-contract")
    assert response.status_code == 200
    body = response.json()
    assert body["casdoor_owner"] == "agentscope_native_identity_integration"
    assert "X-AS-User-Subject" in body["forwarded_headers"]
