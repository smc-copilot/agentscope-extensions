"""Governance accounts are separate from runtime employee invocation."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from agentscope_extensions.adapters.agentscope.client import (
    AgentScopeClient,
    NativeListResult,
)
from agentscope_extensions.api.app import create_app
from agentscope_extensions.auth.principal import ActorContext, Role
from agentscope_extensions.auth.verifiers import MockJwtVerifier
from agentscope_extensions.config import Settings

pytestmark = pytest.mark.unit

INITIAL = "initial-secret-1"
CHANGED = "changed-secret-2"
EXPERT_PASSWORD = "expert-secret-1"


def _app(tmp_path, settings_extra: dict | None = None) -> TestClient:
    values = {
        "auth_mode": "mock",
        "native_identity_mode": "identity_dev_only",
        "mock_jwt_secret": "phase1-test-secret-32bytes-minimum!!",
        "identity_forward_secret": "forward-secret-for-tests",
        "sqlite_path": tmp_path / "members.db",
        "member_gate": "on",
        "bootstrap_admin_subject": "m.admin",
        "bootstrap_admin_password": INITIAL,
        "chat_model_config": (
            '{"type":"openai","credential_id":"cred_test_fake",'
            '"model":"gpt-test","parameters":{}}'
        ),
    }
    values.update(settings_extra or {})
    settings = Settings(**values)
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


def _login(client: TestClient, username: str, password: str) -> dict:
    response = client.post(
        "/api/v1/auth/governance/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _change(client: TestClient, current: str, new: str) -> dict:
    response = client.post(
        "/api/v1/auth/governance/change-password",
        json={
            "current_password": current,
            "new_password": new,
            "new_password_confirm": new,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def _activate_admin(client: TestClient) -> dict:
    first = _login(client, "m.admin", INITIAL)
    assert first["status"] == "pending_password"
    blocked = client.get("/api/v1/governance-accounts")
    assert blocked.status_code == 403
    assert blocked.json()["detail"]["error_code"] == "PASSWORD_CHANGE_REQUIRED"
    changed = _change(client, INITIAL, CHANGED)
    assert changed["status"] == "active"
    assert INITIAL not in str(changed)
    return changed


def _token(
    client: TestClient, subject: str, roles: list[Role], context: ActorContext
) -> str:
    verifier: MockJwtVerifier = client.app.state.jwt_verifier
    return verifier.issue(
        subject=subject, roles=roles, name=subject, actor_context=context
    )


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _stub_agents(
    client: TestClient, native_user: str, agents: list[tuple[str, str]]
) -> None:
    def listed(*_args, **_kwargs):
        return NativeListResult(
            state="ok",
            complete=True,
            agents=[
                {
                    "id": agent_id,
                    "name": name,
                    "user_id": native_user,
                    "editable": True,
                }
                for name, agent_id in agents
            ],
            visible_count=len(agents),
        )

    client.app.state.agentscope_client.list_agents_result = listed


def test_open_account_without_directory_and_rejects_conflicts(tmp_path) -> None:
    client = _app(tmp_path)
    _activate_admin(client)
    mismatch = client.post(
        "/api/v1/governance-accounts",
        json={
            "username": "d.expert",
            "display_name": "Dev D",
            "password": EXPERT_PASSWORD,
            "password_confirm": "other-secret",
            "roles": ["expert_developer"],
            "reason": "open",
        },
    )
    assert mismatch.status_code == 422
    assert mismatch.json()["detail"]["error_code"] == "PASSWORD_MISMATCH"
    assert client.get("/api/v1/governance-accounts").json()["total"] == 1

    created = client.post(
        "/api/v1/governance-accounts",
        json={
            "username": "d.expert",
            "display_name": "Dev D",
            "password": EXPERT_PASSWORD,
            "password_confirm": EXPERT_PASSWORD,
            "roles": ["expert_developer"],
            "reason": "open",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["username"] == "d.expert"
    assert body["status"] == "pending_password"
    assert body["password_configured"] is True
    assert body["member_id"] == body["native_user_id"]
    assert body["mapping_status"] == "mapped"
    assert EXPERT_PASSWORD not in created.text
    assert "password_hash" not in body

    conflict = client.post(
        "/api/v1/governance-accounts",
        json={
            "username": "d.expert",
            "display_name": "Other",
            "password": EXPERT_PASSWORD,
            "password_confirm": EXPERT_PASSWORD,
            "roles": ["platform_admin"],
            "reason": "again",
        },
    )
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["error_code"] == "USERNAME_CONFLICT"
    listed = client.get("/api/v1/governance-accounts").json()["items"]
    kept = next(item for item in listed if item["username"] == "d.expert")
    assert kept["platform_roles"] == ["expert_developer"]
    assert kept["member_id"] == body["member_id"]

    retired = client.post(
        "/api/v1/platform-members",
        json={
            "external_subject": "d.expert",
            "roles": ["expert_developer"],
            "reason": "old",
        },
    )
    assert retired.status_code == 410
    assert retired.json()["detail"]["error_code"] == "DIRECTORY_PROVISIONING_RETIRED"

    audit = client.get(f"/api/v1/platform-members/{body['member_id']}/audit")
    assert audit.status_code == 200
    assert EXPERT_PASSWORD not in audit.text


def test_developer_cannot_open_or_reset_and_last_admin_is_kept(tmp_path) -> None:
    admin = _app(tmp_path)
    _activate_admin(admin)
    created = admin.post(
        "/api/v1/governance-accounts",
        json={
            "username": "d.expert",
            "display_name": "Dev D",
            "password": EXPERT_PASSWORD,
            "password_confirm": EXPERT_PASSWORD,
            "roles": ["expert_developer"],
            "reason": "d",
        },
    )
    assert created.status_code == 201, created.text
    dev = TestClient(admin.app)
    _login(dev, "d.expert", EXPERT_PASSWORD)
    _change(dev, EXPERT_PASSWORD, CHANGED)
    denied = dev.post(
        "/api/v1/governance-accounts",
        json={
            "username": "other",
            "display_name": "Other",
            "password": EXPERT_PASSWORD,
            "password_confirm": EXPERT_PASSWORD,
            "roles": ["expert_developer"],
            "reason": "no",
        },
    )
    assert denied.status_code == 403
    reset = dev.post(
        f"/api/v1/governance-accounts/{created.json()['member_id']}/reset-password",
        json={
            "password": "reset-secret-1",
            "password_confirm": "reset-secret-1",
            "reason": "no",
        },
    )
    assert reset.status_code == 403

    me = admin.get("/api/v1/auth/me")
    assert me.json()["auth_source"] == "governance"
    assert me.json()["member_status"] == "active"
    assert "platform_admin" in me.json()["platform_roles"]
    assert me.json()["role_source"] == "governance_account"
    admin_row = next(
        item
        for item in admin.get("/api/v1/governance-accounts").json()["items"]
        if item["username"] == "m.admin"
    )
    blocked = admin.patch(
        f"/api/v1/platform-members/{admin_row['member_id']}",
        json={
            "expected_version": admin_row["version"],
            "status": "suspended",
            "reason": "no",
        },
    )
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["error_code"] == "LAST_ADMIN"

    second = admin.post(
        "/api/v1/governance-accounts",
        json={
            "username": "m.two",
            "display_name": "Second",
            "password": EXPERT_PASSWORD,
            "password_confirm": EXPERT_PASSWORD,
            "roles": ["platform_admin"],
            "reason": "backup",
        },
    )
    assert second.status_code == 201, second.text
    backup = TestClient(admin.app)
    _login(backup, "m.two", EXPERT_PASSWORD)
    activated = _change(backup, EXPERT_PASSWORD, CHANGED)
    suspended = admin.patch(
        f"/api/v1/platform-members/{admin_row['member_id']}",
        json={
            "expected_version": admin_row["version"],
            "status": "suspended",
            "reason": "leave",
        },
    )
    assert suspended.status_code == 200, suspended.text
    demote = backup.patch(
        f"/api/v1/platform-members/{activated['member_id']}",
        json={
            "expected_version": activated["version"],
            "roles": ["expert_developer"],
            "reason": "demote",
        },
    )
    assert demote.status_code == 409
    assert demote.json()["detail"]["error_code"] == "LAST_ADMIN"


def test_reset_invalidates_the_previous_session(tmp_path) -> None:
    admin = _app(tmp_path)
    _activate_admin(admin)
    created = admin.post(
        "/api/v1/governance-accounts",
        json={
            "username": "d.expert",
            "display_name": "Dev D",
            "password": EXPERT_PASSWORD,
            "password_confirm": EXPERT_PASSWORD,
            "roles": ["expert_developer"],
            "reason": "d",
        },
    )
    assert created.status_code == 201, created.text
    dev = TestClient(admin.app)
    _login(dev, "d.expert", EXPERT_PASSWORD)
    assert dev.get("/api/v1/auth/me").status_code == 200
    reset = admin.post(
        f"/api/v1/governance-accounts/{created.json()['member_id']}/reset-password",
        json={
            "password": "reset-secret-9",
            "password_confirm": "reset-secret-9",
            "reason": "reset",
        },
    )
    assert reset.status_code == 200, reset.text
    assert reset.json()["sessions_revoked"] is True
    assert reset.json()["status"] == "pending_password"
    assert "reset-secret-9" not in reset.text
    expired = dev.get("/api/v1/auth/me")
    assert expired.status_code == 401
    assert expired.json()["detail"]["error_code"] == "SESSION_EXPIRED"


def test_patch_keeps_delegations_until_they_are_changed(tmp_path) -> None:
    client = _app(tmp_path)
    admin = _activate_admin(client)
    _stub_agents(
        client,
        admin["native_user_id"],
        (("E1", "agent-1"), ("E2", "agent-2")),
    )
    ids = []
    for name, agent_id in (("E1", "agent-1"), ("E2", "agent-2")):
        created_expert = client.post(
            "/api/v1/experts",
            json={"name": name, "mode": "bind_existing", "agent_id": agent_id},
        )
        assert created_expert.status_code in (200, 201), created_expert.text
        ids.append(created_expert.json()["expert_id"])
    created = client.post(
        "/api/v1/governance-accounts",
        json={
            "username": "d.expert",
            "display_name": "Dev D",
            "password": EXPERT_PASSWORD,
            "password_confirm": EXPERT_PASSWORD,
            "roles": ["expert_developer"],
            "expert_ids": [ids[0], "exp_missing"],
            "reason": "two",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["expert_ids"] == [ids[0]]
    assert created.json()["delegation_errors"][0]["expert_id"] == "exp_missing"
    member_id = created.json()["member_id"]
    kept = client.patch(
        f"/api/v1/platform-members/{member_id}",
        json={
            "expected_version": created.json()["version"],
            "roles": ["expert_developer"],
            "reason": "role only",
        },
    )
    assert kept.status_code == 200, kept.text
    assert kept.json()["expert_ids"] == [ids[0]]
    both = client.patch(
        f"/api/v1/platform-members/{member_id}",
        json={
            "expected_version": kept.json()["version"],
            "expert_ids": ids,
            "reason": "add the other",
        },
    )
    assert both.status_code == 200, both.text
    assert set(both.json()["expert_ids"]) == set(ids)


def test_same_name_runtime_user_keeps_invoke_when_account_is_suspended(
    tmp_path,
) -> None:
    client = _app(tmp_path)
    admin = _activate_admin(client)
    _stub_agents(client, admin["native_user_id"], (("Industry", "agent-real"),))
    client.app.state.agentscope_client.agent_visible = lambda *_a, **_k: True
    expert = client.post(
        "/api/v1/experts",
        json={"name": "Industry", "mode": "bind_existing", "agent_id": "agent-real"},
    )
    assert expert.status_code in (200, 201), expert.text
    expert_id = expert.json()["expert_id"]
    activated = client.patch(
        f"/api/v1/experts/{expert_id}",
        json={"status": "active"},
    )
    assert activated.status_code == 200, activated.text
    client.app.state.authz_store.upsert_employee("dana", display_name="Dana")
    opened = client.post(
        "/api/v1/governance-accounts",
        json={
            "username": "dana",
            "display_name": "Dana Admin",
            "password": EXPERT_PASSWORD,
            "password_confirm": EXPERT_PASSWORD,
            "roles": ["expert_developer"],
            "reason": "namesake",
        },
    )
    assert opened.status_code == 201, opened.text
    grant = client.post(
        f"/api/v1/experts/{expert_id}/grants",
        json={
            "subject_type": "employee",
            "subject_id": "dana",
            "permission": "expert:invoke",
        },
    )
    assert grant.status_code in (200, 201), grant.text
    suspended = client.patch(
        f"/api/v1/platform-members/{opened.json()['member_id']}",
        json={
            "expected_version": opened.json()["version"],
            "status": "suspended",
            "reason": "stop",
        },
    )
    assert suspended.status_code == 200, suspended.text

    client.cookies.clear()
    employee = _token(client, "dana", [Role.EMPLOYEE], ActorContext.RUNTIME)
    me = client.get("/api/v1/auth/me", headers=_auth(employee))
    assert me.status_code == 200, me.text
    assert me.json()["auth_source"] != "governance"
    assert "expert_developer" not in me.json()["roles"]
    assert "platform_admin" not in me.json()["roles"]
    client.app.state.agentscope_client.create_session = lambda *_a, **_k: "native-1"
    client.app.state.agentscope_client.send_chat = lambda *args, **kwargs: {
        "queue_item_id": "q"
    }
    allowed = client.post(
        "/api/v1/invocations",
        headers=_auth(employee),
        json={"expert_id": expert_id, "input": "hello", "wait_for_result": False},
    )
    assert allowed.status_code == 201, allowed.text


def test_forwarded_subject_is_not_the_governance_account(tmp_path) -> None:
    client = _app(tmp_path, {"auth_mode": "forwarded"})
    _activate_admin(client)
    created = client.post(
        "/api/v1/governance-accounts",
        json={
            "username": "dana",
            "display_name": "Dana",
            "password": EXPERT_PASSWORD,
            "password_confirm": EXPERT_PASSWORD,
            "roles": ["platform_admin"],
            "reason": "same name",
        },
    )
    assert created.status_code == 201, created.text
    client.cookies.clear()
    me = client.get(
        "/api/v1/auth/me",
        headers={
            "X-AS-Identity-Proof": "forward-secret-for-tests",
            "X-AS-User-Subject": created.json()["member_id"],
            "X-AS-User-Roles": "employee",
            "X-AS-Actor-Context": "runtime",
            "X-User-ID": "browser-picked",
        },
    )
    assert me.status_code == 400
    me = client.get(
        "/api/v1/auth/me",
        headers={
            "X-AS-Identity-Proof": "forward-secret-for-tests",
            "X-AS-User-Subject": "dana",
            "X-AS-User-Roles": "employee",
            "X-AS-Actor-Context": "runtime",
        },
    )
    assert me.status_code == 200, me.text
    assert me.json()["auth_source"] == "agentscope_forwarded"
    assert me.json()["can_manage_experts"] is False
    assert "platform_admin" not in me.json()["roles"]


def test_gateway_mode_marks_native_mapping_unverifiable(tmp_path) -> None:
    client = _app(
        tmp_path,
        {"agentscope_identity_mode": "gateway_service_account"},
    )
    admin = _activate_admin(client)
    assert admin["mapping_status"] == "unverifiable"
    spoiled = client.get(
        "/api/v1/auth/me",
        headers={"X-User-ID": "browser-picked"},
    )
    assert spoiled.status_code == 400
