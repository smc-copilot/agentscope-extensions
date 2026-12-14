"""Governance account provisioning. Passwords never appear in responses."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from agentscope_extensions.auth.deps import require_admin_actor
from agentscope_extensions.auth.principal import Principal, Role
from agentscope_extensions.authz.members import MemberError, MemberService

router = APIRouter(prefix="/api/v1/governance-accounts", tags=["governance-accounts"])

_HIDDEN = frozenset({"password", "password_hash", "salt", "token"})


def get_members(request: Request) -> MemberService:
    service = getattr(request.app.state, "member_service", None)
    if service is None:
        raise RuntimeError("member_service is not configured")
    return service


def _map(exc: MemberError) -> HTTPException:
    detail: dict[str, str] = {"message": str(exc)}
    if exc.error_code:
        detail["error_code"] = exc.error_code
    return HTTPException(status_code=exc.status_code, detail=detail)


def _public(view: dict) -> dict:
    return {key: value for key, value in view.items() if key not in _HIDDEN}


def require_platform_admin(
    principal: Annotated[Principal, Depends(require_admin_actor)],
) -> Principal:
    if Role.PLATFORM_ADMIN not in principal.roles:
        raise HTTPException(status_code=403, detail="platform admin required")
    return principal


class AccountCreateBody(BaseModel):
    username: str
    display_name: str
    password: str
    password_confirm: str
    roles: list[str] = Field(default_factory=lambda: ["expert_developer"])
    expert_ids: list[str] = Field(default_factory=list)
    reason: str = ""


class PasswordResetBody(BaseModel):
    password: str
    password_confirm: str
    reason: str = ""


@router.get("")
def list_accounts(
    principal: Annotated[Principal, Depends(require_platform_admin)],
    members: Annotated[MemberService, Depends(get_members)],
    q: Annotated[str | None, Query()] = None,
    role: Annotated[str | None, Query()] = None,
    status: Annotated[str | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    del principal
    items, total = members.list_members(
        q=q,
        role=role,
        status=status,
        mapping_status=None,
        page=page,
        page_size=page_size,
        identity_source="governance",
    )
    return {
        "items": [_public(item) for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("", status_code=201)
def create_account(
    body: AccountCreateBody,
    principal: Annotated[Principal, Depends(require_platform_admin)],
    members: Annotated[MemberService, Depends(get_members)],
) -> dict:
    try:
        view = members.create_governance_account(
            actor=principal,
            username=body.username,
            display_name=body.display_name,
            password=body.password,
            password_confirm=body.password_confirm,
            roles=body.roles,
            expert_ids=body.expert_ids,
            reason=body.reason,
        )
    except MemberError as exc:
        raise _map(exc) from exc
    return _public(view)


@router.post("/{member_id}/reset-password")
def reset_password(
    member_id: str,
    body: PasswordResetBody,
    principal: Annotated[Principal, Depends(require_platform_admin)],
    members: Annotated[MemberService, Depends(get_members)],
) -> dict:
    try:
        view = members.reset_password(
            member_id,
            actor=principal,
            password=body.password,
            password_confirm=body.password_confirm,
            reason=body.reason,
        )
    except MemberError as exc:
        raise _map(exc) from exc
    return _public(view)
