"""Runtime expert invocation HTTP API (Phase 2 PR-A)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

from agentscope_extensions.auth.deps import require_runtime_employee
from agentscope_extensions.auth.principal import Principal
from agentscope_extensions.runtime.invocation import InvocationError, InvocationService
from agentscope_extensions.runtime.models import (
    CreateInvocationBody,
    InvocationView,
    SessionMessageBody,
)

router = APIRouter(prefix="/api/v1", tags=["invocation"])


def get_invocation_service(request: Request) -> InvocationService:
    service = getattr(request.app.state, "invocation_service", None)
    if service is None:
        raise RuntimeError("invocation_service is not configured")
    return service


def _map_error(exc: InvocationError) -> HTTPException:
    detail: str | dict = str(exc)
    if exc.error_code:
        detail = {"message": str(exc), "error_code": exc.error_code}
    return HTTPException(status_code=exc.status_code, detail=detail)


@router.post("/invocations", response_model=InvocationView, status_code=201)
def create_invocation(
    body: CreateInvocationBody,
    principal: Annotated[Principal, Depends(require_runtime_employee)],
    invocations: Annotated[InvocationService, Depends(get_invocation_service)],
) -> InvocationView:
    try:
        return invocations.create_invocation(principal, body)
    except InvocationError as exc:
        raise _map_error(exc) from exc


@router.get("/invocations/{invocation_id}", response_model=InvocationView)
def get_invocation(
    invocation_id: str,
    principal: Annotated[Principal, Depends(require_runtime_employee)],
    invocations: Annotated[InvocationService, Depends(get_invocation_service)],
) -> InvocationView:
    try:
        return invocations.get_invocation(principal, invocation_id)
    except InvocationError as exc:
        raise _map_error(exc) from exc


@router.post(
    "/sessions/{session_id}/messages",
    response_model=InvocationView,
    status_code=201,
)
def post_session_message(
    session_id: str,
    body: SessionMessageBody,
    principal: Annotated[Principal, Depends(require_runtime_employee)],
    invocations: Annotated[InvocationService, Depends(get_invocation_service)],
) -> InvocationView:
    try:
        return invocations.send_session_message(principal, session_id, body)
    except InvocationError as exc:
        raise _map_error(exc) from exc
