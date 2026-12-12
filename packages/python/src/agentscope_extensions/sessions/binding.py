"""Server-side session / workspace binding with continuous authorization."""

from __future__ import annotations

from agentscope_extensions.auth.principal import Principal
from agentscope_extensions.authz.epoch import AuthEpochService
from agentscope_extensions.authz.models import (
    Permission,
    SessionBinding,
    SessionBindingStatus,
    WorkspaceBinding,
)
from agentscope_extensions.authz.service import AuthzError, AuthzService
from agentscope_extensions.authz.store import AuthzStore
from agentscope_extensions.experts.models import new_id, utc_now


def pack_auth_version(subject_version: int, expert_version: int) -> int:
    return (subject_version << 32) | (expert_version & 0xFFFFFFFF)


def unpack_auth_version(packed: int) -> tuple[int, int]:
    return packed >> 32, packed & 0xFFFFFFFF


class SessionBindingError(Exception):
    def __init__(self, message: str, *, status_code: int = 403) -> None:
        super().__init__(message)
        self.status_code = status_code


class SessionBindingService:
    def __init__(
        self,
        store: AuthzStore,
        authz: AuthzService,
        epoch: AuthEpochService | None = None,
    ) -> None:
        self._store = store
        self._authz = authz
        self._epoch = epoch

    def create_binding(
        self,
        principal: Principal,
        expert_id: str,
        agent_id: str,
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
            runtime_ref=None,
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
            self._store.update_session_status(session_id, SessionBindingStatus.REVOKED)
            raise SessionBindingError(str(exc), status_code=403) from exc
        sub_v, exp_v = unpack_auth_version(binding.auth_version)
        if self._epoch is not None and self._epoch._redis is not None:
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
