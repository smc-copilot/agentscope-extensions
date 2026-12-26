"""Workbench runtime selection and registry snapshot validation."""

import json
from uuid import uuid4

import pytest
from tests.unit.test_workbench_gaps import auth, bind

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "case",
    ["two_runtimes", "orphan_profile", "unregistered_profile", "registered", "tamper"],
)
def test_runtime_profile_belongs_to_one_registered_environment(
    client, admin_token, as_mock, tmp_path, case
):
    client.headers.update(auth(admin_token))
    file = tmp_path / "catalog.json"
    catalog = [
        {
            "kind": "RUNTIME",
            "resource_ref": ref,
            "name": ref,
            "source": "fixture",
            "version": "1",
            "digest": "",
            "subjects": ["user-admin"],
        }
        for ref in ("env-a", "env-b")
    ]
    profile = {
        "image_digest": "sha256:" + "1" * 64,
        "dependency_lock_ref": "fixture-lock",
        "mount_policy_ref": "fixture-mount",
        "egress_policy_ref": "fixture-egress",
    }
    if case in {"registered", "tamper"}:
        catalog[0]["runtime_profile"] = profile
    file.write_text(json.dumps(catalog), encoding="utf-8")
    client.app.state.settings.workbench_catalog_path = file
    expert = bind(client, as_mock)
    url = "/api/v1/experts/" + expert["expert_id"]
    entries = client.get(url + "/workbench/catalog", params={"kind": "RUNTIME"}).json()
    assert entries["source_state"] == "OK" and len(entries["entries"]) == 2
    draft = client.get(url + "/workbench").json()["draft"]
    count = {"two_runtimes": 2, "orphan_profile": 0}.get(case, 1)
    draft["body"]["items"] = [
        {
            "item_id": str(uuid4()),
            "kind": "RUNTIME",
            "resource_ref": e["resource_ref"],
            "source": "fixture",
            "version": "1",
            "digest": "",
            "depends_on": [],
            "config": {},
            "sort_order": i,
            "required": True,
        }
        for i, e in enumerate(catalog[:count])
    ]
    draft["body"]["runtime_profile"] = {
        "image_digest": "",
        "dependency_lock_ref": "",
        "mount_policy_ref": "",
        "egress_policy_ref": "",
    }
    if case != "two_runtimes":
        draft["body"]["runtime_profile"] = dict(profile)
    if case == "tamper":
        draft["body"]["runtime_profile"]["mount_policy_ref"] = "unregistered"
    res = client.put(
        url + "/draft", json=draft, headers={"Idempotency-Key": str(uuid4())}
    )
    head = client.get(url + "/workbench").json()["draft"]
    if case != "registered":
        assert res.status_code in (409, 422) and head["edit_version"] == 0
        return
    assert res.status_code == 200
    assert head["body"]["runtime_profile"] == profile
    assert entries["entries"][0]["runtime_profile"] == profile
    # Changing only the profile must not bypass an unchanged item check.
    head["body"]["runtime_profile"]["egress_policy_ref"] = "different"
    update = client.put(
        url + "/draft", json=head, headers={"Idempotency-Key": str(uuid4())}
    )
    assert update.status_code == 422
    assert client.get(url + "/workbench").json()["draft"]["edit_version"] == 1
    catalog[0]["runtime_profile"]["egress_policy_ref"] = "new-policy"
    file.write_text(json.dumps(catalog), encoding="utf-8")
    preflight = client.post(
        url + "/draft/preflight",
        json={"edit_version": 1, "source_token": head["source_token"]},
    ).json()
    assert "RUNTIME_PROFILE_MISMATCH" in {
        issue["code"] for issue in preflight["issues"]
    }


def test_existing_invalid_draft_can_be_inspected_and_repaired(
    client, admin_token, as_mock, monkeypatch
):
    from agentscope_extensions.api import workbench_drafts

    client.headers.update(auth(admin_token))
    expert = bind(client, as_mock)
    url = "/api/v1/experts/" + expert["expert_id"]
    draft = client.get(url + "/workbench").json()["draft"]
    draft["body"]["runtime_profile"] = {
        "image_digest": "",
        "dependency_lock_ref": "",
        "mount_policy_ref": "",
        "egress_policy_ref": "",
    }
    # Reproduce a draft saved by the older writer. All subsequent requests
    # use the real validation path.
    with monkeypatch.context() as ctx:
        ctx.setattr(workbench_drafts, "validate_selection", lambda *_: None)
        seeded = client.put(
            url + "/draft", json=draft, headers={"Idempotency-Key": str(uuid4())}
        )
        assert seeded.status_code == 200
    head = client.get(url + "/workbench").json()["draft"]
    check = client.post(
        url + "/draft/preflight",
        json={"edit_version": 1, "source_token": head["source_token"]},
    )
    assert check.status_code == 200
    assert any(
        i["code"] == "RUNTIME_PROFILE_MISMATCH" and i["severity"] == "BLOCKER"
        for i in check.json()["issues"]
    )
    assert client.get(url + "/workbench").json()["draft"] == head
    head["body"]["runtime_profile"] = None
    repaired = client.put(
        url + "/draft", json=head, headers={"Idempotency-Key": str(uuid4())}
    )
    assert repaired.status_code == 200
    assert client.get(url + "/workbench").json()["draft"]["edit_version"] == 2
