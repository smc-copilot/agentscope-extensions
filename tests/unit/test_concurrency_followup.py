"""Controlled native-session creation races; no native service is contacted."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event, Lock
from unittest.mock import Mock

import pytest
from test_adapter_fixes import _auth_headers, _grant_invoke

from agentscope_extensions.sessions.binding import SessionBindingError

pytestmark = pytest.mark.unit


def make_binding(client, admin_token, employee_token, approver_token):
    expert, agent = _grant_invoke(client, admin_token, employee_token, approver_token)
    response = client.post(
        "/api/v1/sessions/bindings",
        headers=_auth_headers(employee_token),
        json={"expert_id": expert, "agent_id": agent},
    )
    assert response.status_code == 201
    service = client.app.state.session_binding_service
    return service, service.get_binding(response.json()["session_id"])


def test_same_workspace_once(client, admin_token, employee_token, approver_token):
    service, binding = make_binding(client, admin_token, employee_token, approver_token)
    entered, release, second_started = Event(), Event(), Event()
    creates = []
    lock = Lock()

    def create(*args, **kwargs):
        with lock:
            creates.append(f"native-{len(creates) + 1}")
            result = creates[-1]
        entered.set()
        assert release.wait(5)
        return result

    native = Mock(create_session=create)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(service.ensure_native_session, binding, "user", native)
        assert entered.wait(5)

        def second():
            second_started.set()
            return service.ensure_native_session(binding, "user", native)

        other = pool.submit(second)
        assert second_started.wait(5)
        Event().wait(0.2)
        release.set()
        results = [first.result(5), other.result(5)]
    ref = service.get_workspace_binding(binding.workspace_id).runtime_ref
    assert len(creates) == 1
    assert results == [ref, ref]
    assert service.ensure_native_session(binding, "user", native) == ref
    assert len(creates) == 1


def test_independent_workspaces_do_not_block(
    client, admin_token, employee_token, approver_token
):
    service, one = make_binding(client, admin_token, employee_token, approver_token)
    _, two = make_binding(client, admin_token, employee_token, approver_token)
    entered, release = Event(), Event()

    def create(*args, **kwargs):
        if kwargs["workspace_id"] == one.workspace_id:
            entered.set()
            assert release.wait(5)
        return "native-" + kwargs["workspace_id"]

    native = Mock(create_session=create)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(service.ensure_native_session, one, "user", native)
        assert entered.wait(5)
        second = pool.submit(service.ensure_native_session, two, "user", native)
        try:
            assert second.result(2) == "native-" + two.workspace_id
        finally:
            release.set()
        assert first.result(5) == "native-" + one.workspace_id


def test_uncertain_create_is_not_retried(
    client, admin_token, employee_token, approver_token
):
    service, binding = make_binding(client, admin_token, employee_token, approver_token)
    native = Mock()
    native.create_session.side_effect = TimeoutError("response lost")
    for _ in range(2):
        with pytest.raises(SessionBindingError) as error:
            service.ensure_native_session(binding, "user", native)
        assert error.value.error_code == "NATIVE_SESSION_CREATE_UNCERTAIN"
    assert native.create_session.call_count == 1
    assert service.get_workspace_binding(binding.workspace_id).runtime_ref is None


def test_durable_claim_fails_closed(
    client, admin_token, employee_token, approver_token
):
    service, binding = make_binding(client, admin_token, employee_token, approver_token)
    assert service._store.claim_native_session_creation(binding.workspace_id)
    native = Mock()
    with pytest.raises(SessionBindingError) as error:
        service.ensure_native_session(binding, "user", native)
    assert error.value.error_code == "NATIVE_SESSION_CREATE_UNCERTAIN"
    native.create_session.assert_not_called()
    assert (
        service.get_workspace_binding(binding.workspace_id).status
        == "native_create_pending"
    )


def test_workspace_closed_during_create_is_not_overwritten(
    client, admin_token, employee_token, approver_token
):
    service, binding = make_binding(client, admin_token, employee_token, approver_token)

    def create(*args, **kwargs):
        with service._store._tx() as conn:
            conn.execute(
                "UPDATE workspace_binding SET status = 'closed' WHERE workspace_id = ?",
                (binding.workspace_id,),
            )
        return "native-created-before-close"

    native = Mock()
    native.create_session.side_effect = create
    with pytest.raises(SessionBindingError) as error:
        service.ensure_native_session(binding, "user", native)
    assert error.value.error_code == "NATIVE_SESSION_CREATE_UNCERTAIN"
    workspace = service.get_workspace_binding(binding.workspace_id)
    assert workspace.status == "closed"
    assert workspace.runtime_ref is None
    with pytest.raises(SessionBindingError):
        service.ensure_native_session(binding, "user", native)
    native.create_session.assert_called_once()


@pytest.mark.parametrize("status", ["closed", "revoked"])
@pytest.mark.parametrize("during_claim", [False, True])
def test_inactive_workspace_never_returns_existing_reference(
    client,
    admin_token,
    employee_token,
    approver_token,
    monkeypatch,
    status,
    during_claim,
):
    service, binding = make_binding(client, admin_token, employee_token, approver_token)

    def deactivate():
        with service._store._tx() as conn:
            conn.execute(
                "UPDATE workspace_binding SET status = ?, runtime_ref = ? "
                "WHERE workspace_id = ?",
                (status, "old-native", binding.workspace_id),
            )

    if during_claim:

        def lose_claim(workspace_id):
            deactivate()
            return False

        monkeypatch.setattr(service._store, "claim_native_session_creation", lose_claim)
    else:
        deactivate()
    native = Mock()
    with pytest.raises(SessionBindingError):
        service.ensure_native_session(binding, "user", native)
    native.create_session.assert_not_called()


def _process_ensure(db_path, settings, binding, entered, release, results, fail):
    from agentscope_extensions.authz.store import AuthzStore
    from agentscope_extensions.experts.db import ConnectionGuard, connect
    from agentscope_extensions.sessions.binding import SessionBindingService

    conn = connect(db_path)
    service = SessionBindingService(
        AuthzStore(ConnectionGuard(conn)), None, settings=settings
    )

    class Native:
        def create_session(self, *args, **kwargs):
            results.put(("create", binding.workspace_id))
            entered.set()
            if fail:
                raise TimeoutError("native response lost")
            if not release.wait(10):
                raise TimeoutError("test did not release native call")
            return "process-native"

    try:
        result = service.ensure_native_session(binding, "user", Native())
        results.put(("ok", result))
    except SessionBindingError as exc:
        results.put(("error", exc.status_code, exc.error_code))
    finally:
        conn.close()


def test_separate_processes_share_durable_claim(
    client, admin_token, employee_token, approver_token
):
    import multiprocessing

    service, binding = make_binding(client, admin_token, employee_token, approver_token)
    ctx = multiprocessing.get_context("spawn")
    entered, release, results = ctx.Event(), ctx.Event(), ctx.Queue()
    args = (
        service._settings.sqlite_path,
        service._settings,
        binding,
        entered,
        release,
        results,
    )
    first = ctx.Process(target=_process_ensure, args=(*args, False))
    first.start()
    try:
        assert entered.wait(10)
        assert results.get(timeout=5)[0] == "create"
        other = ctx.Process(target=_process_ensure, args=(*args, False))
        other.start()
        try:
            assert results.get(timeout=10) == (
                "error",
                503,
                "NATIVE_SESSION_CREATE_UNCERTAIN",
            )
        finally:
            other.join(10)
            if other.is_alive():
                other.terminate()
                other.join()
        assert other.exitcode == 0
    finally:
        release.set()
        first.join(10)
        if first.is_alive():
            first.terminate()
            first.join()
    assert first.exitcode == 0
    assert results.get(timeout=5) == ("ok", "process-native")
    assert (
        service.get_workspace_binding(binding.workspace_id).runtime_ref
        == "process-native"
    )


def test_uncertain_claim_survives_process_restart(
    client, admin_token, employee_token, approver_token
):
    import multiprocessing

    service, binding = make_binding(client, admin_token, employee_token, approver_token)
    ctx = multiprocessing.get_context("spawn")
    entered, release, results = ctx.Event(), ctx.Event(), ctx.Queue()
    args = (
        service._settings.sqlite_path,
        service._settings,
        binding,
        entered,
        release,
        results,
    )
    for attempt in range(2):
        process = ctx.Process(target=_process_ensure, args=(*args, True))
        process.start()
        process.join(10)
        if process.is_alive():
            process.terminate()
            process.join()
        assert process.exitcode == 0
        if attempt == 0:
            assert results.get(timeout=5)[0] == "create"
        assert results.get(timeout=5) == (
            "error",
            503,
            "NATIVE_SESSION_CREATE_UNCERTAIN",
        )
    ws = service.get_workspace_binding(binding.workspace_id)
    assert ws.status == "native_create_pending"
    assert ws.runtime_ref is None
