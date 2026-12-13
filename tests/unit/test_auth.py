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


def test_identity_defaults_are_production_shaped() -> None:
    defaults = Settings(_env_file=None)
    assert defaults.auth_mode == "forwarded"
    assert defaults.native_identity_mode == "forwarded_header"


def test_production_rejects_dev_only_native_identity() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Settings(
            env="production",
            auth_mode="forwarded",
            identity_forward_secret="a-real-secret",
            native_identity_mode="identity_dev_only",
        )


def test_native_user_header_ignored_without_validated_proof() -> None:
    from agentscope_extensions.auth.native_identity import (
        NativeIdentityState,
        resolve_admin_native_user,
    )
    from agentscope_extensions.auth.principal import Principal, Role

    settings = Settings(
        auth_mode="mock",
        native_identity_mode="forwarded_header",
        mock_jwt_secret="native-identity-secret-32bytes!!!",
    )
    principal = Principal(subject="user-admin", roles=[Role.PLATFORM_ADMIN])
    native_user, state = resolve_admin_native_user(
        principal,
        {"X-AS-Native-User-Id": "attacker-native"},
        settings,
    )
    assert native_user is None
    assert state is NativeIdentityState.UNMAPPED


def test_native_user_header_trusted_after_forwarded_proof() -> None:
    from agentscope_extensions.auth.native_identity import (
        NativeIdentityState,
        resolve_admin_native_user,
    )
    from agentscope_extensions.auth.principal import Principal, Role

    settings = Settings(
        auth_mode="forwarded",
        identity_forward_secret="forward-secret-for-tests",
    )
    principal = Principal(
        subject="as-user-1",
        roles=[Role.PLATFORM_ADMIN],
        raw_claims={"source": "agentscope_forwarded"},
    )
    native_user, state = resolve_admin_native_user(
        principal,
        {"x-as-native-user-id": "native-7"},
        settings,
    )
    assert native_user == "native-7"
    assert state is NativeIdentityState.MAPPED


def test_dev_only_mapping_requires_development_and_mock() -> None:
    from agentscope_extensions.auth.native_identity import (
        NativeIdentityState,
        resolve_admin_native_user,
    )
    from agentscope_extensions.auth.principal import Principal, Role

    principal = Principal(subject="user-admin", roles=[Role.PLATFORM_ADMIN])
    dev = Settings(
        auth_mode="mock",
        native_identity_mode="identity_dev_only",
        mock_jwt_secret="native-identity-secret-32bytes!!!",
    )
    assert resolve_admin_native_user(principal, None, dev) == (
        "user-admin",
        NativeIdentityState.MAPPED,
    )

    forwarded = Settings(
        auth_mode="forwarded",
        native_identity_mode="identity_dev_only",
        identity_forward_secret="forward-secret-for-tests",
    )
    assert resolve_admin_native_user(principal, None, forwarded) == (
        None,
        NativeIdentityState.UNMAPPED,
    )


def test_identity_contract_documents_boundary(client: TestClient) -> None:
    response = client.get("/api/v1/auth/identity-contract")
    assert response.status_code == 200
    body = response.json()
    assert body["casdoor_owner"] == "agentscope_native_identity_integration"
    assert "X-AS-User-Subject" in body["forwarded_headers"]
