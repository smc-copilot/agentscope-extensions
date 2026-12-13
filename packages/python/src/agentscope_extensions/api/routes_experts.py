"""Expert CRUD routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from agentscope_extensions.auth.deps import require_governance_manager
from agentscope_extensions.auth.principal import Principal
from agentscope_extensions.experts.models import (
    CreateExpertRequest,
    ExpertStatus,
    ExpertView,
    UpdateExpertRequest,
)
from agentscope_extensions.experts.service import ExpertService, ExpertServiceError

router = APIRouter(prefix="/api/v1/experts", tags=["experts"])


def get_service(request: Request) -> ExpertService:
    service = getattr(request.app.state, "expert_service", None)
    if service is None:
        raise RuntimeError("expert_service is not configured")
    return service


def _map_error(exc: ExpertServiceError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.to_detail())


@router.get("", response_model=list[ExpertView])
def list_experts(
    principal: Annotated[Principal, Depends(require_governance_manager)],
    service: Annotated[ExpertService, Depends(get_service)],
    q: Annotated[str | None, Query()] = None,
    category_id: Annotated[str | None, Query()] = None,
    folder_id: Annotated[str | None, Query()] = None,
    tag_id: Annotated[str | None, Query()] = None,
    status: Annotated[ExpertStatus | None, Query()] = None,
    include_archived: Annotated[bool, Query()] = False,
) -> list[ExpertView]:
    return service.list_experts(
        principal,
        q=q,
        category_id=category_id,
        folder_id=folder_id,
        tag_id=tag_id,
        status=status,
        include_archived=include_archived,
    )


@router.post(
    "",
    response_model=ExpertView,
    status_code=201,
    responses={
        200: {
            "model": ExpertView,
            "description": "Existing binding returned for an identical replay",
        },
    },
)
def create_expert(
    body: CreateExpertRequest,
    principal: Annotated[Principal, Depends(require_governance_manager)],
    service: Annotated[ExpertService, Depends(get_service)],
    response: Response,
) -> ExpertView:
    """First bind returns 201; replaying the same intent returns 200."""
    try:
        view, created = service.create_expert(principal, body)
    except ExpertServiceError as exc:
        raise _map_error(exc) from exc
    if not created:
        response.status_code = 200
    return view


@router.get("/{expert_id}", response_model=ExpertView)
def get_expert(
    expert_id: str,
    principal: Annotated[Principal, Depends(require_governance_manager)],
    service: Annotated[ExpertService, Depends(get_service)],
    include_archived: Annotated[bool, Query()] = False,
) -> ExpertView:
    try:
        return service.get_expert(
            principal,
            expert_id,
            include_archived=include_archived,
        )
    except ExpertServiceError as exc:
        raise _map_error(exc) from exc


@router.patch("/{expert_id}", response_model=ExpertView)
def update_expert(
    expert_id: str,
    body: UpdateExpertRequest,
    principal: Annotated[Principal, Depends(require_governance_manager)],
    service: Annotated[ExpertService, Depends(get_service)],
) -> ExpertView:
    try:
        return service.update_expert(principal, expert_id, body)
    except ExpertServiceError as exc:
        raise _map_error(exc) from exc


@router.delete("/{expert_id}", response_model=ExpertView)
def delete_expert(
    expert_id: str,
    principal: Annotated[Principal, Depends(require_governance_manager)],
    service: Annotated[ExpertService, Depends(get_service)],
) -> ExpertView:
    """Soft-delete: archive expert and set deleted_at (no hard DELETE)."""
    try:
        return service.delete_expert(principal, expert_id)
    except ExpertServiceError as exc:
        raise _map_error(exc) from exc
