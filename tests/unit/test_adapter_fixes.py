"""Adapter Fixes PRD cases 01–07 (mock HTTP only)."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import httpx
import pytest
from fastapi.testclient import TestClient

from agentscope_extensions.adapters.agentscope.client import (
    AgentScopeClient,
    AgentScopeError,
)
from agentscope_extensions.api.app import create_app
from agentscope_extensions.auth.principal import ActorContext, Principal, Role
from agentscope_extensions.auth.verifiers import MockJwtVerifier
from agentscope_extensions.authz.models import SessionBinding, SessionBindingStatus
from agentscope_extensions.config import ModelConfigMissingError, Settings
from agentscope_extensions.experts.db import ConnectionGuard, connect, migrate
from agentscope_extensions.experts.models import Expert, ExpertStatus, new_id, utc_now
from agentscope_extensions.experts.store import ExpertStore
from agentscope_extensions.resources.assembly_service import AssemblyService
from agentscope_extensions.resources.hooks import make_assembly_hook
from agentscope_extensions.resources.models import (
    AssemblyState,
    DraftPlanBody,
    ResourceItemBody,
    ResourceKind,
    compute_plan_digest,
)
from agentscope_extensions.resources.plan_service import PlanService
from agentscope_extensions.resources.store import ResourceStore
from agentscope_extensions.runtime.invocation import InvocationError
from agentscope_extensions.runtime.models import InvocationStatus

pytestmark = pytest.mark.unit


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _grant_invoke(
    client: TestClient,
    admin_token: str,
    employee_token: str,
    approver_token: str,
) -> tuple[str, str]:
    resp = client.post(
        "/api/v1/experts",
        headers=_auth_headers(admin_token),
        json={"name": "Adapter Expert", "description": "", "status": "active"},
    )
    assert resp.status_code == 201
    data = resp.json()
    expert_id, agent_id = data["expert_id"], data["agent_id"]
    sub = client.post(
        "/api/v1/subscription-requests",
        headers=_auth_headers(employee_token),
        json={"expert_id": expert_id},
    )
    request_id = sub.json()["request_id"]
    client.post(
        f"/api/v1/subscription-requests/{request_id}/approve",
        headers=_auth_headers(approver_token),
        json={},
    )
    return expert_id, agent_id


def _patch_happy_chat(
    as_client: AgentScopeClient, monkeypatch: pytest.MonkeyPatch
) -> dict[str, Any]:
    state: dict[str, Any] = {"poll_ids": [], "chat_count": 0, "create_bodies": []}

    def fake_create_session(*_a: Any, **kwargs: Any) -> str:
        state["create_bodies"].append(kwargs)
        return "native_sess_fixed"

    def fake_send_chat(
        *_a: Any,
        message_id: str | None = None,
        **_k: Any,
    ) -> dict[str, Any]:
        state["chat_count"] += 1
        state["last_msg_id"] = message_id
        return {"status": "queued", "queue_item_id": "queue_NOT_poll"}

    def fake_wait(
        _user: str,
        _session: str,
        message_id: str,
        **_k: Any,
    ) -> dict[str, Any]:
        state["poll_ids"].append(message_id)
        return {"state": "finished", "reply_id": "R1", "message_id": message_id}

    def fake_get_message(
        *_a: Any,
        **_k: Any,
    ) -> dict[str, Any]:
        message_id = _a[2] if len(_a) > 2 else _k.get("message_id")
        assert message_id == "R1"
        return {
            "id": "R1",
            "role": "assistant",
            "finished_reason": "completed",
            "content": [{"type": "text", "text": "adapter reply"}],
        }

    monkeypatch.setattr(as_client, "create_session", fake_create_session)
    monkeypatch.setattr(as_client, "send_chat", fake_send_chat)
    monkeypatch.setattr(as_client, "wait_input_result", fake_wait)
    monkeypatch.setattr(as_client, "get_session_message", fake_get_message)
    return state


# --- 01 model config ---


def test_01_create_session_includes_chat_model_config(
    client: TestClient,
    admin_token: str,
    employee_token: str,
    approver_token: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expert_id, _ = _grant_invoke(client, admin_token, employee_token, approver_token)
    as_client = client.app.state.agentscope_client
    state = _patch_happy_chat(as_client, monkeypatch)
    resp = client.post(
        "/api/v1/invocations",
        headers=_auth_headers(employee_token),
        json={"expert_id": expert_id, "input": "hi", "request_id": "req-01"},
    )
    assert resp.status_code == 201, resp.text
    assert state["create_bodies"]
    cfg = state["create_bodies"][0]["chat_model_config"]
    assert cfg["credential_id"] == "cred_test_fake"
    assert cfg["model"] == "gpt-test"


def test_01_missing_model_config_errors(
    settings: Settings,
    mock_verifier: MockJwtVerifier,
    as_mock: Any,
    admin_token: str,
    employee_token: str,
    approver_token: str,
) -> None:
    bare = Settings(
        auth_mode="mock",
        native_identity_mode=settings.native_identity_mode,
        mock_token_issuer=settings.mock_token_issuer,
        mock_token_audience=settings.mock_token_audience,
        mock_jwt_secret=settings.mock_jwt_secret,
        identity_forward_secret=settings.identity_forward_secret,
        agentscope_base_url=settings.agentscope_base_url,
        sqlite_path=settings.sqlite_path.parent / "no-model.db",
        native_ui_base_url=settings.native_ui_base_url,
        native_ui_agent_path_template=settings.native_ui_agent_path_template,
        chat_model_config=None,
    )
    with pytest.raises(ModelConfigMissingError):
        bare.resolve_chat_model_configs("exp_x")

    transport = httpx.MockTransport(as_mock.handler)
    as_client = AgentScopeClient(bare.agentscope_base_url, transport=transport)
    app = create_app(
        bare,
        jwt_verifier=mock_verifier,
        agentscope_client=as_client,
        sqlite_path=bare.sqlite_path,
    )
    with TestClient(app) as c:
        expert_id, _ = _grant_invoke(c, admin_token, employee_token, approver_token)
        resp = c.post(
            "/api/v1/invocations",
            headers=_auth_headers(employee_token),
            json={"expert_id": expert_id, "input": "hi"},
        )
        assert resp.status_code == 400
        detail = resp.json()["detail"]
        assert detail["error_code"] == "MODEL_CONFIG_MISSING"


# --- 02 continue + idempotency ---


def test_02_continue_reuses_native_session_and_request_id(
    client: TestClient,
    admin_token: str,
    employee_token: str,
    approver_token: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expert_id, _ = _grant_invoke(client, admin_token, employee_token, approver_token)
    as_client = client.app.state.agentscope_client
    state = _patch_happy_chat(as_client, monkeypatch)

    first = client.post(
        "/api/v1/invocations",
        headers=_auth_headers(employee_token),
        json={"expert_id": expert_id, "input": "round1", "request_id": "req-02"},
    )
    assert first.status_code == 201
    session_id = first.json()["session_id"]
    native = first.json()["native_session_id"]
    msg1 = first.json()["message_id"]

    second = client.post(
        f"/api/v1/sessions/{session_id}/messages",
        headers=_auth_headers(employee_token),
        json={"input": "round2"},
    )
    assert second.status_code == 201
    assert second.json()["native_session_id"] == native
    assert second.json()["message_id"] != msg1
    assert len(state["create_bodies"]) == 1

    dup = client.post(
        "/api/v1/invocations",
        headers=_auth_headers(employee_token),
        json={"expert_id": expert_id, "input": "round1", "request_id": "req-02"},
    )
    assert dup.status_code == 201
    assert dup.json()["invocation_id"] == first.json()["invocation_id"]
    assert state["chat_count"] == 2


def test_02_concurrent_ensure_native_once(
    client: TestClient,
    admin_token: str,
    employee_token: str,
    approver_token: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expert_id, agent_id = _grant_invoke(
        client, admin_token, employee_token, approver_token
    )
    bind = client.post(
        "/api/v1/sessions/bindings",
        headers=_auth_headers(employee_token),
        json={"expert_id": expert_id, "agent_id": agent_id},
    )
    session_id = bind.json()["session_id"]
    sessions = client.app.state.session_binding_service
    as_client = client.app.state.agentscope_client
    creates: list[str] = []
    lock = threading.Lock()

    def slow_create(*_a: Any, **_k: Any) -> str:
        with lock:
            creates.append("x")
        return f"native_{len(creates)}"

    monkeypatch.setattr(as_client, "create_session", slow_create)
    binding = sessions.get_binding(session_id)
    assert binding is not None
    barrier = threading.Barrier(2)
    results: list[str] = []

    def worker() -> None:
        barrier.wait()
        results.append(
            sessions.ensure_native_session(binding, "user-employee", as_client)
        )

    t1 = threading.Thread(target=worker)
    t2 = threading.Thread(target=worker)
    t1.start()
    t2.start()
    t1.join(timeout=5)
    t2.join(timeout=5)
    assert len(results) == 2
    # Second caller should see the first runtime_ref when set_workspace wins;
    # at most one create should stick on workspace.
    ws = sessions.get_workspace_binding(binding.workspace_id)  # type: ignore[arg-type]
    assert ws.runtime_ref
    assert results.count(ws.runtime_ref) >= 1


# --- 03 poll Msg.id + reply_id text ---


def test_03_poll_uses_msg_id_and_loads_reply(
    client: TestClient,
    admin_token: str,
    employee_token: str,
    approver_token: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expert_id, _ = _grant_invoke(client, admin_token, employee_token, approver_token)
    as_client = client.app.state.agentscope_client
    state = _patch_happy_chat(as_client, monkeypatch)
    resp = client.post(
        "/api/v1/invocations",
        headers=_auth_headers(employee_token),
        json={"expert_id": expert_id, "input": "ping"},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["message_id"] == state["last_msg_id"]
    assert state["poll_ids"] == [state["last_msg_id"]]
    summary = json.loads(body["result_summary"])
    assert summary["reply_id"] == "R1"
    assert summary["reply_text"] == "adapter reply"


def test_03_get_session_message_exact_match() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(
            200,
            json={
                "messages": [
                    {
                        "id": "other",
                        "role": "assistant",
                        "content": [{"type": "text", "text": "wrong"}],
                    },
                    {
                        "id": "R1",
                        "role": "assistant",
                        "content": [{"type": "text", "text": "exact"}],
                    },
                ]
            },
        )

    client = AgentScopeClient(
        "http://agentscope.test",
        transport=httpx.MockTransport(handler),
    )
    msg = client.get_session_message("u", "s", "R1", agent_id="a")
    assert AgentScopeClient.extract_message_text(msg) == "exact"


# --- 04 terminal states ---


def test_04_wait_unknown_reply_then_finished() -> None:
    states = iter(
        [
            {"state": "unknown"},
            {"state": "reply", "reply_id": "tmp"},
            {"state": "finished", "reply_id": "R1"},
        ]
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=next(states))

    client = AgentScopeClient(
        "http://agentscope.test",
        transport=httpx.MockTransport(handler),
    )
    result = client.wait_input_result(
        "u",
        "s",
        "M1",
        agent_id="a",
        timeout_seconds=2.0,
        poll_interval=0.01,
    )
    assert result["state"] == "finished"
    assert result["reply_id"] == "R1"


def test_04_timeout_and_finished_without_reply() -> None:
    def always_unknown(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"state": "unknown"})

    client = AgentScopeClient(
        "http://agentscope.test",
        transport=httpx.MockTransport(always_unknown),
    )
    with pytest.raises(AgentScopeError) as timed:
        client.wait_input_result(
            "u",
            "s",
            "M1",
            agent_id="a",
            timeout_seconds=0.05,
            poll_interval=0.01,
        )
    assert timed.value.error_code == "AGENTSCOPE_TIMEOUT"

    def finished_no_reply(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"state": "finished"})

    client2 = AgentScopeClient(
        "http://agentscope.test",
        transport=httpx.MockTransport(finished_no_reply),
    )
    with pytest.raises(AgentScopeError):
        client2.wait_input_result(
            "u",
            "s",
            "M1",
            agent_id="a",
            timeout_seconds=1.0,
            poll_interval=0.01,
        )


# --- 05 async GET no resend + revoke ---


def test_05_async_get_does_not_resend(
    client: TestClient,
    admin_token: str,
    employee_token: str,
    approver_token: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expert_id, _ = _grant_invoke(client, admin_token, employee_token, approver_token)
    as_client = client.app.state.agentscope_client
    state = _patch_happy_chat(as_client, monkeypatch)
    resp = client.post(
        "/api/v1/invocations",
        headers=_auth_headers(employee_token),
        json={
            "expert_id": expert_id,
            "input": "async",
            "wait_for_result": False,
        },
    )
    assert resp.status_code == 201
    assert resp.json()["status"] == InvocationStatus.STARTED.value
    assert state["chat_count"] == 1
    inv_id = resp.json()["invocation_id"]
    got = client.get(
        f"/api/v1/invocations/{inv_id}",
        headers=_auth_headers(employee_token),
    )
    assert got.status_code == 200
    assert got.json()["status"] == InvocationStatus.COMPLETED.value
    assert state["chat_count"] == 1


def test_05_revoke_stops_after_wait(
    client: TestClient,
    admin_token: str,
    employee_token: str,
    approver_token: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expert_id, _ = _grant_invoke(client, admin_token, employee_token, approver_token)
    as_client = client.app.state.agentscope_client
    _patch_happy_chat(as_client, monkeypatch)
    invocations = client.app.state.invocation_service
    authz = invocations._authz
    phase = {"after_wait": False}
    original = authz.ensure_can

    def ensure_with_revoke(*args: Any, **kwargs: Any) -> Any:
        if phase["after_wait"]:
            from agentscope_extensions.authz.service import AuthzError

            raise AuthzError("revoked")
        return original(*args, **kwargs)

    monkeypatch.setattr(authz, "ensure_can", ensure_with_revoke)

    def fake_wait(*_a: Any, **_k: Any) -> dict[str, Any]:
        phase["after_wait"] = True
        return {"state": "finished", "reply_id": "R1"}

    monkeypatch.setattr(as_client, "wait_input_result", fake_wait)
    interrupted: list[str] = []
    monkeypatch.setattr(
        as_client,
        "interrupt_session",
        lambda *_a, **_k: interrupted.append("x"),
    )
    resp = client.post(
        "/api/v1/invocations",
        headers=_auth_headers(employee_token),
        json={"expert_id": expert_id, "input": "bye"},
    )
    assert resp.status_code == 403
    assert interrupted


# --- 06 skill manifest ---


def test_06_skill_manifest_paths_and_422_fails_assembly(tmp_path: Path) -> None:
    conn = connect(tmp_path / "skill.db")
    migrate(conn)
    guard = ConnectionGuard(conn)
    experts = ExpertStore(guard)
    resources = ResourceStore(guard)
    expert = Expert(
        expert_id=new_id("exp"),
        agent_id="agent_1",
        name="Skill Expert",
        description="",
        owner_id="admin",
        status=ExpertStatus.ACTIVE,
        category_id=None,
        folder_id=None,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    experts.create_expert(expert)
    skill_dir = tmp_path / "customer-profiling"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text("# 客户画像\n", encoding="utf-8")
    ref = skill_dir / "references"
    ref.mkdir()
    (ref / "fields.md").write_text("x", encoding="utf-8")
    digest = "a" * 64
    resources.insert_asset_blob(path=str(skill_dir), digest=digest)
    items = [
        ResourceItemBody(
            kind=ResourceKind.SKILL,
            resource_ref="customer-profiling",
            digest=digest,
        ),
    ]
    plans = PlanService(resources, experts)
    plans.save_draft(
        expert.expert_id,
        DraftPlanBody(base_revision=0, items=items),
        actor_id="admin",
    )
    plans.validate(expert.expert_id)
    plans.activate(
        expert.expert_id,
        expected_digest=compute_plan_digest(items),
        actor_id="admin",
    )

    as_client = MagicMock()
    as_client.list_workspace_skills.return_value = []
    captured: dict[str, Any] = {}

    def capture_upload(*_args: Any, **kwargs: Any) -> None:
        captured.update(kwargs)

    as_client.upload_workspace_skill.side_effect = capture_upload
    sessions = MagicMock()
    sessions.ensure_native_session.return_value = "native_sess"
    assembly = AssemblyService(
        resources,
        sessions,
        as_client,
        MagicMock(),
        extension_base_url="http://test",
        settings=Settings(auth_mode="mock", native_identity_mode="identity_dev_only"),
    )
    binding = SessionBinding(
        session_id="sess_1",
        expert_id=expert.expert_id,
        agent_id=expert.agent_id,
        employee_id="user-employee",
        workspace_id="ws_1",
        status=SessionBindingStatus.ACTIVE,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    principal = Principal(
        subject="user-employee",
        roles=[Role.EMPLOYEE],
        actor_context=ActorContext.RUNTIME,
    )
    view = assembly.ensure_assembly(principal, expert, binding)
    assert view.state == AssemblyState.READY
    files = captured["files"]
    paths = [p for p, _ in files]
    assert paths == sorted(paths)
    assert "customer-profiling/SKILL.md" in paths
    assert any(p.startswith("customer-profiling/references/") for p in paths)
    entries = captured["manifest"]["entries"]
    assert {e["path"] for e in entries} == set(paths)
    for path, content in files:
        entry = next(e for e in entries if e["path"] == path)
        assert entry["size"] == len(content)

    # 422 from native → FAILED, hook blocks chat
    as_client2 = MagicMock()
    as_client2.list_workspace_skills.return_value = []
    as_client2.upload_workspace_skill.side_effect = AgentScopeError(
        "invalid manifest",
        status_code=422,
    )
    assembly2 = AssemblyService(
        resources,
        sessions,
        as_client2,
        MagicMock(),
        extension_base_url="http://test",
        settings=Settings(auth_mode="mock", native_identity_mode="identity_dev_only"),
    )
    binding2 = SessionBinding(
        session_id="sess_2",
        expert_id=expert.expert_id,
        agent_id=expert.agent_id,
        employee_id="user-employee",
        workspace_id="ws_2",
        status=SessionBindingStatus.ACTIVE,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    failed = assembly2.ensure_assembly(principal, expert, binding2)
    assert failed.state == AssemblyState.FAILED
    hook = make_assembly_hook(assembly2)
    with pytest.raises(InvocationError) as exc:
        hook(principal, expert, binding2)
    assert exc.value.error_code == "ASSEMBLY_FAILED"


def test_06_existing_skill_without_digest_fails(tmp_path: Path) -> None:
    conn = connect(tmp_path / "dup.db")
    migrate(conn)
    guard = ConnectionGuard(conn)
    experts = ExpertStore(guard)
    resources = ResourceStore(guard)
    expert = Expert(
        expert_id=new_id("exp"),
        agent_id="agent_1",
        name="Dup",
        description="",
        owner_id="admin",
        status=ExpertStatus.ACTIVE,
        category_id=None,
        folder_id=None,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    experts.create_expert(expert)
    skill_dir = tmp_path / "industry-profiling"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text("# 行业\n", encoding="utf-8")
    digest = "b" * 64
    resources.insert_asset_blob(path=str(skill_dir), digest=digest)
    items = [
        ResourceItemBody(
            kind=ResourceKind.SKILL,
            resource_ref="industry-profiling",
            digest=digest,
        ),
    ]
    plans = PlanService(resources, experts)
    plans.save_draft(
        expert.expert_id,
        DraftPlanBody(base_revision=0, items=items),
        actor_id="admin",
    )
    plans.validate(expert.expert_id)
    plans.activate(
        expert.expert_id,
        expected_digest=compute_plan_digest(items),
        actor_id="admin",
    )
    as_client = MagicMock()
    as_client.list_workspace_skills.return_value = [{"name": "industry-profiling"}]
    sessions = MagicMock()
    sessions.ensure_native_session.return_value = "ns"
    assembly = AssemblyService(
        resources,
        sessions,
        as_client,
        MagicMock(),
        extension_base_url="http://test",
        settings=Settings(auth_mode="mock", native_identity_mode="identity_dev_only"),
    )
    binding = SessionBinding(
        session_id="s",
        expert_id=expert.expert_id,
        agent_id=expert.agent_id,
        employee_id="user-employee",
        workspace_id="w",
        status=SessionBindingStatus.ACTIVE,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    principal = Principal(
        subject="user-employee",
        roles=[Role.EMPLOYEE],
        actor_context=ActorContext.RUNTIME,
    )
    view = assembly.ensure_assembly(principal, expert, binding)
    assert view.state == AssemblyState.FAILED
    as_client.upload_workspace_skill.assert_not_called()


# --- 07 management paths still work ---


def test_07_expert_manage_authz_without_resource_plan(
    client: TestClient,
    admin_token: str,
    employee_token: str,
    approver_token: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expert_id, _ = _grant_invoke(client, admin_token, employee_token, approver_token)
    listed = client.get("/api/v1/experts", headers=_auth_headers(admin_token))
    assert listed.status_code == 200
    as_client = client.app.state.agentscope_client
    _patch_happy_chat(as_client, monkeypatch)
    resp = client.post(
        "/api/v1/invocations",
        headers=_auth_headers(employee_token),
        json={"expert_id": expert_id, "input": "no plan"},
    )
    assert resp.status_code == 201
    assert resp.json()["status"] == InvocationStatus.COMPLETED.value


def test_followup_async_one_send_multiple_queries(
    client: TestClient,
    admin_token: str,
    employee_token: str,
    approver_token: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Advance the same input through unknown, reply and finished without resend."""
    expert_id, _ = _grant_invoke(client, admin_token, employee_token, approver_token)
    as_client = client.app.state.agentscope_client
    state = _patch_happy_chat(as_client, monkeypatch)
    monkeypatch.setattr(
        as_client,
        "wait_input_result",
        AgentScopeClient.wait_input_result.__get__(as_client),
    )
    stage = {"state": "unknown", "input_paths": []}
    original_get = as_client._client.get

    def fake_get(url: str, **kwargs: Any) -> httpx.Response:
        if "/inputs/" in url and url.endswith("/result"):
            stage["input_paths"].append(url)
            payload = {"state": stage["state"]}
            if stage["state"] == "finished":
                payload["reply_id"] = "R1"
            return httpx.Response(200, json=payload)
        if url.endswith("/status"):
            return httpx.Response(200, json={"status": "running"})
        return original_get(url, **kwargs)

    monkeypatch.setattr(as_client._client, "get", fake_get)
    created = client.post(
        "/api/v1/invocations",
        headers=_auth_headers(employee_token),
        json={"expert_id": expert_id, "input": "synthetic", "wait_for_result": False},
    )
    assert created.status_code == 201
    invocation_id = created.json()["invocation_id"]
    assert created.json()["status"] == InvocationStatus.STARTED.value
    for pending in ("unknown", "reply"):
        stage["state"] = pending
        response = client.get(
            f"/api/v1/invocations/{invocation_id}",
            headers=_auth_headers(employee_token),
        )
        assert response.status_code == 200
        assert response.json()["status"] == InvocationStatus.STARTED.value
    stage["state"] = "finished"
    finished = client.get(
        f"/api/v1/invocations/{invocation_id}",
        headers=_auth_headers(employee_token),
    )
    assert finished.json()["status"] == InvocationStatus.COMPLETED.value
    assert (
        json.loads(finished.json()["result_summary"])["reply_text"] == "adapter reply"
    )
    again = client.get(
        f"/api/v1/invocations/{invocation_id}",
        headers=_auth_headers(employee_token),
    )
    assert again.json()["status"] == InvocationStatus.COMPLETED.value
    assert state["chat_count"] == 1
    assert stage["input_paths"]
    assert all(
        f"/inputs/{state['last_msg_id']}/result" in path
        for path in stage["input_paths"]
    )
