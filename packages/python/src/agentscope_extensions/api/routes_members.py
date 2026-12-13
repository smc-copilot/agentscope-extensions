"""Platform member HTTP API (PRD-02A)."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel

from agentscope_extensions.auth.deps import require_admin_actor
from agentscope_extensions.auth.principal import Principal, Role
from agentscope_extensions.authz.members import MemberError, MemberService

router = APIRouter(prefix="/api/v1/platform-members", tags=["platform-members"])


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


def require_platform_admin(
    principal: Annotated[Principal, Depends(require_admin_actor)],
) -> Principal:
    if Role.PLATFORM_ADMIN not in principal.roles:
        raise HTTPException(status_code=403, detail="platform admin required")
    return principal


class MemberWriteBody(BaseModel):
    external_subject: str | None = None
    roles: list[str] | None = None
    expert_ids: list[str] | None = None
    status: Literal["active", "suspended"] | None = None
    expected_version: int | None = None
    reason: str = ""


@router.get("")
def list_members(
    principal: Annotated[Principal, Depends(require_platform_admin)],
    members: Annotated[MemberService, Depends(get_members)],
    q: Annotated[str | None, Query()] = None,
    role: Annotated[str | None, Query()] = None,
    status: Annotated[str | None, Query()] = None,
    mapping_status: Annotated[str | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    del principal
    items, total = members.list_members(
        q=q,
        role=role,
        status=status,
        mapping_status=mapping_status,
        page=page,
        page_size=page_size,
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("")
def create_member(
    body: MemberWriteBody,
    response: Response,
    principal: Annotated[Principal, Depends(require_platform_admin)],
    members: Annotated[MemberService, Depends(get_members)],
) -> dict:
    if not body.external_subject:
        raise HTTPException(status_code=422, detail="external_subject is required")
    try:
        view, code = members.open_member(
            actor=principal,
            external_subject=body.external_subject,
            roles=body.roles or [],
            expert_ids=body.expert_ids or [],
            reason=body.reason,
        )
    except MemberError as exc:
        raise _map(exc) from exc
    response.status_code = code
    return view


@router.get("/{member_id}")
def get_member(
    member_id: str,
    principal: Annotated[Principal, Depends(require_platform_admin)],
    members: Annotated[MemberService, Depends(get_members)],
) -> dict:
    del principal
    try:
        return members.get(member_id)
    except MemberError as exc:
        raise _map(exc) from exc


@router.patch("/{member_id}")
def patch_member(
    member_id: str,
    body: MemberWriteBody,
    principal: Annotated[Principal, Depends(require_platform_admin)],
    members: Annotated[MemberService, Depends(get_members)],
) -> dict:
    if body.expected_version is None:
        raise HTTPException(status_code=422, detail="expected_version is required")
    try:
        return members.update_member(
            member_id,
            actor=principal,
            expected_version=body.expected_version,
            roles=body.roles,
            expert_ids=body.expert_ids,
            status=body.status,
            reason=body.reason,
        )
    except MemberError as exc:
        raise _map(exc) from exc


@router.post("/{member_id}/refresh-identity")
def refresh_identity(
    member_id: str,
    principal: Annotated[Principal, Depends(require_platform_admin)],
    members: Annotated[MemberService, Depends(get_members)],
) -> dict:
    try:
        return members.refresh_identity(member_id, actor=principal)
    except MemberError as exc:
        raise _map(exc) from exc


@router.get("/{member_id}/audit")
def member_audit(
    member_id: str,
    principal: Annotated[Principal, Depends(require_platform_admin)],
    members: Annotated[MemberService, Depends(get_members)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    del principal
    try:
        return members.audit(member_id, page=page, page_size=page_size)
    except MemberError as exc:
        raise _map(exc) from exc
