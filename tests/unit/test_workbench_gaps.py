"""Gap tests for remaining W01–W11 workbench clauses."""

from uuid import uuid4

import pytest

pytestmark = pytest.mark.unit
G = "/api/v1/expert-governance"
E = "/api/v1/experts"


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def bind(client, as_mock, name="行业分析专家"):
    as_mock.agents["rec_gap"] = {
        "id": "rec_gap",
        "user_id": "user-admin",
        "editable": True,
        "source": "native",
        "data": {
            "id": "inner",
            "name": name,
            "system_prompt": "引用",
            "chat_config": {
                "context_config": {},
                "react_config": {},
                "invite_config": {},
            },
        },
    }
    res = client.post(
        G + "/bindings", json={"agent_id": "rec_gap", "meta": {"name": name}}
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_wb_02_01_employee_approver_runtime_cannot_write(
    client, admin_token, as_mock, employee_token, approver_token
):
    client.headers.update(auth(admin_token))
    expert = bind(client, as_mock)
    url = f"{E}/{expert['expert_id']}/workbench"
    before = client.app.state.db.execute(
        "SELECT count(*) AS n FROM experts"
    ).fetchone()["n"]
    for token in (employee_token, approver_token):
        headers = auth(token)
        assert client.get(url, headers=headers).status_code == 403
        assert client.get(G + "/create-intents", headers=headers).status_code == 403
        assert (
            client.post(
                G + "/bindings",
                json={"agent_id": "rec_gap", "meta": {"name": "x"}},
                headers=headers,
            ).status_code
            == 403
        )
        assert client.get(G + "/workbench/defaults", headers=headers).status_code == 403
    after = client.app.state.db.execute("SELECT count(*) AS n FROM experts").fetchone()[
        "n"
    ]
    assert after == before
    drafts = client.app.state.db.execute(
        "SELECT count(*) AS n FROM expert_draft"
    ).fetchone()["n"]
    assert drafts == 0


def test_wb_05_01_workbench_exposes_exact_owners_and_capabilities(
    client, admin_token, as_mock
):
    client.headers.update(auth(admin_token))
    expert = bind(client, as_mock)
    view = client.get(f"{E}/{expert['expert_id']}/workbench").json()
    assert view["expert"]["expert_id"] == expert["expert_id"]
    assert view["owners"] == {
        "governance": expert["owner_id"],
        "native": expert["native_owner_id"],
    }
    assert view["capabilities"]["can_debug"] is True
    assert view["capabilities"]["can_edit_metadata"] is True
    assert view["actions"]["debug_source"]["allowed"] is True
    assert "credential" not in str(view["model"])


def test_wb_10_01_readonly_asset_and_runtime_roundtrip(
    client, admin_token, as_mock, tmp_path
):
    client.headers.update(auth(admin_token))
    catalog = tmp_path / "catalog.json"
    catalog.write_text(
        """[
          {"kind":"READONLY_ASSET","resource_ref":"rule-1","name":"只读规则","source":"registry","version":"1","digest":"","subjects":["user-admin"],"tools":[],"allow_full":false,"description":"规则","dependencies":[]},
          {"kind":"RUNTIME","resource_ref":"env-1","name":"登记环境","source":"registry","version":"1","digest":"","subjects":["user-admin"],"tools":[],"allow_full":false,"description":"环境","dependencies":[]}
        ]""",
        encoding="utf-8",
    )
    client.app.state.settings.workbench_catalog_path = catalog
    expert = bind(client, as_mock)
    url = f"{E}/{expert['expert_id']}"
    for kind in ("READONLY_ASSET", "RUNTIME"):
        res = client.get(url + "/workbench/catalog", params={"kind": kind}).json()
        assert res["source_state"] == "OK"
        assert len(res["entries"]) == 1
        assert res["entries"][0]["kind"] == kind
    view = client.get(url + "/workbench").json()
    body = view["draft"]["body"]
    asset_id = str(uuid4())
    runtime_id = str(uuid4())
    body["items"] = [
        {
            "item_id": asset_id,
            "kind": "READONLY_ASSET",
            "resource_ref": "rule-1",
            "source": "registry",
            "version": "1",
            "digest": "",
            "required": False,
            "depends_on": [],
            "config": {"read_only": True},
            "sort_order": 0,
        },
        {
            "item_id": runtime_id,
            "kind": "RUNTIME",
            "resource_ref": "env-1",
            "source": "registry",
            "version": "1",
            "digest": "",
            "required": True,
            "depends_on": [],
            "config": {},
            "sort_order": 1,
        },
    ]
    body["runtime_profile"] = {
        "image_digest": "",
        "dependency_lock_ref": "",
        "mount_policy_ref": "",
        "egress_policy_ref": "",
    }
    saved = client.put(
        url + "/draft",
        json={
            "schema_version": 1,
            "edit_version": 0,
            "source_token": view["source_token"],
            "body": body,
        },
        headers={"Idempotency-Key": str(uuid4())},
    )
    assert saved.status_code == 200, saved.text
    head = client.get(url + "/workbench").json()["draft"]["body"]
    assert head["items"][0]["kind"] == "READONLY_ASSET"
    assert head["items"][0]["required"] is False
    assert head["items"][0]["config"]["read_only"] is True
    assert head["runtime_profile"]["image_digest"] == ""
    check = client.post(
        url + "/draft/preflight",
        json={"edit_version": 1, "source_token": view["source_token"]},
    ).json()
    assert check["execution"] == "NOT_TESTED"
    codes = {issue["code"] for issue in check["issues"]}
    assert "RUNTIME_LOCK_MISSING" in codes


def test_wb_09_06_overview_filters_draft_heads(client, admin_token, as_mock):
    client.headers.update(auth(admin_token))
    expert = bind(client, as_mock)
    listed = client.get(G + "/overview", params={"has_workbench_draft": True}).json()
    assert listed["items"] == []
    view = client.get(f"{E}/{expert['expert_id']}/workbench").json()
    saved = client.put(
        f"{E}/{expert['expert_id']}/draft",
        json={
            "schema_version": 1,
            "edit_version": 0,
            "source_token": view["source_token"],
            "body": view["draft"]["body"],
        },
        headers={"Idempotency-Key": str(uuid4())},
    )
    assert saved.status_code == 200, saved.text
    listed = client.get(G + "/overview", params={"has_workbench_draft": True}).json()
    ids = [row["expert"]["expert_id"] for row in listed["items"] if row.get("expert")]
    assert ids == [expert["expert_id"]]


def test_wb_11_01_sample_skill_reports_missing_package(
    client, admin_token, as_mock, tmp_path
):
    client.headers.update(auth(admin_token))
    catalog = tmp_path / "catalog.json"
    catalog.write_text(
        """[
          {"kind":"SKILL","resource_ref":"industry-profiling","name":"行业画像","source":"local-sample","version":"sample","digest":"","subjects":["user-admin"],"tools":[],"allow_full":false,"description":"样例","dependencies":[]}
        ]""",
        encoding="utf-8",
    )
    client.app.state.settings.workbench_catalog_path = catalog
    expert = bind(client, as_mock)
    url = f"{E}/{expert['expert_id']}"
    view = client.get(url + "/workbench").json()
    body = view["draft"]["body"]
    item_id = str(uuid4())
    body["items"] = [
        {
            "item_id": item_id,
            "kind": "SKILL",
            "resource_ref": "industry-profiling",
            "source": "local-sample",
            "version": "sample",
            "digest": "",
            "required": True,
            "depends_on": [],
            "config": {},
            "sort_order": 0,
        }
    ]
    saved = client.put(
        url + "/draft",
        json={
            "schema_version": 1,
            "edit_version": 0,
            "source_token": view["source_token"],
            "body": body,
        },
        headers={"Idempotency-Key": str(uuid4())},
    )
    assert saved.status_code == 200, saved.text
    check = client.post(
        url + "/draft/preflight",
        json={"edit_version": 1, "source_token": view["source_token"]},
    ).json()
    missing = [i for i in check["issues"] if i["code"] == "MISSING_PACKAGE"]
    assert missing and missing[0]["severity"] == "BLOCKER"
    assert missing[0]["item_id"] == item_id
    assert check["execution"] == "NOT_TESTED"
    assert client.app.state.resource_store.get_active_plan(expert["expert_id"]) is None


def test_wb_02_03_unauthenticated_workbench_is_401(client, admin_token, as_mock):
    client.headers.update(auth(admin_token))
    expert = bind(client, as_mock)
    client.headers.pop("Authorization")
    assert client.get(f"{E}/{expert['expert_id']}/workbench").status_code == 401
    drafts = client.app.state.db.execute(
        "SELECT count(*) AS n FROM expert_draft"
    ).fetchone()["n"]
    assert drafts == 0


def test_wb_04_02_nested_id_cannot_bind(client, admin_token, as_mock):
    client.headers.update(auth(admin_token))
    bind(client, as_mock)
    before = client.app.state.db.execute(
        "SELECT count(*) AS n FROM experts"
    ).fetchone()["n"]
    res = client.post(
        G + "/bindings", json={"agent_id": "inner", "meta": {"name": "行业分析专家"}}
    )
    assert res.status_code >= 400
    after = client.app.state.db.execute("SELECT count(*) AS n FROM experts").fetchone()[
        "n"
    ]
    assert after == before
    assert not as_mock.create_calls


def test_wb_08_06_archived_expert_rejects_draft_write(client, admin_token, as_mock):
    client.headers.update(auth(admin_token))
    expert = bind(client, as_mock)
    url = f"{E}/{expert['expert_id']}"
    view = client.get(url + "/workbench").json()
    archived = client.delete(url)
    assert archived.status_code == 200, archived.text
    saved = client.put(
        url + "/draft",
        json={
            "schema_version": 1,
            "edit_version": 0,
            "source_token": view["source_token"],
            "body": view["draft"]["body"],
        },
        headers={"Idempotency-Key": str(uuid4())},
    )
    assert saved.status_code in (404, 409)
    drafts = client.app.state.db.execute(
        "SELECT count(*) AS n FROM expert_draft"
    ).fetchone()["n"]
    assert drafts == 0
