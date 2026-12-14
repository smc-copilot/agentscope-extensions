"""Expert invocation orchestration against AgentScope native runtime."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections.abc import Callable
from typing import Any
from uuid import uuid4

from agentscope_extensions.adapters.agentscope.client import (
    AgentScopeClient,
    AgentScopeError,
)
from agentscope_extensions.auth.native_user_map import (
    EmployeeNativeMappingMissing,
    forwarded_native_user_id,
    resolve_native_user_id,
)
from agentscope_extensions.auth.principal import Principal
from agentscope_extensions.authz.models import Permission, SessionBinding
from agentscope_extensions.authz.service import AuthzError, AuthzService
from agentscope_extensions.authz.store import AuthzStore
from agentscope_extensions.config import Settings
from agentscope_extensions.experts.models import Expert, ExpertStatus
from agentscope_extensions.experts.store import ExpertStore
from agentscope_extensions.runtime.models import (
    CreateInvocationBody,
    InvocationRecord,
    InvocationStatus,
    InvocationView,
    SessionMessageBody,
)
from agentscope_extensions.runtime.store import InvocationStore
from agentscope_extensions.sessions.binding import (
    SessionBindingError,
    SessionBindingService,
    pack_auth_version,
)

logger = logging.getLogger(__name__)

AssemblyHook = Callable[
    [Principal, Expert, SessionBinding],
    str,
]


def _input_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _default_assembly_hook(
    _principal: Principal,
    _expert: Expert,
    _binding: SessionBinding,
) -> str:
    return "READY"


class InvocationError(Exception):
    def __init__(
        self,
        message: str,
        *,
        status_code: int = 400,
        error_code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code


class InvocationService:
    def __init__(
        self,
        store: InvocationStore,
        authz: AuthzService,
        sessions: SessionBindingService,
        experts: ExpertStore,
        agentscope: AgentScopeClient,
        authz_store: AuthzStore,
        *,
        assembly_hook: AssemblyHook | None = None,
        default_wait_timeout: float = 120.0,
        settings: Settings | None = None,
        members: object | None = None,
    ) -> None:
        self._store = store
        self._authz = authz
        self._sessions = sessions
        self._experts = experts
        self._agentscope = agentscope
        self._authz_store = authz_store
        self._assembly_hook = assembly_hook or _default_assembly_hook
        self._default_wait_timeout = default_wait_timeout
        self._settings = settings
        self._members = members

    def get_invocation(
        self,
        principal: Principal,
        invocation_id: str,
    ) -> InvocationView:
        record = self._store.get(invocation_id)
        if record is None:
            raise InvocationError("invocation not found", status_code=404)
        if record.employee_id != principal.subject:
            raise InvocationError("invocation not found", status_code=404)
        if record.status == InvocationStatus.STARTED:
            if not record.message_id or not record.native_session_id:
                record.status = InvocationStatus.FAILED
                record.error_code = "INDETERMINATE_INVOCATION"
                record.result_summary = json.dumps(
                    {"reason": "missing native correlation"}
                )
                record = self._store.update(record)
            else:
                try:
                    view = self._finish_invocation(
                        principal, record, 0.2, asynchronous=True
                    )
                    if view.status != InvocationStatus.COMPLETED:
                        return view
                    record = self._store.get(invocation_id) or record
                except InvocationError as exc:
                    if exc.status_code == 403:
                        raise
                    record = self._store.get(invocation_id) or record
        if record.status == InvocationStatus.COMPLETED:
            self._require_member(principal)
            try:
                self._authz.ensure_can(principal, record.expert_id, Permission.INVOKE)
            except AuthzError as exc:
                raise InvocationError(
                    str(exc),
                    status_code=403,
                    error_code="AUTH_REVOKED",
                ) from exc
        return InvocationView.from_record(record)

    def create_invocation(
        self,
        principal: Principal,
        body: CreateInvocationBody,
    ) -> InvocationView:
        request_id = body.request_id or str(uuid4())
        digest = _input_digest(body.input)
        existing = self._store.get_by_request_id(request_id)
        if existing is not None:
            return self._replay_invocation(
                principal,
                existing,
                digest=digest,
                session_id=existing.session_id,
            )

        expert = self._require_active_expert(body.expert_id)
        self._ensure_invoke(principal, body.expert_id)
        agent_id = expert.agent_id
        native_user_id = self._native_user(principal)
        sub_v, exp_v = self._authz_store.get_versions(
            principal.subject,
            body.expert_id,
        )
        auth_version = pack_auth_version(sub_v, exp_v)

        binding, native_session_id = self._resolve_session(
            principal,
            expert_id=body.expert_id,
            agent_id=agent_id,
            session_id=body.session_id,
            native_user_id=native_user_id,
        )

        record = InvocationRecord.new(
            request_id=request_id,
            expert_id=body.expert_id,
            agent_id=agent_id,
            employee_id=principal.subject,
            native_user_id=native_user_id,
            auth_version=auth_version,
            session_id=binding.session_id,
            native_session_id=native_session_id,
            input_digest=digest,
            app_id=principal.app_id,
        )
        self._store.insert(record)

        return self._run_chat(
            principal,
            record,
            binding,
            native_session_id,
            body.input,
            wait_for_result=body.wait_for_result,
            timeout_seconds=body.timeout_seconds,
        )

    def send_session_message(
        self,
        principal: Principal,
        session_id: str,
        body: SessionMessageBody,
    ) -> InvocationView:
        try:
            binding = self._sessions.authorize_continue(principal, session_id)
        except SessionBindingError as exc:
            raise InvocationError(
                str(exc),
                status_code=exc.status_code,
                error_code=exc.error_code,
            ) from exc

        self._require_active_expert(binding.expert_id)
        native_user_id = self._native_user(principal)
        digest = _input_digest(body.input)
        if body.request_id:
            existing = self._store.get_by_request_id(body.request_id)
            if existing is not None:
                return self._replay_invocation(
                    principal,
                    existing,
                    digest=digest,
                    session_id=session_id,
                )
        try:
            native_session_id = self._sessions.ensure_native_session(
                binding,
                native_user_id,
                self._agentscope,
            )
        except SessionBindingError as exc:
            raise InvocationError(
                str(exc),
                status_code=exc.status_code,
                error_code=exc.error_code,
            ) from exc

        request_id = body.request_id or str(uuid4())
        sub_v, exp_v = self._authz_store.get_versions(
            principal.subject,
            binding.expert_id,
        )
        record = InvocationRecord.new(
            request_id=request_id,
            expert_id=binding.expert_id,
            agent_id=binding.agent_id,
            employee_id=principal.subject,
            native_user_id=native_user_id,
            auth_version=pack_auth_version(sub_v, exp_v),
            session_id=binding.session_id,
            native_session_id=native_session_id,
            input_digest=digest,
            app_id=principal.app_id,
        )
        self._store.insert(record)

        return self._run_chat(
            principal,
            record,
            binding,
            native_session_id,
            body.input,
            wait_for_result=body.wait_for_result,
            timeout_seconds=body.timeout_seconds,
        )

    def _replay_invocation(
        self,
        principal: Principal,
        existing: InvocationRecord,
        *,
        digest: str,
        session_id: str | None,
    ) -> InvocationView:
        if existing.employee_id != principal.subject:
            raise InvocationError("request_id conflict", status_code=409)
        if session_id is not None and existing.session_id not in (None, session_id):
            raise InvocationError(
                "request_id conflict",
                status_code=409,
                error_code="IDEMPOTENCY_CONFLICT",
            )
        if existing.input_digest and existing.input_digest != digest:
            raise InvocationError(
                "request_id reused with a different input",
                status_code=409,
                error_code="IDEMPOTENCY_CONFLICT",
            )
        self._require_active_expert(existing.expert_id)
        self._ensure_invoke(principal, existing.expert_id)
        if existing.status == InvocationStatus.COMPLETED:
            return self.get_invocation(principal, existing.invocation_id)
        return InvocationView.from_record(existing)

    def _require_active_expert(self, expert_id: str) -> Expert:
        expert = self._experts.get_expert(expert_id, include_archived=True)
        if expert is None:
            raise InvocationError("expert not found", status_code=404)
        if expert.status != ExpertStatus.ACTIVE:
            raise InvocationError(
                "expert is not active",
                status_code=403,
                error_code="EXPERT_NOT_ACTIVE",
            )
        if expert.deleted_at is not None:
            raise InvocationError("expert not found", status_code=404)
        return expert

    def _ensure_invoke(self, principal: Principal, expert_id: str) -> None:
        self._require_member(principal)
        try:
            self._authz.ensure_can(principal, expert_id, Permission.INVOKE)
        except AuthzError as exc:
            raise InvocationError(
                str(exc),
                status_code=exc.status_code or 403,
                error_code=exc.error_code or "AUTH_REVOKED",
            ) from exc

    def _require_member(self, principal: Principal) -> None:
        if self._settings is None or self._settings.member_gate != "on":
            return
        lookup = getattr(self._members, "lookup", None)
        if not callable(lookup):
            return
        view = lookup(principal.subject)
        if view is None:
            raise InvocationError(
                "platform membership is required",
                status_code=403,
                error_code="MEMBER_REQUIRED",
            )
        if view["status"] != "active":
            raise InvocationError(
                "platform member is suspended",
                status_code=403,
                error_code="MEMBER_SUSPENDED",
            )
        if view["mapping_status"] == "conflict":
            raise InvocationError(
                "native user mapping conflicts",
                status_code=409,
                error_code="NATIVE_MAPPING_CONFLICT",
            )

    def _native_user(self, principal: Principal) -> str:
        try:
            return resolve_native_user_id(
                principal.subject,
                self._authz_store,
                settings=self._settings,
                forwarded_native_user_id=forwarded_native_user_id(principal),
            )
        except EmployeeNativeMappingMissing as exc:
            raise InvocationError(
                str(exc),
                status_code=403,
                error_code=EmployeeNativeMappingMissing.error_code,
            ) from exc

    def _resolve_session(
        self,
        principal: Principal,
        *,
        expert_id: str,
        agent_id: str,
        session_id: str | None,
        native_user_id: str,
    ) -> tuple[SessionBinding, str]:
        if session_id:
            try:
                binding = self._sessions.authorize_continue(principal, session_id)
            except SessionBindingError as exc:
                raise InvocationError(
                    str(exc),
                    status_code=exc.status_code,
                    error_code=exc.error_code,
                ) from exc
            if binding.expert_id != expert_id:
                raise InvocationError(
                    "session expert mismatch",
                    status_code=400,
                )
            try:
                native_session_id = self._sessions.ensure_native_session(
                    binding,
                    native_user_id,
                    self._agentscope,
                )
            except SessionBindingError as exc:
                raise InvocationError(
                    str(exc),
                    status_code=exc.status_code,
                    error_code=exc.error_code,
                ) from exc
            return binding, native_session_id

        try:
            binding = self._sessions.create_binding(
                principal,
                expert_id,
                agent_id,
                agentscope_client=self._agentscope,
                native_user_id=native_user_id,
            )
        except SessionBindingError as exc:
            raise InvocationError(
                str(exc),
                status_code=exc.status_code,
                error_code=exc.error_code,
            ) from exc

        if not binding.workspace_id:
            raise InvocationError("session binding missing workspace", status_code=500)
        ws = self._sessions.get_workspace_binding(binding.workspace_id)
        if not ws.runtime_ref:
            raise InvocationError(
                "native session not provisioned",
                status_code=500,
            )
        return binding, ws.runtime_ref

    def _run_chat(
        self,
        principal: Principal,
        record: InvocationRecord,
        binding: SessionBinding,
        native_session_id: str,
        input_text: str,
        *,
        wait_for_result: bool,
        timeout_seconds: float,
    ) -> InvocationView:
        expert = self._experts.get_expert(record.expert_id)
        assert expert is not None

        record.status = InvocationStatus.ASSEMBLING
        self._store.update(record)

        try:
            assembly_state = self._assembly_hook(principal, expert, binding)
        except InvocationError as exc:
            record.status = InvocationStatus.FAILED
            record.error_code = exc.error_code or "ASSEMBLY_FAILED"
            record.result_summary = json.dumps({"assembly_error": str(exc)})
            self._store.update(record)
            raise
        if assembly_state == "FAILED":
            record.status = InvocationStatus.FAILED
            record.error_code = "ASSEMBLY_FAILED"
            record.result_summary = json.dumps({"assembly": assembly_state})
            self._store.update(record)
            raise InvocationError(
                "resource assembly failed",
                status_code=503,
                error_code="ASSEMBLY_FAILED",
            )
        if assembly_state not in ("READY", "DEGRADED"):
            record.status = InvocationStatus.FAILED
            record.error_code = "ASSEMBLY_NOT_READY"
            record.result_summary = json.dumps({"assembly": assembly_state})
            self._store.update(record)
            raise InvocationError(
                f"assembly not ready: {assembly_state}",
                status_code=503,
                error_code="ASSEMBLY_NOT_READY",
            )

        message_id, chat_response = self._send_chat(
            record.native_user_id,
            record.agent_id,
            native_session_id,
            input_text,
        )
        record.message_id = message_id
        record.status = InvocationStatus.STARTED
        record.result_summary = json.dumps({"chat": chat_response})
        self._store.update(record)

        if not wait_for_result:
            return InvocationView.from_record(record)

        return self._finish_invocation(
            principal,
            record,
            timeout_seconds or self._default_wait_timeout,
            asynchronous=False,
        )

    def _finish_invocation(
        self,
        principal: Principal,
        record: InvocationRecord,
        timeout: float,
        *,
        asynchronous: bool,
        _probe_wait: bool = True,
    ) -> InvocationView:
        assert record.native_session_id and record.message_id
        deadline = time.monotonic() + timeout
        try:
            self._authz.ensure_can(principal, record.expert_id, Permission.INVOKE)
            result = self._agentscope.wait_input_result(
                record.native_user_id,
                record.native_session_id,
                record.message_id,
                agent_id=record.agent_id,
                # Reserve a small part of the deadline for a status probe.
                timeout_seconds=(
                    max(timeout / 2, timeout - 0.1) if _probe_wait else timeout
                ),
                poll_interval=min(0.05, timeout / 2) if asynchronous else 1.0,
            )
            self._authz.ensure_can(principal, record.expert_id, Permission.INVOKE)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AgentScopeError(
                    "reply lookup timed out", error_code="AGENTSCOPE_TIMEOUT"
                )
            reply_text = self._load_reply_text(
                record, record.native_session_id, result, timeout_seconds=remaining
            )
            self._authz.ensure_can(principal, record.expert_id, Permission.INVOKE)
        except AuthzError as exc:
            self._mark_delivery_blocked(record, record.native_session_id)
            raise InvocationError(
                str(exc), status_code=403, error_code="AUTH_REVOKED"
            ) from exc
        except AgentScopeError as exc:
            if exc.error_code == "AGENTSCOPE_TIMEOUT" and _probe_wait:
                session_wait = None
                remaining = deadline - time.monotonic()
                if remaining > 0:
                    try:
                        status = self._agentscope.get_session_status(
                            record.native_user_id,
                            record.native_session_id,
                            agent_id=record.agent_id,
                            timeout_seconds=remaining,
                        )
                        if isinstance(status, dict) and status.get("status") in (
                            "awaiting_permission",
                            "awaiting_external_result",
                        ):
                            session_wait = status["status"]
                    except AgentScopeError:
                        # A failed status probe must not invent a terminal state.
                        pass
                try:
                    self._authz.ensure_can(
                        principal, record.expert_id, Permission.INVOKE
                    )
                except AuthzError as revoked:
                    self._mark_delivery_blocked(record, record.native_session_id)
                    raise InvocationError(
                        str(revoked), status_code=403, error_code="AUTH_REVOKED"
                    ) from revoked
                if asynchronous or session_wait:
                    latest = self._store.get(record.invocation_id) or record
                    view = InvocationView.from_record(latest)
                    if view.status == InvocationStatus.STARTED:
                        # Both hints are transient; neither ends the invocation.
                        # A session wait is not proof about this particular input.
                        view.error_code = (
                            "SESSION_" + session_wait.upper()
                            if session_wait
                            else "AGENTSCOPE_TIMEOUT"
                        )
                    return view
                remaining = deadline - time.monotonic()
                if remaining > 0:
                    return self._finish_invocation(
                        principal,
                        record,
                        remaining,
                        asynchronous=False,
                        _probe_wait=False,
                    )
            if exc.error_code == "AGENTSCOPE_TIMEOUT":
                try:
                    self._authz.ensure_can(
                        principal, record.expert_id, Permission.INVOKE
                    )
                except AuthzError as revoked:
                    self._mark_delivery_blocked(record, record.native_session_id)
                    raise InvocationError(
                        str(revoked), status_code=403, error_code="AUTH_REVOKED"
                    ) from revoked
                latest = self._store.get(record.invocation_id) or record
                view = InvocationView.from_record(latest)
                if view.status == InvocationStatus.STARTED:
                    view.error_code = "AGENTSCOPE_TIMEOUT"
                return view
            record.status = InvocationStatus.FAILED
            record.error_code = exc.error_code or "AGENTSCOPE_ERROR"
            record.result_summary = json.dumps(
                {"error": str(exc), "error_code": record.error_code}
            )
            record = self._store.update(record)
            if asynchronous:
                return InvocationView.from_record(record)
            raise InvocationError(
                str(exc),
                status_code=exc.status_code or 502,
                error_code=record.error_code,
            ) from exc

        record.status = InvocationStatus.COMPLETED
        record.result_summary = json.dumps(
            {
                "result": result,
                "reply_id": result.get("reply_id"),
                "reply_text": reply_text,
            }
        )
        record = self._store.update(record)
        return InvocationView.from_record(record)

    def _load_reply_text(
        self,
        record: InvocationRecord,
        native_session_id: str,
        result: dict[str, Any],
        *,
        timeout_seconds: float | None = None,
    ) -> str:
        state = str(result.get("state") or "").lower()
        reply_id = result.get("reply_id")
        if state != "finished" or not reply_id:
            raise AgentScopeError(
                "input result is not a successful finished reply",
                status_code=502,
                error_code="AGENTSCOPE_UNAVAILABLE",
            )
        message = self._agentscope.get_session_message(
            record.native_user_id,
            native_session_id,
            str(reply_id),
            agent_id=record.agent_id,
            **(
                {"timeout_seconds": timeout_seconds}
                if timeout_seconds is not None
                else {}
            ),
        )
        role = str(message.get("role") or "").lower()
        if role != "assistant":
            raise AgentScopeError(
                f"reply message has unexpected role={role}",
                status_code=502,
                error_code="AGENTSCOPE_UNAVAILABLE",
            )
        reason = message.get("finished_reason")
        if reason != "completed":
            raise AgentScopeError(
                f"reply finished_reason is not completed: {reason!r}",
                status_code=502,
                error_code="AGENTSCOPE_REPLY_"
                + (str(reason).upper() if reason else "REASON_MISSING"),
            )
        text = AgentScopeClient.extract_message_text(message)
        if not text:
            raise AgentScopeError(
                "reply message has empty text",
                status_code=502,
                error_code="AGENTSCOPE_UNAVAILABLE",
            )
        return text

    def _send_chat(
        self,
        native_user_id: str,
        agent_id: str,
        native_session_id: str,
        input_text: str,
    ) -> tuple[str, dict[str, Any]]:
        # Always poll with the input Msg.id; keep queue/reply ids in summary only.
        message_id = uuid4().hex
        chat_response = self._agentscope.send_chat(
            native_user_id,
            agent_id,
            native_session_id,
            input_text,
            message_id=message_id,
        )
        return message_id, chat_response

    def _mark_delivery_blocked(
        self,
        record: InvocationRecord,
        native_session_id: str,
    ) -> None:
        stop_status = "delivery_blocked"
        try:
            self._agentscope.interrupt_session(
                record.native_user_id,
                native_session_id,
                agent_id=record.agent_id,
            )
        except AgentScopeError:
            logger.warning(
                "interrupt after auth revoke failed for session %s",
                native_session_id,
                exc_info=True,
            )
        else:
            stop_status = "native_interrupted"
        record.status = InvocationStatus.REVOKED
        record.error_code = "AUTH_REVOKED"
        record.result_summary = json.dumps(
            {"stop_status": stop_status, "reason": "AUTH_REVOKED"}
        )
        self._store.update(record)

    def _revoke_runtime(
        self,
        record: InvocationRecord,
        native_session_id: str,
    ) -> None:
        self._mark_delivery_blocked(record, native_session_id)
