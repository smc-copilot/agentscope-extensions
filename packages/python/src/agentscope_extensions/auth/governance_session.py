"""Browser session cookie for a governance account.

The cookie is an opaque token. The server stores only its hash, bound to the
account id and the account's session epoch.
"""

from __future__ import annotations

from fastapi import Response

from agentscope_extensions.auth.principal import ActorContext, Principal, Role
from agentscope_extensions.config import Settings

COOKIE_NAME = "asext_governance_session"
_GOVERNANCE_ROLES = frozenset({Role.PLATFORM_ADMIN, Role.EXPERT_DEVELOPER})
_EFFECTIVE = frozenset({"active", "pending_password"})


def principal_from_account(view: dict) -> Principal:
    roles: list[Role] = []
    if view.get("status") in _EFFECTIVE:
        for name in view.get("platform_roles") or []:
            try:
                role = Role(str(name))
            except ValueError:
                continue
            if role in _GOVERNANCE_ROLES and role not in roles:
                roles.append(role)
    return Principal(
        subject=str(view["member_id"]),
        roles=roles,
        display_name=view.get("display_name"),
        actor_context=ActorContext.ADMIN,
        raw_claims={
            "source": "governance",
            "member_status": view.get("status"),
            "platform_roles": list(view.get("platform_roles") or []),
            "mapping_status": view.get("mapping_status"),
            "member_version": view.get("version"),
            "username": view.get("username"),
            "password_configured": bool(view.get("password_configured")),
            "password_changed_at": view.get("password_changed_at"),
            "native_user_id": view.get("native_user_id"),
            "actor_context": ActorContext.ADMIN.value,
        },
    )


def attach_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.env == "production",
        path="/",
        max_age=settings.governance_session_ttl_seconds,
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="lax",
        secure=settings.env == "production",
    )
