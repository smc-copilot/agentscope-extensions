"""WB/1 draft API. Only fixture metadata, no live calls or external grants."""

import copy
import json
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

pytestmark = pytest.mark.unit
G = "/api/v1/expert-governance"
CAT = G + "/workbench/catalog"
KINDS = ["SKILL", "KNOWLEDGE", "MCP"]


def registry():
    return [
        dict(
            kind=k,
            resource_ref=ref,
            name=name,
            source="registry",
            version="1",
            digest="",
            subjects=["user-admin"],
            tools=tools,
        )
        for k, ref, name, tools in zip(
            KINDS,
            ["review", "policies", "erp"],
            ["审核", "条款", "查询"],
            [[], [], ["lookup", "list"]],
            strict=True,
        )
    ]


def item(i):
    ref = registry()[i]
    config = [
        {},
        dict(identity_mode="employee", access="read", purpose="引用", scope="passages"),
        dict(identity_mode="employee", tools=["lookup"]),
    ][i]
    for k in ("subjects", "name", "tools"):
        ref.pop(k)
    return dict(
        **ref,
        item_id=str(uuid4()),
        required=True,
        sort_order=i,
        depends_on=[],
        config=config,
    )


def key():
    return {"Idempotency-Key": str(uuid4())}


@pytest.fixture
def doc(client, admin_token, as_mock, tmp_path):
    client.headers["Authorization"] = "Bearer " + admin_token
    file = tmp_path / "catalog.json"
    file.write_text(json.dumps(registry()))
    client.app.state.settings.workbench_catalog_path = file
    as_mock.agents["rec_1"] = {
        "id": "rec_1",
        "user_id": "user-admin",
        "editable": True,
        "source": "native",
        "data": {
            "id": "a",
            "system_prompt": "审阅",
            "name": "合同审核",
            "chat_config": {
                "context_config": {},
                "invite_config": {},
                "react_config": {"stop_on_reject": False},
            },
        },
    }
    r = client.post(
        G + "/bindings", json={"meta": {"name": "合同审核"}, "agent_id": "rec_1"}
    )
    url = "/api/v1/experts/" + r.json()["expert_id"]
    view = client.get(url + "/workbench").json()
    return url, view["draft"]


def test_catalog_scope(client, doc, developer_token):
    url, _ = doc
    other = {"Authorization": "Bearer " + developer_token}
    for k in KINDS:
        assert (
            client.get(CAT, params={"kind": k}, headers=other).json()["entries"] == []
        )
        res = client.get(CAT, params={"kind": k}).json()
        assert len(res["entries"]) == 1 and "subjects" not in res["entries"][0]
        assert (
            client.get(
                url + "/workbench/catalog", params={"kind": k}, headers=other
            ).status_code
            == 404
        )
    assert client.get(CAT, params={"kind": "unknown"}).status_code == 422


def test_roundtrip_and_preflight(client, doc, as_mock):
    url, d = doc
    assert d["edit_version"] == 0
    d["body"]["items"] = [item(i) for i in range(3)]
    d["body"]["name"] = "合同审核草稿"
    d["body"]["business"]["task"] = "证据\n核对"
    h = key()
    first = client.put(url + "/draft", json=d, headers=h)
    assert first.status_code == 200, first.text
    assert first.json()["edit_version"] == 1
    assert client.put(url + "/draft", json=d, headers=h).json()["replayed"]
    head = client.get(url + "/workbench").json()
    assert head["draft"]["body"] == d["body"]
    assert head["expert"]["name"] == "合同审核"
    assert not as_mock.create_calls and not as_mock.delete_calls
    d["body"]["description"] = "changed"
    assert (
        client.put(url + "/draft", json=d, headers=h).json()["detail"]["error_code"]
        == "IDEMPOTENCY_MISMATCH"
    )
    assert client.put(url + "/draft", json=d, headers=key()).status_code == 409
    pre = {"source_token": d["source_token"], "edit_version": 1}
    check = client.post(url + "/draft/preflight", json=pre).json()
    assert check["execution"] == "NOT_TESTED" and check["status"] == "BLOCKED"
    assert {"FIELD_REQUIRED", "ACCESS_UNTESTED"} <= {x["code"] for x in check["issues"]}
    assert client.post(
        url + "/draft/diff", json={**pre, "working_copy": d["body"]}
    ).json()["local_changes"] == ["/description"]
    assert client.get(url + "/workbench").json()["draft"] == head["draft"]
    assert (
        client.app.state.resource_store.get_active_plan(head["expert"]["expert_id"])
        is None
    )
    assert (
        client.app.state.resource_store.get_draft_plan(head["expert"]["expert_id"])
        is None
    )


