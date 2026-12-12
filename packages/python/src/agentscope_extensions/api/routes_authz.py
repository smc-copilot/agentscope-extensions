"""Authorization HTTP API (Phase 2)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from agentscope_extensions.auth.deps import (
    get_principal,
    require_admin_actor,
    require_approver,
    require_runtime_employee,
)
from agentscope_extensions.auth.principal import Principal
from agentscope_extensions.authz.models import (
    AuthDecision,
    DecisionResult,
    Grant,
    Permission,
    SubjectType,
    SubscriptionRequest,
    SubscriptionStatus,
)
from agentscope_extensions.authz.service import AuthzError, AuthzService
from agentscope_extensions.experts.models import ExpertStatus
from agentscope_extensions.experts.store import ExpertStore

router = APIRouter(tags=["authorization"])


def get_authz_service(request: Request) -> AuthzService:
    service = getattr(request.app.state, "authz_service", None)
    if service is None:
        raise RuntimeError("authz_service is not configured")
    return service


def get_expert_store(request: Request) -> ExpertStore:
    store = getattr(request.app.state, "expert_store", None)
    if store is None:
        raise RuntimeError("expert_store is not configured")
    return store


def _map_authz_error(exc: AuthzError) -> HTTPException:
    msg = str(exc).lower()
    if "not found" in msg:
        code = status.HTTP_404_NOT_FOUND
    elif any(
        token in msg
        for token in (
            "denied",
            "not permitted",
            "not an approver",
            "cannot cancel",
        )
    ):
        code = status.HTTP_403_FORBIDDEN
    else:
        code = status.HTTP_400_BAD_REQUEST
    detail: dict[str, Any] = {"message": str(exc)}
    if exc.decision is not None:
        detail["decision"] = exc.decision.model_dump(mode="json")
    return HTTPException(status_code=code, detail=detail)


class CreateGrantBody(BaseModel):
    subject_type: SubjectType
    subject_id: str
    permission: Permission
    reason: str | None = None
    valid_from: str | None = None
    valid_until: str | None = None


class SubscriptionCreateBody(BaseModel):
    expert_id: str
    reason: str = ""


class SubscriptionActionBody(BaseModel):
    comment: str = ""


class AuthzCheckBody(BaseModel):
    expert_id: str
    permission: Permission


class ExpertAuthzSummary(BaseModel):
    expert_id: str
    discover: AuthDecision
    invoke: AuthDecision


class ExpertCatalogEntry(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    expert_id: str
    name: str
    description: str = ""
    status: ExpertStatus
    requestable: bool
    callable_: bool = Field(serialization_alias="callable")


@router.get("/api/v1/experts/{expert_id}/grants", response_model=list[Grant])
def list_grants(
    expert_id: str,
    principal: Annotated[Principal, Depends(require_admin_actor)],
    authz: Annotated[AuthzService, Depends(get_authz_service)],
) -> list[Grant]:
    try:
        authz.ensure_can(principal, expert_id, Permission.ADMIN)
    except AuthzError as exc:
        raise _map_authz_error(exc) from exc
    return authz.store.list_grants_for_expert(expert_id)


@router.post(
    "/api/v1/experts/{expert_id}/grants",
    response_model=Grant,
    status_code=status.HTTP_201_CREATED,
)
def create_grant(
    expert_id: str,
    body: CreateGrantBody,
    principal: Annotated[Principal, Depends(require_admin_actor)],
    authz: Annotated[AuthzService, Depends(get_authz_service)],
) -> Grant:
    grant = Grant.new(
        subject_type=body.subject_type,
        subject_id=body.subject_id,
        expert_id=expert_id,
        permission=body.permission,
        created_by=principal.subject,
        reason=body.reason,
    )
    try:
        return authz.grant(principal, grant)
    except AuthzError as exc:
        raise _map_authz_error(exc) from exc


@router.delete("/api/v1/grants/{grant_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_grant(
    grant_id: str,
    principal: Annotated[Principal, Depends(require_admin_actor)],
    authz: Annotated[AuthzService, Depends(get_authz_service)],
) -> None:
    existing = authz.store.get_grant(grant_id)
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="grant not found"
        )
    try:
        authz.ensure_can(principal, existing.expert_id, Permission.ADMIN)
    except AuthzError as exc:
        raise _map_authz_error(exc) from exc
    if not authz.revoke(principal, grant_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="grant not found"
        )


@router.post(
    "/api/v1/subscription-requests",
    response_model=SubscriptionRequest,
    status_code=status.HTTP_201_CREATED,
)
def create_subscription_request(
    body: SubscriptionCreateBody,
    principal: Annotated[Principal, Depends(get_principal)],
    authz: Annotated[AuthzService, Depends(get_authz_service)],
) -> SubscriptionRequest:
    try:
        return authz.request_subscription(
            principal,
            body.expert_id,
            reason=body.reason,
        )
    except AuthzError as exc:
        raise _map_authz_error(exc) from exc


@router.get(
    "/api/v1/subscription-requests",
    response_model=list[SubscriptionRequest],
)
def list_subscription_requests(
    principal: Annotated[Principal, Depends(get_principal)],
    authz: Annotated[AuthzService, Depends(get_authz_service)],
    expert_id: Annotated[str | None, Query()] = None,
    status_filter: Annotated[
        SubscriptionStatus | None,
        Query(alias="status"),
    ] = None,
) -> list[SubscriptionRequest]:
    employee_id = None if principal.can_approve_subscriptions() else principal.subject
    return authz.store.list_subscriptions(
        employee_id=employee_id,
        expert_id=expert_id,
        status=status_filter,
    )


@router.post(
    "/api/v1/subscription-requests/{request_id}/cancel",
    response_model=SubscriptionRequest,
)
def cancel_subscription_request(
    request_id: str,
    principal: Annotated[Principal, Depends(get_principal)],
    authz: Annotated[AuthzService, Depends(get_authz_service)],
) -> SubscriptionRequest:
    try:
        return authz.cancel(principal, request_id)
    except AuthzError as exc:
        raise _map_authz_error(exc) from exc


@router.post(
    "/api/v1/subscription-requests/{request_id}/approve",
    response_model=SubscriptionRequest,
)
def approve_subscription_request(
    request_id: str,
    body: SubscriptionActionBody,
    principal: Annotated[Principal, Depends(require_approver)],
    authz: Annotated[AuthzService, Depends(get_authz_service)],
) -> SubscriptionRequest:
    try:
        return authz.approve(principal, request_id, comment=body.comment)
    except AuthzError as exc:
        raise _map_authz_error(exc) from exc


@router.post(
    "/api/v1/subscription-requests/{request_id}/reject",
    response_model=SubscriptionRequest,
)
def reject_subscription_request(
    request_id: str,
    body: SubscriptionActionBody,
    principal: Annotated[Principal, Depends(require_approver)],
    authz: Annotated[AuthzService, Depends(get_authz_service)],
) -> SubscriptionRequest:
    try:
        return authz.reject(principal, request_id, comment=body.comment)
    except AuthzError as exc:
        raise _map_authz_error(exc) from exc


@router.get(
    "/api/v1/authz/experts/{expert_id}",
    response_model=ExpertAuthzSummary,
)
def expert_authz_summary(
    expert_id: str,
    principal: Annotated[Principal, Depends(require_runtime_employee)],
    authz: Annotated[AuthzService, Depends(get_authz_service)],
) -> ExpertAuthzSummary:
    decision = authz.decision
    return ExpertAuthzSummary(
        expert_id=expert_id,
        discover=decision.decide(principal, expert_id, Permission.DISCOVER),
        invoke=decision.decide(principal, expert_id, Permission.INVOKE),
    )


@router.post("/api/v1/authz/check", response_model=AuthDecision)
def authz_check(
    body: AuthzCheckBody,
    principal: Annotated[Principal, Depends(require_runtime_employee)],
    authz: Annotated[AuthzService, Depends(get_authz_service)],
) -> AuthDecision:
    return authz.decision.decide(principal, body.expert_id, body.permission)


@router.get("/api/v1/experts/catalog", response_model=list[ExpertCatalogEntry])
def expert_catalog(
    principal: Annotated[Principal, Depends(get_principal)],
    authz: Annotated[AuthzService, Depends(get_authz_service)],
    store: Annotated[ExpertStore, Depends(get_expert_store)],
) -> list[ExpertCatalogEntry]:
    experts = store.list_experts(status=ExpertStatus.ACTIVE)
    expert_ids = [e.expert_id for e in experts]
    visible_ids = set(
        authz.catalog_entries_for_employee(principal, expert_ids),
    )
    pending = {
        (s.employee_id, s.expert_id)
        for s in authz.store.list_subscriptions(
            employee_id=principal.subject,
            status=SubscriptionStatus.PENDING,
        )
    }
    entries: list[ExpertCatalogEntry] = []
    for expert in experts:
        if expert.expert_id not in visible_ids:
            continue
        invoke = authz.decision.decide(
            principal,
            expert.expert_id,
            Permission.INVOKE,
        )
        callable_flag = invoke.result == DecisionResult.ALLOW
        requestable = (
            not callable_flag
            and (
                principal.subject,
                expert.expert_id,
            )
            not in pending
        )
        entries.append(
            ExpertCatalogEntry(
                expert_id=expert.expert_id,
                name=expert.name,
                description=expert.description,
                status=expert.status,
                requestable=requestable,
                callable_=callable_flag,
            ),
        )
    return entries
