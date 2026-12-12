"""Runtime authorization checkpoints (unit-testable hooks)."""

from __future__ import annotations

from agentscope_extensions.auth.principal import Principal
from agentscope_extensions.authz.service import AuthzService
from agentscope_extensions.sessions.binding import SessionBindingService


class RuntimeAuthChecker:
    """Invokes session continuation checks before protected runtime steps."""

    def __init__(
        self,
        sessions: SessionBindingService,
        authz: AuthzService,
    ) -> None:
        self._sessions = sessions
        self._authz = authz

    def _authorize_session(self, principal: Principal, session_id: str) -> None:
        self._sessions.authorize_continue(principal, session_id)

    def before_start(self, principal: Principal, session_id: str) -> None:
        self._authorize_session(principal, session_id)

    def before_tool(self, principal: Principal, session_id: str) -> None:
        self._authorize_session(principal, session_id)

    def before_sse_event(self, principal: Principal, session_id: str) -> None:
        self._authorize_session(principal, session_id)

    def before_hitl_resume(self, principal: Principal, session_id: str) -> None:
        self._authorize_session(principal, session_id)

    def before_retry(self, principal: Principal, session_id: str) -> None:
        self._authorize_session(principal, session_id)

    def before_recovery(self, principal: Principal, session_id: str) -> None:
        self._authorize_session(principal, session_id)
