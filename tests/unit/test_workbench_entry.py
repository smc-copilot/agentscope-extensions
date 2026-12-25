"""The native, non-idempotent POST must only be dispatched by the claim winner."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

pytestmark = pytest.mark.unit
G = "/api/v1/expert-governance"
INTENTS = G + "/create-intents"
B = G + "/bindings"


def headers(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def entry(client, admin_token, as_mock):
    client.headers.update(headers(admin_token))
    as_mock.agents["rec_1"] = {
        "id": "rec_1",
        "user_id": "user-admin",
        "editable": True,
        "source": "native",
        "data": {"id": "inner", "name": "合同审核", "system_prompt": "引用条款"},
    }
    return {"op": str(uuid4()), "intent_hash": "1" * 64, "meta": {"name": "合同审核"}}


def test_single_dispatch_then_bind(client, entry, as_mock, developer_token):
    op = INTENTS + "/" + entry["op"]
    assert client.post(INTENTS, json=entry).status_code == 201
    assert client.post(INTENTS, json=entry).status_code == 200
    assert (
        client.post(INTENTS, json={**entry, "intent_hash": "2" * 64}).status_code == 409
    )
    assert client.get(op, headers=headers(developer_token)).status_code == 404
    assert client.get(INTENTS, headers=headers(developer_token)).json() == []
    claim = {"intent_hash": entry["intent_hash"]}
    with ThreadPoolExecutor(4) as pool:
        rows = list(
            pool.map(lambda _: client.post(op + "/claim", json=claim).json(), range(6))
        )
    assert sum(r["dispatch"] for r in rows) == 1
    assert client.get(op).json()["phase"] == "DISPATCHED"
    bind = {"op": entry["op"], "agent_id": "rec_1", "meta": entry["meta"]}
    assert client.post(B, json=bind).status_code == 409
    for _ in range(2):
        assert (
            client.post(op + "/result", json={"agent_id": "rec_1"}).status_code == 200
        )
    assert client.post(op + "/result", json={"rejected_422": True}).status_code == 409
    assert client.post(B, json={**bind, "agent_id": "inner"}).status_code == 409
    first = client.post(B, json=bind)
    assert first.status_code == 201, first.text
    assert first.json()["status"] == "draft"
    assert client.post(B, json=bind).status_code == 200
    assert client.get(INTENTS).json() == []
    assert client.get(op).json()["expert_id"] == first.json()["expert_id"]
    assert not as_mock.create_calls and not as_mock.delete_calls


def test_access_and_input(client, entry):
    for field in ("owner_id", "status", "system_prompt"):
        assert (
            client.post(
                INTENTS, json={**entry, "meta": {**entry["meta"], field: "injected"}}
            ).status_code
            == 422
        )
    assert (
        client.post(
            INTENTS, json=entry, headers={"Origin": "https://untrusted.invalid"}
        ).status_code
        == 403
    )
    assert (
        client.post(
            INTENTS,
            content='{"op":1,"op":2}',
            headers={"Content-Type": "application/json"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            INTENTS,
            content=b"x" * 1048577,
            headers={"Content-Type": "application/json"},
        ).status_code
        == 413
    )
    assert client.get(INTENTS).json() == []
    assert client.post(INTENTS, json=entry).status_code == 201
    op = INTENTS + "/" + entry["op"]
    assert client.post(op + "/close", json={}).status_code == 200
    assert not client.post(
        op + "/claim", json={"intent_hash": entry["intent_hash"]}
    ).json()["dispatch"]
    assert client.get(INTENTS).headers["cache-control"] == "no-store"
    client.headers.pop("Authorization")
    assert client.get(INTENTS).status_code == 401


def test_adoption_draft_only(client, entry, as_mock, developer_token):
    bind = {"agent_id": "rec_1", "meta": entry["meta"]}
    assert client.post(B, json={**bind, "status": "active"}).status_code == 422
    res = client.post(B, json=bind)
    assert res.status_code == 201
    url = "/api/v1/experts/" + res.json()["expert_id"] + "/workbench"
    assert client.get(url, headers=headers(developer_token)).status_code in (403, 404)
    view = client.get(url).json()
    assert view["actions"]["edit"]["allowed"]
    assert "credential" not in str(view["model"])
    assert not as_mock.create_calls


def test_postgres_migration_does_not_execute_comment_fragments():
    from agentscope_extensions.storage.postgres import statements_from_script

    script = "-- two clauses; not a statement\nCREATE TABLE x (id TEXT);"
    assert statements_from_script(script) == ["CREATE TABLE x (id TEXT)"]
