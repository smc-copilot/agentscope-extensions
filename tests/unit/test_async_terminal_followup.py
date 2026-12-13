"""Follow-up regressions for native terminal replies."""

from unittest.mock import Mock

import pytest

from agentscope_extensions.adapters.agentscope.client import AgentScopeError
from agentscope_extensions.runtime.invocation import InvocationService
from agentscope_extensions.runtime.models import InvocationRecord, InvocationStatus


def make_service():
    store, authz, sessions, experts, native, authz_store = (Mock() for _ in range(6))
    service = InvocationService(store, authz, sessions, experts, native, authz_store)
    record = InvocationRecord.new(
        request_id="request",
        expert_id="expert",
        agent_id="agent",
        employee_id="employee",
        native_user_id="native",
        native_session_id="session",
    )
    record.message_id = "input-id"
    record.status = InvocationStatus.STARTED
    store.get.return_value = record
    store.update.side_effect = lambda item: item
    principal = Mock(subject="employee")
    return service, record, principal, native


@pytest.mark.parametrize(
    "reason", ["error", "interrupted", "length", "exceed_max_iters", None]
)
def test_reject_unsuccessful_terminal_reply(reason):
    service, record, _, native = make_service()
    native.get_session_message.return_value = {
        "id": "reply-id",
        "role": "assistant",
        "finished_reason": reason,
        "content": [{"type": "text", "text": "same text"}],
    }
    with pytest.raises(AgentScopeError):
        service._load_reply_text(
            record, "session", {"state": "finished", "reply_id": "reply-id"}
        )


def test_async_get_advances_original_input():
    service, record, principal, native = make_service()
    native.wait_input_result.return_value = {
        "state": "finished",
        "reply_id": "reply-id",
    }
    native.get_session_message.return_value = {
        "id": "reply-id",
        "role": "assistant",
        "finished_reason": "completed",
        "content": [{"type": "text", "text": "same text"}],
    }
    result = service.get_invocation(principal, record.invocation_id)
    assert result.status == InvocationStatus.COMPLETED
    assert native.wait_input_result.call_args.args[2] == "input-id"
    native.send_chat.assert_not_called()


@pytest.mark.parametrize("role", [None, "user", "system", "agent"])
def test_missing_or_wrong_role_is_rejected(role):
    service, record, _, native = make_service()
    native.get_session_message.return_value = {
        "role": role,
        "finished_reason": "completed",
        "content": "x",
    }
    with pytest.raises(AgentScopeError):
        service._load_reply_text(
            record, "session", {"state": "finished", "reply_id": "r"}
        )


def test_pending_timeout_remains_started():
    service, record, principal, native = make_service()
    native.wait_input_result.side_effect = AgentScopeError(
        "timeout", error_code="AGENTSCOPE_TIMEOUT"
    )
    result = service.get_invocation(principal, record.invocation_id)
    assert result.status == InvocationStatus.STARTED
    assert result.error_code == "AGENTSCOPE_TIMEOUT"
    native.send_chat.assert_not_called()


def test_missing_input_correlation_is_indeterminate():
    service, record, principal, native = make_service()
    record.message_id = None
    result = service.get_invocation(principal, record.invocation_id)
    assert result.status == InvocationStatus.FAILED
    assert result.error_code == "INDETERMINATE_INVOCATION"
    native.send_chat.assert_not_called()


def test_auth_revocation_never_delivers_reply():
    from agentscope_extensions.authz.service import AuthzError
    from agentscope_extensions.runtime.invocation import InvocationError

    service, record, principal, native = make_service()
    native.wait_input_result.return_value = {"state": "finished", "reply_id": "r"}
    native.get_session_message.return_value = {
        "role": "assistant",
        "finished_reason": "completed",
        "content": "secret",
    }
    service._authz.ensure_can.side_effect = AuthzError("revoked")
    with pytest.raises(InvocationError) as exc:
        service.get_invocation(principal, record.invocation_id)
    assert exc.value.status_code == 403
    assert record.status == InvocationStatus.REVOKED
    assert "secret" not in (record.result_summary or "")
    native.send_chat.assert_not_called()


@pytest.mark.parametrize("async_mode", [False, True])
@pytest.mark.parametrize(
    "reason", ["completed", "error", "interrupted", "length", None]
)
def test_sync_and_async_use_same_terminal_validation(async_mode, reason):
    from agentscope_extensions.runtime.invocation import InvocationError

    service, record, principal, native = make_service()
    native.wait_input_result.return_value = {"state": "finished", "reply_id": "r"}
    native.get_session_message.return_value = {
        "id": "r",
        "role": "assistant",
        "finished_reason": reason,
        "content": [{"type": "text", "text": "same text"}],
    }
    if reason != "completed" and not async_mode:
        with pytest.raises(InvocationError):
            service._finish_invocation(principal, record, 2, asynchronous=False)
    else:
        result = service._finish_invocation(
            principal, record, 2, asynchronous=async_mode
        )
        assert result.status == (
            InvocationStatus.COMPLETED
            if reason == "completed"
            else InvocationStatus.FAILED
        )


