"""FastAPI dependencies: consume trusted principal, enforce Expert roles.

Never treat bare client ``X-User-ID`` as authentication.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status

from agentscope_extensions.auth.principal import Principal, Role
from agentscope_extensions.auth.verifiers import MockJwtVerifier, roles_from_raw
from agentscope_extensions.config import Settings


def get_settings(request: Request) -> Settings:
    settings = getattr(request.app.state, "settings", None)
    if settings is None:
        raise RuntimeError("settings not configured")
    return settings


def _reject_spoofed_user_id(principal: Principal, x_user_id: str | None) -> None:
    if x_user_id is not None and x_user_id != "" and x_user_id != principal.subject:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="X-User-ID must not override verified identity",
        )


async def get_principal(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
    x_user_id: Annotated[str | None, Header(alias="X-User-ID")] = None,
    x_as_identity_proof: Annotated[
        str | None,
        Header(alias="X-AS-Identity-Proof"),
    ] = None,
    x_as_user_subject: Annotated[
        str | None,
        Header(alias="X-AS-User-Subject"),
    ] = None,
    x_as_user_roles: Annotated[
        str | None,
        Header(alias="X-AS-User-Roles"),
    ] = None,
    x_as_user_name: Annotated[
        str | None,
        Header(alias="X-AS-User-Name"),
    ] = None,
    x_as_user_dept: Annotated[
        str | None,
        Header(alias="X-AS-User-Dept"),
    ] = None,
) -> Principal:
    """Resolve principal from AgentScope-forwarded identity or mock Bearer.

    Production (``forwarded``): AgentScope native identity integration verifies
    Casdoor JWT, then forwards subject/roles with ``X-AS-Identity-Proof``.

    Tests/dev (``mock``): Bearer token minted by ``MockJwtVerifier``.
    """
    if settings.auth_mode == "forwarded":
        if (
            not x_as_identity_proof
            or x_as_identity_proof != settings.identity_forward_secret
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="missing or invalid AgentScope identity proof",
            )
        if not x_as_user_subject:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="X-AS-User-Subject required",
            )
        principal = Principal(
            subject=x_as_user_subject,
            roles=roles_from_raw(x_as_user_roles),
            display_name=x_as_user_name,
            dept_id=x_as_user_dept,
            raw_claims={
                "source": "agentscope_forwarded",
                "roles": x_as_user_roles,
                "dept_id": x_as_user_dept,
            },
        )
        _reject_spoofed_user_id(principal, x_user_id)
        request.state.principal = principal
        return principal

    # mock mode
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer token required",
        )
    token = authorization.split(" ", 1)[1].strip()
    verifier = getattr(request.app.state, "jwt_verifier", None)
    if not isinstance(verifier, MockJwtVerifier):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="mock verifier not configured",
        )
    try:
        principal = verifier.verify(token)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        ) from exc
    _reject_spoofed_user_id(principal, x_user_id)
    request.state.principal = principal
    return principal


async def require_manager(
    principal: Annotated[Principal, Depends(get_principal)],
) -> Principal:
    if not principal.can_manage_experts():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="platform_admin or expert_developer role required",
        )
    return principal


async def require_approver(
    principal: Annotated[Principal, Depends(get_principal)],
) -> Principal:
    if not principal.can_approve_subscriptions():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="approver role required",
        )
    return principal


async def require_authz_reader(
    principal: Annotated[Principal, Depends(get_principal)],
) -> Principal:
    if not (
        principal.can_view_authz_admin()
        or principal.can_manage_experts()
        or Role.EMPLOYEE in principal.roles
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="authorized principal required",
        )
    return principal
