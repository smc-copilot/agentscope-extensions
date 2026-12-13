"""Governance scope and the admin-actor gate on management routes."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from agentscope_extensions.auth.principal import ActorContext, Role
from agentscope_extensions.auth.verifiers import MockJwtVerifier

pytestmark = pytest.mark.unit

OVERVIEW = "/api/v1/expert-governance/overview"


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _create(client: TestClient, token: str, name: str) -> dict:
    response = client.post(
        "/api/v1/experts",
        headers=_auth(token),
        json={"name": name, "mode": "create_agent"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_overview_requires_authentication(client: TestClient) -> None:
    assert client.get(OVERVIEW).status_code == 401


def test_overview_rejects_runtime_actor_context(
    client: TestClient,
    mock_verifier: MockJwtVerifier,
) -> None:
    runtime_admin = mock_verifier.issue(
        subject="user-admin",
        roles=[Role.PLATFORM_ADMIN],
        actor_context=ActorContext.RUNTIME,
    )
    assert client.get(OVERVIEW, headers=_auth(runtime_admin)).status_code == 403


def test_overview_rejects_employee(
    client: TestClient,
    employee_token: str,
) -> None:
    assert client.get(OVERVIEW, headers=_auth(employee_token)).status_code == 403


def test_expert_routes_require_admin_actor_context(
    client: TestClient,
    mock_verifier: MockJwtVerifier,
) -> None:
    runtime_admin = mock_verifier.issue(
        subject="user-admin",
        roles=[Role.PLATFORM_ADMIN],
        actor_context=ActorContext.RUNTIME,
    )
    listed = client.get("/api/v1/experts", headers=_auth(runtime_admin))
    assert listed.status_code == 403
    assert (
        client.get(
            "/api/v1/taxonomies/categories",
            headers=_auth(runtime_admin),
        ).status_code
        == 403
    )


def test_developer_scope_excludes_other_owners(
    client: TestClient,
    admin_token: str,
    developer_token: str,
) -> None:
    admin_expert = _create(client, admin_token, "Admin Owned")
    dev_expert = _create(client, developer_token, "Dev Owned")

    dev_list = client.get("/api/v1/experts", headers=_auth(developer_token)).json()
    assert [e["expert_id"] for e in dev_list] == [dev_expert["expert_id"]]

    admin_list = client.get("/api/v1/experts", headers=_auth(admin_token)).json()
    assert {e["expert_id"] for e in admin_list} == {
        admin_expert["expert_id"],
        dev_expert["expert_id"],
    }


def test_out_of_scope_detail_and_patch_return_404(
    client: TestClient,
    admin_token: str,
    developer_token: str,
) -> None:
    admin_expert = _create(client, admin_token, "Admin Owned")
    expert_id = admin_expert["expert_id"]

    assert (
        client.get(
            f"/api/v1/experts/{expert_id}",
            headers=_auth(developer_token),
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/experts/{expert_id}",
            headers=_auth(developer_token),
            json={"description": "nope"},
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/v1/experts/{expert_id}",
            headers=_auth(developer_token),
        ).status_code
        == 404
    )


def test_overview_scope_limits_developer_rows(
    client: TestClient,
    admin_token: str,
    developer_token: str,
    as_mock,
) -> None:
    _create(client, admin_token, "Admin Owned")
    _create(client, developer_token, "Dev Owned")
    as_mock.share_all = True

    body = client.get(OVERVIEW, headers=_auth(developer_token)).json()
    assert body["governance"]["visible_count"] == 1
    managed = [i for i in body["items"] if i["relation"] == "managed"]
    assert [i["expert"]["name"] for i in managed] == ["Dev Owned"]
    # The other owner's binding is never disclosed, only marked unavailable.
    restricted = [i for i in body["items"] if i["relation"] == "restricted"]
    assert restricted
    assert all(i["expert"] is None for i in restricted)


def test_patch_cannot_reactivate_archived_expert(
    client: TestClient,
    admin_token: str,
) -> None:
    created = _create(client, admin_token, "To Archive")
    expert_id = created["expert_id"]
    assert (
        client.delete(
            f"/api/v1/experts/{expert_id}",
            headers=_auth(admin_token),
        ).status_code
        == 200
    )

    reactivate = client.patch(
        f"/api/v1/experts/{expert_id}",
        headers=_auth(admin_token),
        json={"status": "active"},
    )
    assert reactivate.status_code == 409
    assert reactivate.json()["detail"]["error_code"] == "ARCHIVED_NOT_REACTIVATABLE"


def test_patch_rejects_non_enterprise_fields(
    client: TestClient,
    admin_token: str,
) -> None:
    created = _create(client, admin_token, "Rebind Attempt")
    rebind = client.patch(
        f"/api/v1/experts/{created['expert_id']}",
        headers=_auth(admin_token),
        json={"agent_id": "rec_other"},
    )
    assert rebind.status_code == 422

    reread = client.get(
        f"/api/v1/experts/{created['expert_id']}",
        headers=_auth(admin_token),
    ).json()
    assert reread["agent_id"] == created["agent_id"]


def test_binding_health_follows_the_viewer_not_the_owner(
    client: TestClient,
    admin_token: str,
    developer_token: str,
    as_mock,
) -> None:
    """Owner-visible agents must not look healthy to a viewer who cannot see them."""
    created = _create(client, admin_token, "Admin Owned")
    # Hand governance ownership to the developer while the native agent stays
    # with the admin's native user.
    guard = client.app.state.db_guard
    with guard.lock:
        guard.conn.execute(
            "UPDATE experts SET owner_id = 'user-dev' WHERE expert_id = ?",
            (created["expert_id"],),
        )
        guard.conn.commit()

    detail = client.get(
        f"/api/v1/experts/{created['expert_id']}",
        headers=_auth(developer_token),
    )
    assert detail.status_code == 200
    assert detail.json()["binding_health"] == "UNHEALTHY"
    assert detail.json()["binding_healthy"] is False

    as_mock.share_all = True
    shared = client.get(
        f"/api/v1/experts/{created['expert_id']}",
        headers=_auth(developer_token),
    )
    assert shared.json()["binding_health"] == "HEALTHY"
