"""Platform member gate (PRD-02A)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from agentscope_extensions.adapters.agentscope.client import AgentScopeClient
from agentscope_extensions.api.app import create_app
from agentscope_extensions.auth.principal import ActorContext, Role
from agentscope_extensions.auth.verifiers import MockJwtVerifier
from agentscope_extensions.config import Settings

pytestmark = pytest.mark.unit


def _app(tmp_path, settings_extra: dict | None = None) -> TestClient:
    settings = Settings(
        auth_mode="mock",
        native_identity_mode="identity_dev_only",
        mock_jwt_secret="phase1-test-secret-32bytes-minimum!!",
        sqlite_path=tmp_path / "members.db",
        member_gate="on",
        bootstrap_admin_subject="user-admin",
        chat_model_config=(
            '{"type":"openai","credential_id":"cred_test_fake",'
            '"model":"gpt-test","parameters":{}}'
        ),
        **(settings_extra or {}),
    )
    verifier = MockJwtVerifier(
        secret=settings.mock_jwt_secret,
        issuer=settings.mock_token_issuer,
        audience=settings.mock_token_audience,
    )
    app = create_app(
        settings,
        jwt_verifier=verifier,
        agentscope_client=AgentScopeClient("http://agentscope.test"),
        sqlite_path=settings.sqlite_path,
    )
    return TestClient(app)


def _token(
    client: TestClient, subject: str, roles: list[Role], context: ActorContext
) -> str:
    verifier: MockJwtVerifier = client.app.state.jwt_verifier
    return verifier.issue(
        subject=subject, roles=roles, name=subject, actor_context=context
    )


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_open_member_is_idempotent_and_conflict(tmp_path) -> None:
    client = _app(tmp_path)
    admin = _token(client, "user-admin", [Role.PLATFORM_ADMIN], ActorContext.ADMIN)
    client.app.state.authz_store.upsert_employee("user-dev", display_name="Dev D")
    created = client.post(
        "/api/v1/platform-members",
        headers=_auth(admin),
        json={
            "external_subject": "user-dev",
            "roles": ["expert_developer"],
            "reason": "open",
        },
    )
    assert created.status_code == 201, created.text
    again = client.post(
        "/api/v1/platform-members",
        headers=_auth(admin),
        json={
            "external_subject": "user-dev",
            "roles": ["expert_developer"],
            "reason": "open",
        },
    )
    assert again.status_code == 200
    assert again.json()["member_id"] == created.json()["member_id"]
    conflict = client.post(
        "/api/v1/platform-members",
        headers=_auth(admin),
        json={
            "external_subject": "user-dev",
            "roles": ["employee"],
            "reason": "change",
        },
    )
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["error_code"] == "MEMBER_CONFLICT"


def test_developer_cannot_open_members_and_last_admin_is_kept(tmp_path) -> None:
    client = _app(tmp_path)
    admin = _token(client, "user-admin", [Role.PLATFORM_ADMIN], ActorContext.ADMIN)
    client.app.state.authz_store.upsert_employee("user-dev", display_name="Dev")
    opened = client.post(
        "/api/v1/platform-members",
        headers=_auth(admin),
        json={
            "external_subject": "user-dev",
            "roles": ["expert_developer"],
            "reason": "d",
        },
    )
    assert opened.status_code == 201
    dev = _token(client, "user-dev", [Role.EXPERT_DEVELOPER], ActorContext.ADMIN)
    denied = client.post(
        "/api/v1/platform-members",
        headers=_auth(dev),
        json={"external_subject": "user-dev", "roles": ["employee"], "reason": "no"},
    )
    assert denied.status_code == 403
    me = client.get("/api/v1/auth/me", headers=_auth(admin))
    assert me.json()["member_status"] == "active"
    assert "platform_admin" in me.json()["platform_roles"]
    listed = client.get("/api/v1/platform-members", headers=_auth(admin))
    admin_row = next(
        item
        for item in listed.json()["items"]
        if item["external_subject"] == "user-admin"
    )
    blocked = client.patch(
        f"/api/v1/platform-members/{admin_row['member_id']}",
        headers=_auth(admin),
        json={
            "expected_version": admin_row["version"],
            "status": "suspended",
            "reason": "no",
        },
    )
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["error_code"] == "LAST_ADMIN"


def test_patch_keeps_delegations_until_they_are_changed(tmp_path) -> None:
    from agentscope_extensions.adapters.agentscope.client import NativeListResult

    client = _app(tmp_path)
    admin = _token(client, "user-admin", [Role.PLATFORM_ADMIN], ActorContext.ADMIN)

    def listed(*_a, **_k):
        return NativeListResult(
            state="ok",
            complete=True,
            agents=[
                {
                    "id": "agent-1",
                    "name": "E1",
                    "user_id": "user-admin",
                    "editable": True,
                },
                {
                    "id": "agent-2",
                    "name": "E2",
                    "user_id": "user-admin",
                    "editable": True,
                },
            ],
            visible_count=2,
        )

    client.app.state.agentscope_client.list_agents_result = listed
    ids = []
    for name, agent_id in (("E1", "agent-1"), ("E2", "agent-2")):
        created_expert = client.post(
            "/api/v1/experts",
            headers=_auth(admin),
            json={"name": name, "mode": "bind_existing", "agent_id": agent_id},
        )
        assert created_expert.status_code in (200, 201), created_expert.text
        ids.append(created_expert.json()["expert_id"])
    client.app.state.authz_store.upsert_employee("user-dev", display_name="Dev")
    created = client.post(
        "/api/v1/platform-members",
        headers=_auth(admin),
        json={
            "external_subject": "user-dev",
            "roles": ["expert_developer"],
            "expert_ids": ids,
            "reason": "two",
        },
    )
    assert created.status_code == 201, created.text
    member_id = created.json()["member_id"]
    kept = client.patch(
        f"/api/v1/platform-members/{member_id}",
        headers=_auth(admin),
        json={
            "expected_version": created.json()["version"],
            "roles": ["expert_developer"],
            "reason": "role only",
        },
    )
    assert kept.status_code == 200, kept.text
    assert set(kept.json()["expert_ids"]) == set(ids)
    one = client.patch(
        f"/api/v1/platform-members/{member_id}",
        headers=_auth(admin),
        json={
            "expected_version": kept.json()["version"],
            "expert_ids": [ids[1]],
            "reason": "drop one",
        },
    )
    assert one.status_code == 200, one.text
    assert one.json()["expert_ids"] == [ids[1]]


def test_suspended_member_cannot_invoke(tmp_path) -> None:
    client = _app(tmp_path)
    admin = _token(client, "user-admin", [Role.PLATFORM_ADMIN], ActorContext.ADMIN)
    store = client.app.state.authz_store
    store.upsert_employee("user-a", display_name="A")
    store.upsert_employee("user-b", display_name="B")
    from agentscope_extensions.adapters.agentscope.client import NativeListResult

    def _listed(*_a, **_k):
        return NativeListResult(
            state="ok",
            complete=True,
            agents=[
                {
                    "id": "agent-real",
                    "name": "Industry",
                    "user_id": "user-admin",
                    "editable": True,
                }
            ],
            visible_count=1,
        )

    client.app.state.agentscope_client.list_agents_result = _listed
    client.app.state.agentscope_client.agent_visible = lambda *_a, **_k: True
    expert = client.post(
        "/api/v1/experts",
        headers=_auth(admin),
        json={"name": "Industry", "mode": "bind_existing", "agent_id": "agent-real"},
    )
    assert expert.status_code in (200, 201), expert.text
    expert_id = expert.json()["expert_id"]
    activated = client.patch(
        f"/api/v1/experts/{expert_id}",
        headers=_auth(admin),
        json={"status": "active"},
    )
    assert activated.status_code == 200, activated.text
    for subject in ("user-a", "user-b"):
        opened = client.post(
            "/api/v1/platform-members",
            headers=_auth(admin),
            json={"external_subject": subject, "roles": ["employee"], "reason": "use"},
        )
        assert opened.status_code == 201, opened.text
        grant = client.post(
            f"/api/v1/experts/{expert_id}/grants",
            headers=_auth(admin),
            json={
                "subject_type": "employee",
                "subject_id": subject,
                "permission": "expert:invoke",
            },
        )
        assert grant.status_code in (200, 201), grant.text
    employee_a = _token(client, "user-a", [Role.EMPLOYEE], ActorContext.RUNTIME)
    listed = client.get("/api/v1/platform-members", headers=_auth(admin)).json()[
        "items"
    ]
    row_a = next(item for item in listed if item["external_subject"] == "user-a")
    suspended = client.patch(
        f"/api/v1/platform-members/{row_a['member_id']}",
        headers=_auth(admin),
        json={
            "expected_version": row_a["version"],
            "status": "suspended",
            "reason": "stop",
        },
    )
    assert suspended.status_code == 200
    blocked = client.post(
        "/api/v1/invocations",
        headers=_auth(employee_a),
        json={"expert_id": expert_id, "input": "hello", "wait_for_result": False},
    )
    assert blocked.status_code == 403
    assert blocked.json()["detail"]["error_code"] == "MEMBER_SUSPENDED"
    employee_b = _token(client, "user-b", [Role.EMPLOYEE], ActorContext.RUNTIME)
    client.app.state.agentscope_client.create_session = lambda *args, **kwargs: (
        "native-1"
    )  # type: ignore[method-assign]
    client.app.state.agentscope_client.send_chat = lambda *args, **kwargs: {
        "queue_item_id": "q"
    }  # type: ignore[method-assign]
    allowed = client.post(
        "/api/v1/invocations",
        headers=_auth(employee_b),
        json={"expert_id": expert_id, "input": "hello", "wait_for_result": False},
    )
    assert allowed.status_code == 201, allowed.text
