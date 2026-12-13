"""Server-side session / workspace binding with continuous authorization."""

from __future__ import annotations

from threading import Lock
from typing import TYPE_CHECKING, Any
from weakref import WeakValueDictionary

from agentscope_extensions.auth.principal import Principal

if TYPE_CHECKING:
    from agentscope_extensions.adapters.agentscope.client import AgentScopeClient
    from agentscope_extensions.config import Settings
from agentscope_extensions.authz.epoch import AuthEpochService
from agentscope_extensions.authz.models import (
    Permission,
    SessionBinding,
    SessionBindingStatus,
    WorkspaceBinding,
)
from agentscope_extensions.authz.service import AuthzError, AuthzService
from agentscope_extensions.authz.store import AuthzStore
from agentscope_extensions.config import ModelConfigMissingError
from agentscope_extensions.experts.models import new_id, utc_now

# Locks coordinate callers within one process, including separate service objects.
# The durable SQLite claim is still required across processes and after crashes.
_workspace_locks_guard = Lock()
_workspace_locks: WeakValueDictionary[str, Any] = WeakValueDictionary()


def _workspace_lock(workspace_id: str) -> Any:
    with _workspace_locks_guard:
        lock = _workspace_locks.get(workspace_id)
        if lock is None:
            lock = Lock()
            _workspace_locks[workspace_id] = lock
        return lock


def pack_auth_version(subject_version: int, expert_version: int) -> int:
    return (subject_version << 32) | (expert_version & 0xFFFFFFFF)


def unpack_auth_version(packed: int) -> tuple[int, int]:
    return packed >> 32, packed & 0xFFFFFFFF


