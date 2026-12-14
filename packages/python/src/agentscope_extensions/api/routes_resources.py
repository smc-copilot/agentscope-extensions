"""Resource plan and assembly admin API (Phase 3)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from agentscope_extensions.adapters.agentscope.client import AgentScopeError
from agentscope_extensions.auth.deps import require_admin_actor
from agentscope_extensions.auth.principal import Principal
from agentscope_extensions.resources.assembly_service import AssemblyService
from agentscope_extensions.resources.models import (
    DraftPlanBody,
    PlanRevisionView,
    ResourcePlanView,
    SessionAssemblyView,
    ValidatePlanResult,
)
from agentscope_extensions.resources.plan_service import PlanService, PlanServiceError

router = APIRouter(tags=["resources"])


def get_plan_service(request: Request) -> PlanService:
    service = getattr(request.app.state, "plan_service", None)
    if service is None:
        raise RuntimeError("plan_service is not configured")
    return service


def get_assembly_service(request: Request) -> AssemblyService:
    service = getattr(request.app.state, "assembly_service", None)
    if service is None:
        raise RuntimeError("assembly_service is not configured")
    return service


def _map_plan_error(exc: PlanServiceError) -> HTTPException:
    detail: dict[str, Any] = {
        "message": str(exc),
    }
    if exc.error_code:
        detail["error_code"] = exc.error_code
    return HTTPException(status_code=exc.status_code, detail=detail)


class ActivateBody(BaseModel):
    plan_digest: str = Field(min_length=8)


@router.get("/api/v1/experts/{expert_id}/resources")
def get_expert_resources(
    expert_id: str,
    _: Annotated[Principal, Depends(require_admin_actor)],
    plans: Annotated[PlanService, Depends(get_plan_service)],
) -> ResourcePlanView:
    try:
        return plans.get_resources(expert_id)
    except PlanServiceError as exc:
        raise _map_plan_error(exc) from exc


@router.get("/api/v1/experts/{expert_id}/resources/catalog")
def resource_catalog(
    expert_id: str,
    _: Annotated[Principal, Depends(require_admin_actor)],
    plans: Annotated[PlanService, Depends(get_plan_service)],
) -> dict[str, Any]:
    try:
        return plans.catalog(expert_id)
    except PlanServiceError as exc:
        raise _map_plan_error(exc) from exc


@router.get("/api/v1/experts/{expert_id}/resources/revisions")
def list_resource_revisions(
    expert_id: str,
    _: Annotated[Principal, Depends(require_admin_actor)],
    plans: Annotated[PlanService, Depends(get_plan_service)],
) -> list[PlanRevisionView]:
    try:
        return plans.list_revisions(expert_id)
    except PlanServiceError as exc:
        raise _map_plan_error(exc) from exc


@router.post("/api/v1/experts/{expert_id}/resources/revisions/{revision}/draft")
def draft_from_revision(
    expert_id: str,
    revision: int,
    principal: Annotated[Principal, Depends(require_admin_actor)],
    plans: Annotated[PlanService, Depends(get_plan_service)],
) -> ResourcePlanView:
    try:
        return plans.draft_from_revision(
            expert_id,
            revision,
            actor_id=principal.subject,
        )
    except PlanServiceError as exc:
        raise _map_plan_error(exc) from exc


@router.put("/api/v1/experts/{expert_id}/resources/draft")
def save_draft(
    expert_id: str,
    body: DraftPlanBody,
    principal: Annotated[Principal, Depends(require_admin_actor)],
    plans: Annotated[PlanService, Depends(get_plan_service)],
) -> ResourcePlanView:
    try:
        return plans.save_draft(
            expert_id,
            body,
            actor_id=principal.subject,
        )
    except PlanServiceError as exc:
        raise _map_plan_error(exc) from exc


@router.post("/api/v1/experts/{expert_id}/resources/validate")
def validate_plan(
    expert_id: str,
    _: Annotated[Principal, Depends(require_admin_actor)],
    plans: Annotated[PlanService, Depends(get_plan_service)],
) -> ValidatePlanResult:
    try:
        return plans.validate(expert_id, draft=True)
    except PlanServiceError as exc:
        raise _map_plan_error(exc) from exc


@router.post("/api/v1/experts/{expert_id}/resources/activate")
def activate_plan(
    expert_id: str,
    body: ActivateBody,
    principal: Annotated[Principal, Depends(require_admin_actor)],
    plans: Annotated[PlanService, Depends(get_plan_service)],
) -> ResourcePlanView:
    try:
        return plans.activate(
            expert_id,
            expected_digest=body.plan_digest,
            actor_id=principal.subject,
        )
    except PlanServiceError as exc:
        raise _map_plan_error(exc) from exc


@router.get("/api/v1/experts/{expert_id}/assemblies")
def list_expert_assemblies(
    expert_id: str,
    _: Annotated[Principal, Depends(require_admin_actor)],
    assembly: Annotated[AssemblyService, Depends(get_assembly_service)],
) -> list[SessionAssemblyView]:
    return assembly.list_assemblies(expert_id)


@router.get("/api/v1/assemblies/{assembly_id}")
def get_assembly_detail(
    assembly_id: str,
    _: Annotated[Principal, Depends(require_admin_actor)],
    assembly_svc: Annotated[AssemblyService, Depends(get_assembly_service)],
) -> SessionAssemblyView:
    view = assembly_svc.get_assembly(assembly_id)
    if view is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not found")
    return view


@router.post("/api/v1/assemblies/{assembly_id}/retry")
def retry_assembly(
    assembly_id: str,
    principal: Annotated[Principal, Depends(require_admin_actor)],
    assembly_svc: Annotated[AssemblyService, Depends(get_assembly_service)],
) -> SessionAssemblyView:
    try:
        return assembly_svc.retry_assembly(assembly_id, principal)
    except AgentScopeError as exc:
        raise HTTPException(
            status_code=exc.status_code or 502,
            detail={"message": str(exc), "error_code": exc.error_code},
        ) from exc
