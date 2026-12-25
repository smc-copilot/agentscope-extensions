"""Expert governance overview.

Separate prefix from ``/api/v1/experts`` so the first-screen summary never
collides with the ``{expert_id}`` detail route.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from agentscope_extensions.auth.deps import require_governance_manager
from agentscope_extensions.auth.principal import Principal
from agentscope_extensions.authz.decision import principal_for_employee
from agentscope_extensions.authz.models import AuthDecision, Permission, SubjectType
from agentscope_extensions.authz.service import AuthzService
from agentscope_extensions.experts.governance import (
    DEFAULT_PAGE_SIZE,
    GovernanceFilters,
    GovernanceService,
)
from agentscope_extensions.experts.models import (
    ExpertStatus,
    GovernanceOverview,
    RelationState,
)

router = APIRouter(prefix="/api/v1/expert-governance", tags=["expert-governance"])


def get_service(request: Request) -> GovernanceService:
    service = getattr(request.app.state, "governance_service", None)
    if service is None:
        raise RuntimeError("governance_service is not configured")
    return service


def get_authz(request: Request) -> AuthzService:
    service = getattr(request.app.state, "authz_service", None)
    if service is None:
        raise RuntimeError("authz_service is not configured")
    return service


class SubjectCandidate(BaseModel):
    subject_type: str
    subject_id: str
    display_name: str | None = None
    status: str | None = None
    selectable: bool
    dept_id: str | None = None
    member_status: str | None = None
    mapping_status: str | None = None
    already_member: bool = False


class SubjectPage(BaseModel):
    expert_id: str | None = None
    items: list[SubjectCandidate] = Field(default_factory=list)
    page: int
    page_size: int
    total: int


class EffectivePermission(BaseModel):
    permission: str
    result: str
    sources: list[str] = Field(default_factory=list)
    valid_until: datetime | None = None
    reason: str | None = None


class EffectiveAccessView(BaseModel):
    expert_id: str
    employee_id: str
    discover: EffectivePermission
    invoke: EffectivePermission


@router.get("/overview", response_model=GovernanceOverview)
def overview(
    principal: Annotated[Principal, Depends(require_governance_manager)],
    service: Annotated[GovernanceService, Depends(get_service)],
    q: Annotated[str | None, Query()] = None,
    category_id: Annotated[str | None, Query()] = None,
    folder_id: Annotated[str | None, Query()] = None,
    tag_id: Annotated[str | None, Query()] = None,
    owner_id: Annotated[str | None, Query()] = None,
    status: Annotated[ExpertStatus | None, Query()] = None,
    relation: Annotated[RelationState | None, Query()] = None,
    include_archived: Annotated[bool, Query()] = False,
    has_workbench_draft: Annotated[bool | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1)] = DEFAULT_PAGE_SIZE,
) -> GovernanceOverview:
    return service.overview(
        principal,
        GovernanceFilters(
            q=q,
            category_id=category_id,
            folder_id=folder_id,
            tag_id=tag_id,
            owner_id=owner_id,
            status=status,
            relation=relation,
            include_archived=include_archived,
            has_workbench_draft=has_workbench_draft,
            page=page,
            page_size=page_size,
        ),
    )


def _effect(authz: AuthzService, decision: AuthDecision) -> EffectivePermission:
    untils: list[datetime] = []
    for source in decision.sources:
        grant = authz.store.get_grant(source)
        if grant is not None and grant.valid_until is not None:
            untils.append(grant.valid_until)
    return EffectivePermission(
        permission=decision.permission.value,
        result=decision.result.value,
        sources=list(decision.sources),
        valid_until=min(untils) if untils else None,
        reason=decision.reasons[0] if decision.reasons else None,
    )


@router.get(
    "/subjects",
    response_model=SubjectPage,
    responses={503: {"description": "Directory has no rows"}},
)
def search_subjects(
    request: Request,
    principal: Annotated[Principal, Depends(require_governance_manager)],
    authz: Annotated[AuthzService, Depends(get_authz)],
    expert_id: Annotated[str | None, Query()] = None,
    subject_type: Annotated[SubjectType | None, Query()] = None,
    q: Annotated[str | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    purpose: Annotated[str | None, Query()] = None,
) -> SubjectPage:
    del principal
    if authz.store.directory_row_count() == 0:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "message": "employee directory is unavailable",
                "error_code": "DIRECTORY_UNAVAILABLE",
            },
        )
    kind = SubjectType.EMPLOYEE if purpose == "provision" else subject_type
    items, total = authz.store.search_subjects(
        subject_type=kind,
        q=q,
        page=page,
        page_size=page_size,
    )
    members = getattr(request.app.state, "member_service", None)
    if members is not None:
        for item in items:
            if item.get("subject_type") != "employee":
                continue
            view = members.lookup(str(item["subject_id"]))
            item["already_member"] = view is not None
            item["member_status"] = None if view is None else view["status"]
            item["mapping_status"] = None if view is None else view["mapping_status"]
    return SubjectPage(
        expert_id=expert_id,
        items=[SubjectCandidate.model_validate(item) for item in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get(
    "/experts/{expert_id}/effective-access",
    response_model=EffectiveAccessView,
)
def effective_access(
    expert_id: str,
    principal: Annotated[Principal, Depends(require_governance_manager)],
    authz: Annotated[AuthzService, Depends(get_authz)],
    employee_id: Annotated[str, Query(min_length=1)],
) -> EffectiveAccessView:
    del principal
    subject = principal_for_employee(authz.store, employee_id)
    discover = authz.decision.decide(subject, expert_id, Permission.DISCOVER)
    invoke = authz.decision.decide(subject, expert_id, Permission.INVOKE)
    return EffectiveAccessView(
        expert_id=expert_id,
        employee_id=employee_id,
        discover=_effect(authz, discover),
        invoke=_effect(authz, invoke),
    )
