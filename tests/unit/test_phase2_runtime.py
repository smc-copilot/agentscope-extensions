"""PRD-02 V1.2 runtime: mapping, session owner, idempotency, hindsight."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from agentscope_extensions.auth.native_user_map import (
    EmployeeNativeMappingMissing,
    resolve_native_user_id,
)
from agentscope_extensions.authz.epoch import AuthEpochService
from agentscope_extensions.authz.models import (
    SessionBinding,
    SessionBindingStatus,
    WorkspaceBinding,
)
from agentscope_extensions.authz.service import AuthzService
from agentscope_extensions.authz.store import AuthzStore
from agentscope_extensions.config import Settings
from agentscope_extensions.experts.db import ConnectionGuard, connect, migrate
from agentscope_extensions.experts.models import utc_now
from agentscope_extensions.runtime.memory import HindsightClient, HindsightUnavailable
from agentscope_extensions.sessions.binding import (
    SessionBindingError,
    SessionBindingService,
)
from agentscope_extensions.storage.preflight import preflight
from agentscope_extensions.storage.sql import adapt_placeholders

pytestmark = pytest.mark.unit

_MODEL = json.dumps(
    {
        "type": "openai",
        "credential_id": "cred_test_fake",
        "model": "gpt-test",
        "parameters": {"temperature": 0},
    }
)


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


class _FakeRedis:
    def __init__(self) -> None:
        self.data: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        return self.data.get(key)

    def set(self, key: str, value: object) -> None:
        self.data[key] = str(value)


class _SessionClient:
    def __init__(self, rows: list[dict[str, str]]) -> None:
        self.rows = rows
        self.created: list[str] = []

    def create_session(self, user_id: str, agent_id: str, **kwargs: object) -> str:
        del user_id, agent_id, kwargs
        self.created.append("native-1")
        return "native-1"

    def list_sessions(self, user_id: str, agent_id: str) -> list[dict[str, str]]:
        del user_id, agent_id
        return self.rows


def test_mapping_missing_and_dev_fallback(tmp_path: Path) -> None:
    conn = connect(tmp_path / "map.db")
    migrate(conn)
    store = AuthzStore(ConnectionGuard(conn))
    forwarded = Settings(
        auth_mode="forwarded",
        native_identity_mode="forwarded_header",
        env="development",
        identity_forward_secret="not-the-placeholder-secret-value",
    )
    with pytest.raises(EmployeeNativeMappingMissing) as exc:
        resolve_native_user_id("emp-1", store, settings=forwarded)
    assert exc.value.error_code == "EMPLOYEE_NATIVE_MAPPING_MISSING"
    assert (
        resolve_native_user_id(
            "emp-1",
            store,
            settings=forwarded,
            forwarded_native_user_id="native-from-header",
        )
        == "native-from-header"
    )
    store.upsert_employee_native_mapping("emp-1", "native-row", source="directory")
    assert resolve_native_user_id("emp-1", store, settings=forwarded) == "native-row"
    dev = Settings(auth_mode="mock", native_identity_mode="identity_dev_only")
    assert resolve_native_user_id("emp-2", store, settings=dev) == "emp-2"


def test_session_owner_mismatch_when_flag_on(tmp_path: Path) -> None:
    conn = connect(tmp_path / "sess.db")
    migrate(conn)
    guard = ConnectionGuard(conn)
    store = AuthzStore(guard)
    now = utc_now()
    binding = SessionBinding(
        session_id="sess_1",
        employee_id="emp-1",
        expert_id="exp_1",
        agent_id="agent_1",
        workspace_id="ws_1",
        status=SessionBindingStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    store.create_session_binding(binding)
    store.create_workspace_binding(
        WorkspaceBinding(
            workspace_id="ws_1",
            session_id="sess_1",
            employee_id="emp-1",
            expert_id="exp_1",
            runtime_ref=None,
            status="active",
            created_at=now,
            updated_at=now,
        )
    )
    settings = Settings(
        auth_mode="mock",
        native_identity_mode="identity_dev_only",
        verify_native_session_owner=True,
        chat_model_config=_MODEL,
    )
    service = SessionBindingService(store, AuthzService(store), settings=settings)
    mismatch = _SessionClient(
        [
            {
                "id": "native-1",
                "session_id": "native-1",
                "user_id": "someone-else",
                "agent_id": "agent_1",
                "workspace_id": "ws_1",
            }
        ]
    )
    with pytest.raises(SessionBindingError) as exc:
        service.ensure_native_session(binding, "native-user", mismatch)  # type: ignore[arg-type]
    assert exc.value.error_code == "NATIVE_SESSION_OWNERSHIP_MISMATCH"
    ws = store.get_workspace_binding("ws_1")
    assert ws is not None
    assert ws.runtime_ref is None

    conn.execute(
        "UPDATE workspace_binding SET status = 'active', runtime_ref = NULL "
        "WHERE workspace_id = ?",
        ("ws_1",),
    )
    conn.commit()
    match = _SessionClient(
        [
            {
                "id": "native-1",
                "session_id": "native-1",
                "user_id": "native-user",
                "agent_id": "agent_1",
                "workspace_id": "ws_1",
            }
        ]
    )
    assert service.ensure_native_session(binding, "native-user", match) == "native-1"  # type: ignore[arg-type]


def test_idempotency_conflict_on_different_digest(
    client: TestClient,
    admin_token: str,
    employee_token: str,
    approver_token: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created = client.post(
        "/api/v1/experts",
        headers=_auth(admin_token),
        json={"name": "Idem", "description": "", "status": "active"},
    )
    expert_id = created.json()["expert_id"]
    sub = client.post(
        "/api/v1/subscription-requests",
        headers=_auth(employee_token),
        json={"expert_id": expert_id},
    )
    request_id = sub.json()["request_id"]
    approved = client.post(
        f"/api/v1/subscription-requests/{request_id}/approve",
        headers=_auth(approver_token),
        json={},
    )
    assert approved.status_code == 200, approved.text
    as_client = client.app.state.agentscope_client

    def fake_create_session(*_args: object, **_kwargs: object) -> str:
        return "native_sess_1"

    def fake_send_chat(*_args: object, **_kwargs: object) -> dict[str, str]:
        return {"status": "queued"}

    def fake_wait(*_args: object, **_kwargs: object) -> dict[str, str]:
        return {"state": "finished", "reply_id": "r1"}

    def fake_get_message(*_args: object, **_kwargs: object) -> dict[str, object]:
        return {
            "id": "r1",
            "role": "assistant",
            "finished_reason": "completed",
            "content": [{"type": "text", "text": "ok"}],
        }

    monkeypatch.setattr(as_client, "create_session", fake_create_session)
    monkeypatch.setattr(as_client, "send_chat", fake_send_chat)
    monkeypatch.setattr(as_client, "wait_input_result", fake_wait)
    monkeypatch.setattr(as_client, "get_session_message", fake_get_message)
    first = client.post(
        "/api/v1/invocations",
        headers=_auth(employee_token),
        json={"expert_id": expert_id, "input": "alpha", "request_id": "req-digest"},
    )
    assert first.status_code == 201, first.text
    conflict = client.post(
        "/api/v1/invocations",
        headers=_auth(employee_token),
        json={"expert_id": expert_id, "input": "beta", "request_id": "req-digest"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["error_code"] == "IDEMPOTENCY_CONFLICT"


def test_hindsight_unavailable_without_url() -> None:
    client = HindsightClient(None)
    with pytest.raises(HindsightUnavailable):
        client.search("emp", "exp", "hello")
    with pytest.raises(HindsightUnavailable):
        client.write("emp", "exp", "note")


def test_hindsight_search_keeps_only_namespace() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["namespace"] == "emp:exp"
        return httpx.Response(
            200,
            json={
                "items": [
                    {"namespace": "emp:exp", "text": "keep"},
                    {"namespace": "other:exp", "text": "drop"},
                ]
            },
        )

    http = httpx.Client(transport=httpx.MockTransport(handler))
    client = HindsightClient("http://hindsight.test", http=http)
    rows = client.search("emp", "exp", "hello")
    assert rows == [{"namespace": "emp:exp", "text": "keep"}]


def test_postgresql_without_url_raises() -> None:
    with pytest.raises(ValidationError, match="database_url"):
        Settings(storage_backend="postgresql", database_url=None)


def test_placeholder_adaptation() -> None:
    sql = "SELECT * FROM expert_grant WHERE expert_id = ? AND status = ?"
    assert (
        adapt_placeholders(sql, "postgresql")
        == "SELECT * FROM expert_grant WHERE expert_id = %s AND status = %s"
    )
    assert adapt_placeholders(sql, "sqlite") == sql


def test_preflight_is_read_only(tmp_path: Path) -> None:
    conn = connect(tmp_path / "preflight.db")
    migrate(conn)
    report = preflight(conn)
    assert report.expert_count == 0
    assert report.grant_count == 0
    assert report.conflicts == []
    assert report.ok is True


def test_republish_outbox_is_monotonic(tmp_path: Path) -> None:
    conn = connect(tmp_path / "redis.db")
    migrate(conn)
    store = AuthzStore(ConnectionGuard(conn))
    store.bump_subject_version("emp-1")
    store.bump_subject_version("emp-1")
    store.bump_expert_version("exp-1")
    sub_v, exp_v = store.get_versions("emp-1", "exp-1")
    store.enqueue_outbox(
        "exp-1",
        "grant.created",
        {
            "subject_id": "emp-1",
            "expert_id": "exp-1",
            "subject_version": sub_v,
            "expert_version": exp_v,
        },
    )
    redis = _FakeRedis()
    epoch = AuthEpochService(store, redis)
    assert epoch.republish_unpublished() == 1
    subject_key = "authz:subject:emp-1:version"
    assert int(redis.data[subject_key]) == sub_v
    redis.data[subject_key] = "99"
    assert epoch.republish_unpublished() == 0
    assert redis.data[subject_key] == "99"
    epoch.publish_current("emp-1", "exp-1")
    assert redis.data[subject_key] == "99"
