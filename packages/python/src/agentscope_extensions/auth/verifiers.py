"""Principal resolution: mock (tests) or AgentScope-forwarded identity.

Casdoor login and JWT authenticity are **not** re-implemented here. Production
path trusts identity already established by AgentScope native integration and
forwarded under a shared proof secret.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import jwt

from agentscope_extensions.auth.principal import ActorContext, Principal, Role
from agentscope_extensions.config import Settings


class JwtVerifier(ABC):
    """Name kept for test fixtures; production uses forwarded identity."""

    @abstractmethod
    def verify(self, token: str) -> Principal:
        raise NotImplementedError


def roles_from_raw(raw: Any) -> list[Role]:
    if raw is None:
        return []
    if isinstance(raw, str):
        items = [part.strip() for part in raw.split(",") if part.strip()]
    elif isinstance(raw, list):
        items = [str(item) for item in raw]
    else:
        items = [str(raw)]
    roles: list[Role] = []
    for item in items:
        try:
            roles.append(Role(item))
        except ValueError:
            continue
    return roles


class MockJwtVerifier(JwtVerifier):
    """HS256 verifier for local/dev/tests only."""

    def __init__(self, secret: str, issuer: str, audience: str) -> None:
        self._secret = secret
        self._issuer = issuer
        self._audience = audience

    def verify(self, token: str) -> Principal:
        claims = jwt.decode(
            token,
            self._secret,
            algorithms=["HS256"],
            audience=self._audience,
            issuer=self._issuer,
            options={"require": ["exp", "iat", "sub", "iss", "aud"]},
        )
        raw_ctx = claims.get("actor_context")
        try:
            actor_context = (
                ActorContext(str(raw_ctx)) if raw_ctx else ActorContext.UNKNOWN
            )
        except ValueError:
            actor_context = ActorContext.UNKNOWN
        app_raw = claims.get("app_id")
        app_id = str(app_raw).strip() if app_raw else None
        return Principal(
            subject=str(claims["sub"]),
            roles=roles_from_raw(claims.get("roles") or claims.get("role")),
            display_name=claims.get("name"),
            dept_id=claims.get("dept_id"),
            app_id=app_id or None,
            actor_context=actor_context,
            raw_claims=claims,
        )

    def issue(
        self,
        *,
        subject: str,
        roles: list[Role],
        expires_seconds: int = 3600,
        name: str | None = None,
        dept_id: str | None = None,
        actor_context: ActorContext | None = None,
        app_id: str | None = None,
    ) -> str:
        import time

        now = int(time.time())
        if actor_context is None:
            probe = Principal(subject=subject, roles=roles)
            actor_context = probe.default_actor_context_from_roles()
        payload: dict[str, Any] = {
            "sub": subject,
            "iss": self._issuer,
            "aud": self._audience,
            "iat": now,
            "nbf": now,
            "exp": now + expires_seconds,
            "roles": [r.value for r in roles],
            "actor_context": actor_context.value,
        }
        if name:
            payload["name"] = name
        if dept_id:
            payload["dept_id"] = dept_id
        if app_id:
            payload["app_id"] = app_id
        return jwt.encode(payload, self._secret, algorithm="HS256")


def build_verifier(settings: Settings) -> MockJwtVerifier | None:
    """Return mock verifier in mock mode; forwarded mode needs no JWT verifier."""
    if settings.auth_mode == "mock":
        return MockJwtVerifier(
            secret=settings.mock_jwt_secret,
            issuer=settings.mock_token_issuer,
            audience=settings.mock_token_audience,
        )
    return None
