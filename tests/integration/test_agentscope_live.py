"""Live AgentScope scenarios A/B/C/E against the deployed gateway."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from tests.integration.conftest import skip_without_live

from agentscope_extensions.adapters.agentscope.client import (
    AgentScopeClient,
    AgentScopeError,
)
from agentscope_extensions.api.app import create_app
from agentscope_extensions.auth.principal import Role
from agentscope_extensions.auth.verifiers import MockJwtVerifier
from agentscope_extensions.config import Settings

pytestmark = [pytest.mark.integration, skip_without_live]


def test_scenario_a_create(
    client: TestClient,
    auth_header: dict[str, str],
    as_client: AgentScopeClient,
    as_url: str,
    http_raw: httpx.Client,
    it_prefix: str,
) -> None:
    name = f"{it_prefix}-create"
    created = client.post(
        "/api/v1/experts",
        headers=auth_header,
        json={
            "name": name,
            "description": "scenario A",
            "mode": "create_agent",
            "system_prompt": "integration test agent",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    agent_id = body["agent_id"]
    assert body["binding_health"] == "HEALTHY"
    assert body["debug_url"] == f"{as_url}/chat/{agent_id}"

    agents = as_client.list_agents("admin")
    assert any(str(a.get("id")) == agent_id for a in agents)

    detail = client.get(
        f"/api/v1/experts/{body['expert_id']}",
        headers=auth_header,
    )
    assert detail.status_code == 200
    assert detail.json()["binding_health"] == "HEALTHY"

    spa = http_raw.get(
        f"/chat/{agent_id}",
        headers={"Accept": "text/html"},
    )
    assert spa.status_code == 200
    assert "text/html" in spa.headers.get("content-type", "")


def test_scenario_b_bind(
    client: TestClient,
    auth_header: dict[str, str],
    as_client: AgentScopeClient,
    it_prefix: str,
) -> None:
    name = f"{it_prefix}-bind-native"
    record_id = as_client.create_agent("admin", name=name)
    assert record_id

    agents = as_client.list_agents("admin")
    matched = next(a for a in agents if str(a.get("id")) == record_id)
    data_id = str((matched.get("data") or {}).get("id") or "")

    bound = client.post(
        "/api/v1/experts",
        headers=auth_header,
        json={
            "name": f"{it_prefix}-bound",
            "mode": "bind_existing",
            "agent_id": record_id,
        },
    )
    assert bound.status_code == 201, bound.text
    assert bound.json()["agent_id"] == record_id
    assert bound.json()["binding_health"] == "HEALTHY"

    missing = client.post(
        "/api/v1/experts",
        headers=auth_header,
        json={
            "name": f"{it_prefix}-missing",
            "mode": "bind_existing",
            "agent_id": "does-not-exist-zzzz",
        },
    )
    assert missing.status_code == 400

    if data_id and data_id != record_id:
        rejected = client.post(
            "/api/v1/experts",
            headers=auth_header,
            json={
                "name": f"{it_prefix}-data-id",
                "mode": "bind_existing",
                "agent_id": data_id,
            },
        )
        assert rejected.status_code == 400


def test_scenario_c_edit_archive(
    client: TestClient,
    auth_header: dict[str, str],
    as_client: AgentScopeClient,
    it_prefix: str,
) -> None:
    cat = client.post(
        "/api/v1/taxonomies/categories",
        headers=auth_header,
        json={"name": f"{it_prefix}-cat"},
    )
    assert cat.status_code == 201
    category_id = cat.json()["id"]

    created = client.post(
        "/api/v1/experts",
        headers=auth_header,
        json={
            "name": f"{it_prefix}-edit",
            "mode": "create_agent",
            "category_id": category_id,
        },
    )
    assert created.status_code == 201, created.text
    expert_id = created.json()["expert_id"]
    agent_id = created.json()["agent_id"]

    patched = client.patch(
        f"/api/v1/experts/{expert_id}",
        headers=auth_header,
        json={"description": "updated-by-it", "status": "active"},
    )
    assert patched.status_code == 200
    assert patched.json()["description"] == "updated-by-it"

    reread = client.get(f"/api/v1/experts/{expert_id}", headers=auth_header)
    assert reread.json()["description"] == "updated-by-it"
    assert reread.json()["status"] == "active"

    archived = client.delete(
        f"/api/v1/experts/{expert_id}",
        headers=auth_header,
    )
    assert archived.status_code == 200
    assert archived.json()["status"] == "archived"

    listed = client.get("/api/v1/experts", headers=auth_header)
    assert all(item["expert_id"] != expert_id for item in listed.json())

    agents = as_client.list_agents("admin")
    assert any(str(a.get("id")) == agent_id for a in agents)


def test_scenario_e_upstream_fault(
    tmp_path: Path,
    mock_verifier: MockJwtVerifier,
    auth_header: dict[str, str],
    as_url: str,
    as_origin: str,
    as_basic_user: str,
) -> None:
    # Closed local port → UNAVAILABLE / TIMEOUT
    dead_settings = Settings(
        auth_mode="mock",
        native_identity_mode="identity_dev_only",
        mock_jwt_secret="phase1-it-secret-32bytes-minimum!!!!",
        mock_token_issuer="agentscope-extensions-mock",
        mock_token_audience="agentscope-extensions",
        agentscope_base_url="http://127.0.0.1:9",
        agentscope_timeout_seconds=2.0,
        agentscope_identity_mode="forward_subject",
        sqlite_path=tmp_path / "dead.db",
        native_ui_base_url=as_url,
    )
    dead_client = AgentScopeClient(
        "http://127.0.0.1:9",
        timeout=2.0,
        identity_mode="forward_subject",
    )
    app = create_app(
        dead_settings,
        jwt_verifier=mock_verifier,
        agentscope_client=dead_client,
        sqlite_path=dead_settings.sqlite_path,
    )
    with TestClient(app) as test_client:
        # Seed an expert row without going through AgentScope create by
        # binding against a fake id will fail; instead create via store after
        # temporarily pointing isn't possible. Use create and expect 502/504.
        created = test_client.post(
            "/api/v1/experts",
            headers=auth_header,
            json={"name": "dead-create", "mode": "create_agent"},
        )
        assert created.status_code in (502, 504), created.text
        detail = created.json()["detail"]
        assert detail["error_code"] in (
            "AGENTSCOPE_UNAVAILABLE",
            "AGENTSCOPE_TIMEOUT",
        )
        listed = test_client.get("/api/v1/experts", headers=auth_header)
        assert listed.json() == []

    # Wrong Basic credentials against the live gateway
    bad = AgentScopeClient(
        as_url,
        timeout=30.0,
        identity_mode="gateway_service_account",
        basic_user=as_basic_user,
        basic_password="definitely-wrong-password",
        tls_verify=False,
        origin=as_origin,
    )
    try:
        with pytest.raises(AgentScopeError) as exc_info:
            bad.list_agents("admin")
        assert exc_info.value.error_code == "AGENTSCOPE_AUTH_FAILED"
    finally:
        bad.close()


def test_scenario_d_identity_mock_gate(
    client: TestClient,
    mock_verifier: MockJwtVerifier,
) -> None:
    employee = mock_verifier.issue(
        subject="employee",
        roles=[],
        name="Employee",
    )
    denied = client.get(
        "/api/v1/experts",
        headers={"Authorization": f"Bearer {employee}"},
    )
    assert denied.status_code == 403

    admin = mock_verifier.issue(
        subject="admin2",
        roles=[Role.PLATFORM_ADMIN],
        name="Admin2",
    )
    allowed = client.get(
        "/api/v1/experts",
        headers={"Authorization": f"Bearer {admin}"},
    )
    assert allowed.status_code == 200

    spoof = client.get(
        "/api/v1/experts",
        headers={
            "Authorization": f"Bearer {admin}",
            "X-User-ID": "someone-else",
        },
    )
    assert spoof.status_code == 400