def test_completed_record_denies_revoked_delivery_without_changing_status():
    from agentscope_extensions.authz.service import AuthzError
    from agentscope_extensions.runtime.invocation import InvocationError

    service, record, principal, _ = make_service()
    record.status = InvocationStatus.COMPLETED
    record.result_summary = "sensitive text"
    service._authz.ensure_can.side_effect = AuthzError("revoked")
    with pytest.raises(InvocationError) as exc:
        service.get_invocation(principal, record.invocation_id)
    assert exc.value.status_code == 403
    assert record.status == InvocationStatus.COMPLETED
    service._store.update.assert_not_called()


def test_store_rejects_stale_terminal_overwrite():
    import sqlite3

    from agentscope_extensions.experts.db import ConnectionGuard
    from agentscope_extensions.runtime.store import InvocationStore

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE invocation (
        invocation_id TEXT PRIMARY KEY, request_id TEXT, session_id TEXT,
        native_session_id TEXT, expert_id TEXT, agent_id TEXT, employee_id TEXT,
        native_user_id TEXT, message_id TEXT, status TEXT, result_summary TEXT,
        auth_version INTEGER, error_code TEXT, input_digest TEXT, app_id TEXT,
        created_at TEXT, updated_at TEXT
    )""")
    store = InvocationStore(ConnectionGuard(conn))
    record = InvocationRecord.new(
        request_id="r", expert_id="e", agent_id="a", employee_id="u", native_user_id="n"
    )
    store.insert(record)
    stale = record.model_copy(deep=True)
    record.status = InvocationStatus.COMPLETED
    record.result_summary = "answer"
    store.update(record)
    for status in (
        InvocationStatus.STARTED,
        InvocationStatus.FAILED,
        InvocationStatus.REVOKED,
    ):
        stale.status = status
        stale.result_summary = None
        current = store.update(stale)
        assert current.status == InvocationStatus.COMPLETED
        assert current.result_summary == "answer"


@pytest.mark.parametrize(
    "native_status", ["awaiting_permission", "awaiting_external_result"]
)
def test_session_wait_is_nonterminal_hint_and_later_completes(native_status):
    service, record, principal, native = make_service()
    native.wait_input_result.side_effect = [
        AgentScopeError("timeout", error_code="AGENTSCOPE_TIMEOUT"),
        {"state": "finished", "reply_id": "reply-id"},
    ]
    native.get_session_status.return_value = {"status": native_status}
    native.get_session_message.return_value = {
        "id": "reply-id",
        "role": "assistant",
        "finished_reason": "completed",
        "content": [{"type": "text", "text": "done"}],
    }
    waiting = service.get_invocation(principal, record.invocation_id)
    assert waiting.status == InvocationStatus.STARTED
    assert waiting.error_code == "SESSION_" + native_status.upper()
    service._store.update.assert_not_called()
    result = service.get_invocation(principal, record.invocation_id)
    assert result.status == InvocationStatus.COMPLETED
    assert result.error_code is None
    native.send_chat.assert_not_called()
    assert native.get_session_status.call_args.kwargs["timeout_seconds"] <= 0.2


def test_status_probe_failure_is_not_terminal():
    service, record, principal, native = make_service()
    native.wait_input_result.side_effect = AgentScopeError(
        "timeout", error_code="AGENTSCOPE_TIMEOUT"
    )
    native.get_session_status.side_effect = AgentScopeError("offline")
    result = service.get_invocation(principal, record.invocation_id)
    assert result.status == InvocationStatus.STARTED
    assert result.error_code == "AGENTSCOPE_TIMEOUT"
    service._store.update.assert_not_called()


@pytest.mark.parametrize(
    "native_status", ["awaiting_permission", "awaiting_external_result"]
)
def test_synchronous_wait_returns_nonterminal_hint(native_status):
    service, record, principal, native = make_service()
    native.wait_input_result.side_effect = AgentScopeError(
        "timeout", error_code="AGENTSCOPE_TIMEOUT"
    )
    native.get_session_status.return_value = {"status": native_status}
    result = service._finish_invocation(principal, record, 2, asynchronous=False)
    assert result.status == InvocationStatus.STARTED
    assert result.error_code == "SESSION_" + native_status.upper()
    service._store.update.assert_not_called()


def test_synchronous_timeout_not_confused_with_human_wait():
    service, record, principal, native = make_service()
    native.wait_input_result.side_effect = AgentScopeError(
        "timeout", error_code="AGENTSCOPE_TIMEOUT"
    )
    native.get_session_status.return_value = {"status": "running"}
    view = service._finish_invocation(principal, record, 2, asynchronous=False)
    assert view.error_code == "AGENTSCOPE_TIMEOUT"
    assert record.status == InvocationStatus.STARTED
    service._store.update.assert_not_called()