class SessionBindingError(Exception):
    def __init__(
        self,
        message: str,
        *,
        status_code: int = 403,
        error_code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code


class SessionBindingService:
    def __init__(
        self,
        store: AuthzStore,
        authz: AuthzService,
        epoch: AuthEpochService | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._store = store
        self._authz = authz
        self._epoch = epoch
        self._settings = settings

    def _resolve_model_configs(
        self,
        expert_id: str,
    ) -> tuple[dict[str, Any], dict[str, Any] | None]:
        if self._settings is None:
            raise SessionBindingError(
                "chat model config is required to create a native session",
                status_code=400,
                error_code="MODEL_CONFIG_MISSING",
            )
        try:
            return self._settings.resolve_chat_model_configs(expert_id)
        except ModelConfigMissingError as exc:
            raise SessionBindingError(
                str(exc),
                status_code=400,
                error_code=ModelConfigMissingError.error_code,
            ) from exc

    def create_binding(
        self,
        principal: Principal,
        expert_id: str,
        agent_id: str,
        *,
        agentscope_client: AgentScopeClient | None = None,
        native_user_id: str | None = None,
    ) -> SessionBinding:
        try:
            self._authz.ensure_can(principal, expert_id, Permission.INVOKE)
        except AuthzError as exc:
            raise SessionBindingError(str(exc), status_code=403) from exc
        session_id = new_id("sess")
        workspace_id = new_id("ws")
        sub_v, exp_v = self._store.get_versions(principal.subject, expert_id)
        if self._epoch is not None and self._epoch._redis is not None:
            sub_v, exp_v = self._epoch.publish_versions(
                principal.subject,
                expert_id,
            )
        now = utc_now()
        native_session_id: str | None = None
        if agentscope_client is not None:
            uid = native_user_id or principal.subject
            primary, fallback = self._resolve_model_configs(expert_id)
            native_session_id = agentscope_client.create_session(
                uid,
                agent_id,
                workspace_id=workspace_id,
                chat_model_config=primary,
                fallback_chat_model_config=fallback,
            )
        binding = SessionBinding(
            session_id=session_id,
            employee_id=principal.subject,
            dept_id=principal.dept_id,
            expert_id=expert_id,
            agent_id=agent_id,
            workspace_id=workspace_id,
            auth_version=pack_auth_version(sub_v, exp_v),
            status=SessionBindingStatus.CREATED,
            created_at=now,
            updated_at=now,
        )
        self._store.create_session_binding(binding)
        ws = WorkspaceBinding(
            workspace_id=workspace_id,
            session_id=session_id,
            employee_id=principal.subject,
            expert_id=expert_id,
            runtime_ref=native_session_id,
            status="active",
            created_at=now,
            updated_at=now,
        )
        self._store.create_workspace_binding(ws)
        updated = self._store.update_session_status(
            session_id,
            SessionBindingStatus.ACTIVE,
        )
        return updated or binding

    def authorize_continue(
        self,
        principal: Principal,
        session_id: str,
    ) -> SessionBinding:
        binding = self._store.get_session_binding(session_id)
        if binding is None:
            raise SessionBindingError("session not found", status_code=404)
        if binding.employee_id != principal.subject:
            self._store.update_session_status(session_id, SessionBindingStatus.REVOKED)
            raise SessionBindingError("session principal mismatch", status_code=403)
        if binding.status == SessionBindingStatus.REVOKED:
            raise SessionBindingError("session revoked", status_code=403)
        try:
            self._authz.ensure_can(principal, binding.expert_id, Permission.INVOKE)
        except AuthzError as exc:
            if exc.error_code == "AUTHZ_EPOCH_UNAVAILABLE":
                raise SessionBindingError(
                    str(exc),
                    status_code=403,
                    error_code="AUTHZ_EPOCH_UNAVAILABLE",
                ) from exc
            self._store.update_session_status(session_id, SessionBindingStatus.REVOKED)
            raise SessionBindingError(str(exc), status_code=403) from exc
        sub_v, exp_v = unpack_auth_version(binding.auth_version)
        require_epoch = bool(
            self._settings is not None and self._settings.require_redis_epoch
        )
        redis_client = None if self._epoch is None else self._epoch._redis
        if require_epoch:
            readable = (
                self._epoch is not None
                and redis_client is not None
                and self._epoch.redis_readable()
            )
            if not readable:
                raise SessionBindingError(
                    "authorization epoch unavailable",
                    status_code=403,
                    error_code="AUTHZ_EPOCH_UNAVAILABLE",
                )
        if self._epoch is not None and redis_client is not None:
            epoch_ok = self._epoch.check_epoch(
                principal.subject,
                binding.expert_id,
                (sub_v, exp_v),
            )
            if not epoch_ok:
                self._store.update_session_status(
                    session_id, SessionBindingStatus.REVOKED
                )
                raise SessionBindingError(
                    "authorization epoch stale or indeterminate",
                    status_code=403,
                )
        if binding.status == SessionBindingStatus.CREATED:
            binding = (
                self._store.update_session_status(
                    session_id,
                    SessionBindingStatus.ACTIVE,
                )
                or binding
            )
        return binding

    def get_binding(self, session_id: str) -> SessionBinding | None:
        return self._store.get_session_binding(session_id)

    def revoke_session(self, session_id: str) -> SessionBinding | None:
        return self._store.update_session_status(
            session_id,
            SessionBindingStatus.REVOKED,
        )

    def get_workspace_binding(self, workspace_id: str) -> WorkspaceBinding:
        ws = self._store.get_workspace_binding(workspace_id)
        if ws is None:
            raise SessionBindingError("workspace not found", status_code=404)
        return ws

    def ensure_native_session(
        self,
        binding: SessionBinding,
        native_user_id: str,
        agentscope_client: AgentScopeClient,
    ) -> str:
        """Ensure workspace ``runtime_ref`` holds an AgentScope session id."""
        if not binding.workspace_id:
            raise SessionBindingError("session missing workspace", status_code=500)
        with _workspace_lock(binding.workspace_id):
            ws = self.get_workspace_binding(binding.workspace_id)
            if ws.status not in ("active", "native_create_pending"):
                raise SessionBindingError("workspace is not active", status_code=403)
            if ws.status == "active" and ws.runtime_ref:
                return ws.runtime_ref
            if ws.status != "active":
                raise SessionBindingError(
                    "native session creation pending or uncertain; "
                    "reconciliation required",
                    status_code=503,
                    error_code="NATIVE_SESSION_CREATE_UNCERTAIN",
                )
            primary, fallback = self._resolve_model_configs(binding.expert_id)
            if not self._store.claim_native_session_creation(binding.workspace_id):
                ws = self.get_workspace_binding(binding.workspace_id)
                if ws.status not in ("active", "native_create_pending"):
                    raise SessionBindingError(
                        "workspace is not active", status_code=403
                    )
                if ws.status == "active" and ws.runtime_ref:
                    return ws.runtime_ref
                raise SessionBindingError(
                    "native session creation pending or uncertain; "
                    "reconciliation required",
                    status_code=503,
                    error_code="NATIVE_SESSION_CREATE_UNCERTAIN",
                )
            try:
                native_session_id = agentscope_client.create_session(
                    native_user_id,
                    binding.agent_id,
                    workspace_id=binding.workspace_id,
                    chat_model_config=primary,
                    fallback_chat_model_config=fallback,
                )
                if (
                    not isinstance(native_session_id, str)
                    or not native_session_id.strip()
                ):
                    raise ValueError("native session id missing")
                if (
                    self._settings is not None
                    and self._settings.verify_native_session_owner
                ):
                    self._verify_session_owner(
                        agentscope_client,
                        binding,
                        native_user_id,
                        native_session_id,
                    )
                if not self._store.finish_native_session_creation(
                    binding.workspace_id,
                    native_session_id,
                ):
                    raise RuntimeError("native session claim changed before commit")
            except SessionBindingError:
                raise
            except Exception as exc:
                # Never clear the durable claim: the native side may have succeeded.
                raise SessionBindingError(
                    "native session creation outcome uncertain; "
                    "reconciliation required",
                    status_code=503,
                    error_code="NATIVE_SESSION_CREATE_UNCERTAIN",
                ) from exc
            return native_session_id

    def _verify_session_owner(
        self,
        client: AgentScopeClient,
        binding: SessionBinding,
        native_user_id: str,
        native_session_id: str,
    ) -> None:
        from agentscope_extensions.adapters.agentscope.client import AgentScopeError

        try:
            listed = client.list_sessions(native_user_id, binding.agent_id)
        except AgentScopeError as exc:
            raise SessionBindingError(
                "native session creation outcome uncertain; reconciliation required",
                status_code=503,
                error_code="NATIVE_SESSION_CREATE_UNCERTAIN",
            ) from exc
        match = None
        for row in listed:
            sid = row.get("id") or row.get("session_id")
            if sid == native_session_id:
                match = row
                break
        user_id = None if match is None else match.get("user_id")
        agent_id = None if match is None else match.get("agent_id")
        workspace_id = None if match is None else match.get("workspace_id")
        mismatched = (
            match is None
            or (user_id not in (None, "") and user_id != native_user_id)
            or (agent_id not in (None, "") and agent_id != binding.agent_id)
            or (workspace_id not in (None, "") and workspace_id != binding.workspace_id)
        )
        if mismatched:
            raise SessionBindingError(
                "native session ownership does not match the binding",
                status_code=409,
                error_code="NATIVE_SESSION_OWNERSHIP_MISMATCH",
            )
