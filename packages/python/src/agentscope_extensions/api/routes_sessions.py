"""Session binding HTTP API (Phase 2)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from agentscope_extensions.auth.deps import (
    require_admin_actor,
    require_runtime_employee,
)
from agentscope_extensions.auth.principal import Principal
from agentscope_extensions.authz.models import SessionBinding, WorkspaceBinding
from agentscope_extensions.sessions.binding import (
    SessionBindingError,
    SessionBindingService,
)

router = APIRouter(prefix="/api/v1", tags=["sessions"])


def get_session_service(request: Request) -> SessionBindingService:
    service = getattr(request.app.state, "session_binding_service", None)
    if service is None:
        raise RuntimeError("session_binding_service is not configured")
    return service


def _map_binding_error(exc: SessionBindingError) -> HTTPException:
    if exc.error_code:
        return HTTPException(
            status_code=exc.status_code,
            detail={"message": str(exc), "error_code": exc.error_code},
        )
    return HTTPException(status_code=exc.status_code, detail=str(exc))


class CreateBindingBody(BaseModel):
    expert_id: str
    agent_id: str


@router.post("/sessions/bindings", response_model=SessionBinding, status_code=201)
def create_session_binding(
    body: CreateBindingBody,
    principal: Annotated[Principal, Depends(require_runtime_employee)],
    sessions: Annotated[SessionBindingService, Depends(get_session_service)],
) -> SessionBinding:
    try:
        return sessions.create_binding(principal, body.expert_id, body.agent_id)
    except SessionBindingError as exc:
        raise _map_binding_error(exc) from exc


@router.post("/sessions/{session_id}/authorize", response_model=SessionBinding)
def authorize_session(
    session_id: str,
    principal: Annotated[Principal, Depends(require_runtime_employee)],
    sessions: Annotated[SessionBindingService, Depends(get_session_service)],
) -> SessionBinding:
    try:
        return sessions.authorize_continue(principal, session_id)
    except SessionBindingError as exc:
        raise _map_binding_error(exc) from exc


@router.post("/sessions/{session_id}/revoke", response_model=SessionBinding)
def revoke_session(
    session_id: str,
    principal: Annotated[Principal, Depends(require_admin_actor)],
    sessions: Annotated[SessionBindingService, Depends(get_session_service)],
) -> SessionBinding:
    existing = sessions.get_binding(session_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="session not found")
    if existing.employee_id != principal.subject and not principal.can_manage_experts():
        raise HTTPException(status_code=403, detail="cannot revoke this session")
    binding = sessions.revoke_session(session_id)
    assert binding is not None
    return binding


@router.get("/workspaces/{workspace_id}/binding", response_model=WorkspaceBinding)
def get_workspace_binding(
    workspace_id: str,
    _principal: Annotated[Principal, Depends(require_admin_actor)],
    sessions: Annotated[SessionBindingService, Depends(get_session_service)],
) -> WorkspaceBinding:
    try:
        return sessions.get_workspace_binding(workspace_id)
    except SessionBindingError as exc:
        raise _map_binding_error(exc) from exc