@pytest.mark.parametrize(
    "bad",
    [
        "url",
        "tools",
        "identity",
        "scope",
        "secret",
        "digest",
        "cycle",
        "duplicate",
        "unregistered",
        "missing",
        "unknown",
        "coercion",
        "unsafe_prompt",
    ],
)
def test_invalid_config_cannot_create_head(client, doc, bad):
    url, d = doc
    s, k, m = items = [item(i) for i in range(3)]
    body = d["body"]
    body["items"] = items
    if bad == "url":
        m["config"]["url"] = "https://invalid.example/"
    if bad == "tools":
        m["config"]["tools"] = ["erase"]
    if bad == "identity":
        k["config"]["identity_mode"] = "admin"
    if bad == "scope":
        k["config"]["scope"] = "full"
    if bad == "secret":
        m["config"]["headers"] = {"Authorization": "secret"}
    if bad == "digest":
        s["digest"] = "a" * 64
    if bad == "cycle":
        s["depends_on"] = [m["item_id"]]
        m["depends_on"] = [s["item_id"]]
    if bad == "duplicate":
        items.append(copy.deepcopy(s))
    if bad == "unregistered":
        s["resource_ref"] = "unregistered"
    if bad == "missing":
        body.pop("items")
    if bad == "unknown":
        body["owner_id"] = "admin"
    if bad == "coercion":
        d["edit_version"] = False
    if bad == "unsafe_prompt":
        body["native"]["system_prompt"] = (
            "Authorization: Bearer example-synthetic-secret"
        )
    res = client.put(url + "/draft", json=d, headers=key())
    assert res.status_code in (409, 422), res.text
    assert client.get(url + "/workbench").json()["draft"]["edit_version"] == 0


def test_version_race(client, doc):
    url, d = doc

    def put(h):
        return client.put(url + "/draft", json=d, headers=h)

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(put, [key(), key()]))
        assert sorted(r.status_code for r in results) == [200, 409]
        d["edit_version"] = 1
        results = list(pool.map(put, [key()] * 2))
        assert sorted(r.json()["replayed"] for r in results) == [False, True]
    assert client.get(url + "/workbench").json()["draft"]["edit_version"] == 2


def test_drift_and_failed_source(client, doc, as_mock):
    url, d = doc
    assert client.put(url + "/draft", json=d, headers=key()).status_code == 200
    d["edit_version"] = 1
    as_mock.agents["rec_1"]["data"]["system_prompt"] = "变更"
    assert (
        client.put(url + "/draft", json=d, headers=key()).json()["detail"]["error_code"]
        == "SOURCE_CHANGED"
    )
    as_mock.fail_list = True
    assert client.put(url + "/draft", json=d, headers=key()).status_code == 503
    assert not client.get(url + "/workbench").json()["actions"]["edit"]["allowed"]


def test_atomic_failure(client, doc, monkeypatch):
    from agentscope_extensions.api import workbench_drafts

    url, d = doc

    def broken(*args):
        raise RuntimeError("abort write")

    monkeypatch.setattr(workbench_drafts, "event", broken)
    with pytest.raises(RuntimeError, match="abort write"):
        client.put(url + "/draft", json=d, headers=key())
    for table in ("expert_draft", "draft_receipt"):
        assert (
            client.app.state.db.execute(
                "SELECT count(*) AS n FROM " + table
            ).fetchone()["n"]
            == 0
        )


def test_native_projection_preserves_editable_fields(client, doc, as_mock):
    url, _ = doc
    native = as_mock.agents["rec_1"]["data"]["chat_config"]
    native["context_config"] = {
        "trigger_ratio": 0.8,
        "reserve_ratio": 0.1,
        "context_buffer_ratio": 0.2,
        "compression_fallback_to_truncation": True,
        "compression_tool_enabled": False,
        "max_image_num": 0,
        "tool_result_limit": 0,
        "summary_schema": {"example": "internal"},
    }
    native["react_config"] = {
        "max_iters": 0,
        "structured_output_grace_iters": 3,
        "stop_on_reject": False,
        "interruption_message": "pause",
        "interruption_raise_cancelled_error": False,
    }
    draft = client.get(url + "/workbench").json()["draft"]
    assert "summary_schema" not in str(draft)
    assert (
        draft["body"]["native"]["chat_config"]["react_config"] == native["react_config"]
    )
    assert client.put(url + "/draft", headers=key(), json=draft).status_code == 200
    draft["edit_version"] = 1
    chat = draft["body"]["native"]["chat_config"]
    chat["context_config"]["reserve_ratio"] = 0.81
    assert client.put(url + "/draft", headers=key(), json=draft).status_code == 422
    chat["context_config"]["reserve_ratio"] = 0.1
    chat["invite_config"] = {"invitable": True, "invite_description": None}
    assert client.put(url + "/draft", headers=key(), json=draft).status_code == 422


def test_partial_native_result_blocks_writes(client, doc, as_mock):
    url, d = doc
    as_mock.list_total_override = 15
    assert client.put(url + "/draft", json=d, headers=key()).status_code == 503
    assert not client.get(url + "/workbench").json()["actions"]["edit"]["allowed"]


def test_explicit_rebase(client, doc, as_mock):
    url, d = doc
    assert client.put(url + "/draft", headers=key(), json=d).status_code == 200
    as_mock.agents["rec_1"]["data"]["system_prompt"] = "更新后的提示"
    latest = client.get(url + "/workbench").json()
    next_draft = latest["draft"]
    next_draft["rebase_from"] = d["source_token"]
    next_draft["source_token"] = latest["source_token"]
    next_draft["body"]["native"] = latest["source"]["native"]
    assert client.put(url + "/draft", json=next_draft, headers=key()).status_code == 200
    assert client.get(url + "/workbench").json()["draft"]["edit_version"] == 2
