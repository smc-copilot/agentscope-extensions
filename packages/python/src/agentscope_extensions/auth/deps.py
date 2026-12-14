"""FastAPI dependencies: consume trusted principal, enforce Expert roles.

Never treat bare client ``X-User-ID`` as authentication.
PRD-02 V1.1: Admin Actor (Console) and Runtime Employee (AgentScope) are
separate chains — do not mix with one undifferentiated user id.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status

from agentscope_extensions.auth.governance_session import (
    COOKIE_NAME,
    principal_from_account,
)
from agentscope_extensions.auth.principal import ActorContext, Principal, Role
from agentscope_extensions.auth.verifiers import MockJwtVerifier, roles_from_raw
from agentscope_extensions.config import Settings

_PASSWORD_CHANGE_ALLOWED = frozenset(
    {
        ("GET", "/api/v1/auth/me"),
        ("POST", "/api/v1/auth/governance/change-password"),
        ("POST", "/api/v1/auth/governance/logout"),
    }
)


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


def _parse_actor_context(raw: str | None) -> ActorContext | None:
    if raw is None or raw.strip() == "":
        return None
    try:
        return ActorContext(raw.strip().lower())
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="X-AS-Actor-Context must be admin or runtime",
        ) from exc


def _resolve_actor_context(
    *,
    explicit: ActorContext | None,
    principal: Principal,
    auth_mode: str,
) -> ActorContext:
    if explicit is not None and explicit != ActorContext.UNKNOWN:
        return explicit
    if auth_mode == "mock":
        return principal.default_actor_context_from_roles()
    # Forwarded path defaults to runtime (AgentScope employee). Console must
    # send X-AS-Actor-Context: admin explicitly.
    return ActorContext.RUNTIME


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
    x_as_actor_context: Annotated[
        str | None,
        Header(alias="X-AS-Actor-Context"),
    ] = None,
    x_as_native_user_id: Annotated[
        str | None,
        Header(alias="X-AS-Native-User-Id"),
    ] = None,
    x_as_app_id: Annotated[
        str | None,
        Header(alias="X-AS-App-Id"),
    ] = None,
) -> Principal:
    """Resolve principal from AgentScope-forwarded identity or mock Bearer.

    Production (``forwarded``): AgentScope native identity integration verifies
    Casdoor JWT, then forwards subject/roles with ``X-AS-Identity-Proof``.
    Console management entry must set ``X-AS-Actor-Context: admin``.

    Tests/dev (``mock``): Bearer token minted by ``MockJwtVerifier``.
    """
    explicit_ctx = _parse_actor_context(x_as_actor_context)
    governance = _governance_principal(request)
    if governance is not None:
        _reject_spoofed_user_id(governance, x_user_id)
        _require_password_changed(request, governance)
        request.state.principal = _gated(request, governance)
        return request.state.principal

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
        app_id = (x_as_app_id or "").strip() or None
        principal = Principal(
            subject=x_as_user_subject,
            roles=roles_from_raw(x_as_user_roles),
            display_name=x_as_user_name,
            dept_id=x_as_user_dept,
            app_id=app_id,
            actor_context=ActorContext.UNKNOWN,
            raw_claims={
                "source": "agentscope_forwarded",
                "roles": x_as_user_roles,
                "dept_id": x_as_user_dept,
                # Only meaningful because the proof above was verified.
                "native_user_id": x_as_native_user_id,
            },
        )
        principal.actor_context = _resolve_actor_context(
            explicit=explicit_ctx,
            principal=principal,
            auth_mode=settings.auth_mode,
        )
        principal.raw_claims["actor_context"] = principal.actor_context.value
        _reject_spoofed_user_id(principal, x_user_id)
        request.state.principal = _gated(request, principal)
        return request.state.principal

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
    if explicit_ctx is not None:
        principal.actor_context = explicit_ctx
    elif principal.actor_context == ActorContext.UNKNOWN:
        principal.actor_context = _resolve_actor_context(
            explicit=None,
            principal=principal,
            auth_mode=settings.auth_mode,
        )
    principal.raw_claims["actor_context"] = principal.actor_context.value
    _reject_spoofed_user_id(principal, x_user_id)
    request.state.principal = _gated(request, principal)
    return request.state.principal


def _governance_principal(request: Request) -> Principal | None:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    members = getattr(request.app.state, "member_service", None)
    if members is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "message": "governance session expired",
                "error_code": "SESSION_EXPIRED",
            },
        )
    account = members.resolve_session(token)
    if account is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "message": "governance session expired",
                "error_code": "SESSION_EXPIRED",
            },
        )
    return principal_from_account(account)


def _require_password_changed(request: Request, principal: Principal) -> None:
    if principal.raw_claims.get("member_status") != "pending_password":
        return
    path = request.url.path.rstrip("/") or "/"
    if (request.method.upper(), path) in _PASSWORD_CHANGE_ALLOWED:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "message": "password change required",
            "error_code": "PASSWORD_CHANGE_REQUIRED",
        },
    )


def _gated(request: Request, principal: Principal) -> Principal:
    settings = getattr(request.app.state, "settings", None)
    members = getattr(request.app.state, "member_service", None)
    source = principal.raw_claims.get("source")
    if source != "governance":
        claims = dict(principal.raw_claims)
        claims.setdefault("member_status", "not_enabled")
        claims.setdefault("platform_roles", [])
        claims.setdefault("mapping_status", "not_enabled")
        claims.setdefault("member_version", None)
        claims.setdefault("password_configured", False)
        claims.setdefault("password_changed_at", None)
        claims.setdefault("native_user_id", None)
        claims.setdefault("username", None)
        return principal.model_copy(update={"raw_claims": claims})
    if (
        settings is None
        or getattr(settings, "member_gate", "off") != "on"
        or members is None
    ):
        return principal
    return members.apply_gate(principal)


async def require_manager(
    principal: Annotated[Principal, Depends(get_principal)],
) -> Principal:
    if not principal.can_manage_experts():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="platform_admin or expert_developer role required",
        )
    return principal


async def require_governance_manager(
    principal: Annotated[Principal, Depends(get_principal)],
) -> Principal:
    """Expert governance writes and reads: management role **and** admin chain.

    An employee-chain request carrying a management role is still rejected —
    the two PRD-02 identity chains never substitute for one another.
    """
    if not principal.can_manage_experts():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="platform_admin or expert_developer role required",
        )
    if not principal.is_admin_actor():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="admin actor context required (Console management chain)",
        )
    return principal


async def require_admin_actor(
    principal: Annotated[Principal, Depends(get_principal)],
) -> Principal:
    """Console / management-chain only — never external employee Header alone."""
    if not principal.is_admin_actor():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="admin actor context required (Console management chain)",
        )
    if not (
        principal.can_approve_subscriptions()
        or principal.can_manage_experts()
        or principal.can_view_authz_admin()
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="management role required for admin actor",
        )
    return principal


async def require_runtime_employee(
    principal: Annotated[Principal, Depends(get_principal)],
) -> Principal:
    """Runtime employee chain from AgentScope — not Console admin Header reuse."""
    if not principal.is_runtime_employee():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="runtime employee actor context required",
        )
    if not principal.subject:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="runtime employee subject missing",
        )
    return principal


async def require_approver(
    principal: Annotated[Principal, Depends(require_admin_actor)],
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
