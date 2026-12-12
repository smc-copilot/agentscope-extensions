"""Expert and taxonomy CRUD."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.unit


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_create_list_search_expert(
    client: TestClient,
    admin_token: str,
    as_mock,
) -> None:
    created = client.post(
        "/api/v1/experts",
        headers=_auth(admin_token),
        json={"name": "Alpha Bot", "description": "first", "mode": "create_agent"},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["name"] == "Alpha Bot"
    assert body["agent_id"].startswith("agent_")
    assert body["owner_id"] == "user-admin"
    assert body["binding_healthy"] is True
    assert body["debug_url"].endswith(f"/ui/agents/{body['agent_id']}")
    assert as_mock.create_calls[0]["user_id"] == "user-admin"

    listed = client.get("/api/v1/experts", headers=_auth(admin_token))
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    searched = client.get(
        "/api/v1/experts",
        headers=_auth(admin_token),
        params={"q": "Alpha"},
    )
    assert len(searched.json()) == 1
    empty = client.get(
        "/api/v1/experts",
        headers=_auth(admin_token),
        params={"q": "zzz"},
    )
    assert empty.json() == []


def test_bind_existing_agent(
    client: TestClient,
    admin_token: str,
    as_mock,
) -> None:
    as_mock.agents["agent_existing"] = {
        "id": "agent_existing",
        "user_id": "user-admin",
        "data": {"id": "agent_existing", "name": "Existing"},
    }
    response = client.post(
        "/api/v1/experts",
        headers=_auth(admin_token),
        json={
            "name": "Bound",
            "mode": "bind_existing",
            "agent_id": "agent_existing",
        },
    )
    assert response.status_code == 201
    assert response.json()["agent_id"] == "agent_existing"


def test_bind_invisible_agent_rejected(
    client: TestClient,
    admin_token: str,
) -> None:
    response = client.post(
        "/api/v1/experts",
        headers=_auth(admin_token),
        json={
            "name": "Nope",
            "mode": "bind_existing",
            "agent_id": "missing",
        },
    )
    assert response.status_code == 400


def test_update_and_detail_health(
    client: TestClient,
    admin_token: str,
) -> None:
    created = client.post(
        "/api/v1/experts",
        headers=_auth(admin_token),
        json={"name": "Beta", "mode": "create_agent"},
    ).json()
    expert_id = created["expert_id"]
    patched = client.patch(
        f"/api/v1/experts/{expert_id}",
        headers=_auth(admin_token),
        json={"description": "updated", "status": "active"},
    )
    assert patched.status_code == 200
    assert patched.json()["description"] == "updated"
    assert patched.json()["status"] == "active"

    detail = client.get(
        f"/api/v1/experts/{expert_id}",
        headers=_auth(admin_token),
    )
    assert detail.status_code == 200
    assert detail.json()["binding_healthy"] is True


def test_taxonomy_crud(client: TestClient, admin_token: str) -> None:
    cat = client.post(
        "/api/v1/taxonomies/categories",
        headers=_auth(admin_token),
        json={"name": "Sales"},
    )
    assert cat.status_code == 201
    category_id = cat.json()["id"]

    folder = client.post(
        "/api/v1/taxonomies/folders",
        headers=_auth(admin_token),
        json={"name": "Q1", "category_id": category_id},
    )
    assert folder.status_code == 201

    tag = client.post(
        "/api/v1/taxonomies/tags",
        headers=_auth(admin_token),
        json={"name": "priority"},
    )
    assert tag.status_code == 201

    assert (
        len(
            client.get(
                "/api/v1/taxonomies/categories",
                headers=_auth(admin_token),
            ).json()
        )
        == 1
    )
    assert (
        len(
            client.get(
                "/api/v1/taxonomies/folders",
                headers=_auth(admin_token),
            ).json()
        )
        == 1
    )
    assert (
        len(
            client.get(
                "/api/v1/taxonomies/tags",
                headers=_auth(admin_token),
            ).json()
        )
        == 1
    )

    expert = client.post(
        "/api/v1/experts",
        headers=_auth(admin_token),
        json={
            "name": "Tagged",
            "mode": "create_agent",
            "category_id": category_id,
            "folder_id": folder.json()["id"],
            "tag_ids": [tag.json()["id"]],
        },
    )
    assert expert.status_code == 201
    assert expert.json()["tag_ids"] == [tag.json()["id"]]
