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
    assert body["binding_health"] == "HEALTHY"
    assert body["binding_healthy"] is True
    assert body["debug_url"].endswith(f"/chat/{body['agent_id']}")
    assert as_mock.create_calls[0]["user_id"] == "user-admin"

    listed = client.get("/api/v1/experts", headers=_auth(admin_token))
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["binding_health"] is None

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


def test_bind_data_id_only_rejected(
    client: TestClient,
    admin_token: str,
    as_mock,
) -> None:
    as_mock.agents["rec_1"] = {
        "id": "rec_1",
        "user_id": "user-admin",
        "data": {"id": "data_only", "name": "Nested"},
    }
    response = client.post(
        "/api/v1/experts",
        headers=_auth(admin_token),
        json={
            "name": "Nope",
            "mode": "bind_existing",
            "agent_id": "data_only",
        },
    )
    assert response.status_code == 400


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
    assert detail.json()["binding_health"] == "HEALTHY"
    assert detail.json()["binding_healthy"] is True


def test_detail_unknown_when_agentscope_errors(
    client: TestClient,
    admin_token: str,
    as_mock,
) -> None:
    created = client.post(
        "/api/v1/experts",
        headers=_auth(admin_token),
        json={"name": "Gamma", "mode": "create_agent"},
    ).json()
    as_mock.fail_list = True
    detail = client.get(
        f"/api/v1/experts/{created['expert_id']}",
        headers=_auth(admin_token),
    )
    assert detail.status_code == 200
    assert detail.json()["binding_health"] == "UNKNOWN"
    assert detail.json()["binding_healthy"] is None


def test_soft_delete_archives_expert(
    client: TestClient,
    admin_token: str,
    as_mock,
) -> None:
    created = client.post(
        "/api/v1/experts",
        headers=_auth(admin_token),
        json={"name": "Gone", "mode": "create_agent"},
    ).json()
    expert_id = created["expert_id"]
    agent_id = created["agent_id"]
    deleted = client.delete(
        f"/api/v1/experts/{expert_id}",
        headers=_auth(admin_token),
    )
    assert deleted.status_code == 200
    assert deleted.json()["status"] == "archived"
    assert deleted.json()["deleted_at"] is not None

    listed = client.get("/api/v1/experts", headers=_auth(admin_token))
    assert all(item["expert_id"] != expert_id for item in listed.json())

    missing = client.get(
        f"/api/v1/experts/{expert_id}",
        headers=_auth(admin_token),
    )
    assert missing.status_code == 404

    archived = client.get(
        f"/api/v1/experts/{expert_id}",
        headers=_auth(admin_token),
        params={"include_archived": True},
    )
    assert archived.status_code == 200
    assert archived.json()["status"] == "archived"

    with_archived = client.get(
        "/api/v1/experts",
        headers=_auth(admin_token),
        params={"include_archived": True},
    )
    assert any(item["expert_id"] == expert_id for item in with_archived.json())

    # Idempotent archive
    again = client.delete(
        f"/api/v1/experts/{expert_id}",
        headers=_auth(admin_token),
    )
    assert again.status_code == 200
    assert again.json()["status"] == "archived"

    # Native agent must still exist
    assert agent_id in as_mock.agents


def test_invalid_taxonomy_refs_return_400(
    client: TestClient,
    admin_token: str,
) -> None:
    response = client.post(
        "/api/v1/experts",
        headers=_auth(admin_token),
        json={
            "name": "Bad",
            "mode": "create_agent",
            "category_id": "cat_missing",
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"]["error_code"] == "INVALID_CATEGORY"


def test_persist_failure_keeps_native_agent(
    client: TestClient,
    admin_token: str,
    as_mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No compensating delete: a created Agent is recoverable via bind_existing."""
    from agentscope_extensions.experts import store as store_mod

    def boom(self, expert):  # noqa: ANN001
        raise RuntimeError("simulated db failure")

    monkeypatch.setattr(store_mod.ExpertStore, "create_expert", boom)
    response = client.post(
        "/api/v1/experts",
        headers=_auth(admin_token),
        json={"name": "Orphan", "mode": "create_agent"},
    )
    assert response.status_code == 500
    assert as_mock.delete_calls == []
    assert len(as_mock.agents) == 1

    detail = response.json()["detail"]
    assert detail["error_code"] == "PERSIST_FAILED"
    assert detail["agent_id"] in as_mock.agents
    assert detail["recovery"] == "bind_existing"


def test_persist_failure_records_orphan_for_recovery(
    client: TestClient,
    admin_token: str,
    as_mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from agentscope_extensions.experts import store as store_mod

    original = store_mod.ExpertStore.create_expert

    def boom(self, expert):  # noqa: ANN001
        raise RuntimeError("simulated db failure")

    monkeypatch.setattr(store_mod.ExpertStore, "create_expert", boom)
    response = client.post(
        "/api/v1/experts",
        headers=_auth(admin_token),
        json={"name": "OrphanKeep", "mode": "create_agent"},
    )
    assert response.status_code == 500
    detail = response.json()["detail"]
    assert detail["orphan_record_id"]
    agent_id = detail["agent_id"]

    # The recorded agent is still bindable once the database recovers.
    monkeypatch.setattr(store_mod.ExpertStore, "create_expert", original)
    recovered = client.post(
        "/api/v1/experts",
        headers=_auth(admin_token),
        json={"name": "OrphanKeep", "mode": "bind_existing", "agent_id": agent_id},
    )
    assert recovered.status_code == 201, recovered.text
    assert recovered.json()["agent_id"] == agent_id
    assert as_mock.delete_calls == []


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

    # Referenced taxonomy deletes return 409
    assert (
        client.delete(
            f"/api/v1/taxonomies/categories/{category_id}",
            headers=_auth(admin_token),
        ).status_code
        == 409
    )
    assert (
        client.delete(
            f"/api/v1/taxonomies/folders/{folder.json()['id']}",
            headers=_auth(admin_token),
        ).status_code
        == 409
    )
    assert (
        client.delete(
            f"/api/v1/taxonomies/tags/{tag.json()['id']}",
            headers=_auth(admin_token),
        ).status_code
        == 409
    )

    # Duplicate folder name under same category → 409
    dup = client.post(
        "/api/v1/taxonomies/folders",
        headers=_auth(admin_token),
        json={"name": "Q1", "category_id": category_id},
    )
    assert dup.status_code == 409


def test_production_rejects_mock_auth() -> None:
    from pydantic import ValidationError

    from agentscope_extensions.config import Settings

    with pytest.raises(ValidationError):
        Settings(env="production", auth_mode="mock")
