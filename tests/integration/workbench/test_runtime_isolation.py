"""Workbench draft writes must not change assembly of a no-plan expert."""

from uuid import uuid4

import pytest

pytestmark = pytest.mark.unit
G = "/api/v1/expert-governance"
E = "/api/v1/experts"


def test_wb_11_07_draft_save_does_not_write_legacy_plans(client, admin_token, as_mock):
    client.headers["Authorization"] = "Bearer " + admin_token
    as_mock.agents["rec_run"] = {
        "id": "rec_run",
        "user_id": "user-admin",
        "editable": True,
        "source": "native",
        "data": {
            "id": "inner",
            "name": "运行隔离",
            "system_prompt": "draft",
            "chat_config": {
                "context_config": {},
                "react_config": {},
                "invite_config": {},
            },
        },
    }
    bound = client.post(
        G + "/bindings",
        json={"agent_id": "rec_run", "meta": {"name": "运行隔离"}},
    )
    assert bound.status_code == 201, bound.text
    expert_id = bound.json()["expert_id"]
    view = client.get(f"{E}/{expert_id}/workbench").json()
    saved = client.put(
        f"{E}/{expert_id}/draft",
        json={
            "schema_version": 1,
            "edit_version": 0,
            "source_token": view["source_token"],
            "body": view["draft"]["body"],
        },
        headers={"Idempotency-Key": str(uuid4())},
    )
    assert saved.status_code == 200, saved.text
    store = client.app.state.resource_store
    assert store.get_active_plan(expert_id) is None
    assert store.get_draft_plan(expert_id) is None
    assert not as_mock.create_calls
