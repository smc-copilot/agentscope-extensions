"""JWT verifiers: Mock (HS256) and Casdoor JWKS (RS256)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import httpx
import jwt
from jwt import PyJWKClient

from agentscope_extensions.auth.principal import Principal, Role
from agentscope_extensions.config import Settings


class JwtVerifier(ABC):
    @abstractmethod
    def verify(self, token: str) -> Principal:
        raise NotImplementedError


def _roles_from_claims(claims: dict[str, Any]) -> list[Role]:
    raw = claims.get("roles") or claims.get("role") or []
    if isinstance(raw, str):
        raw = [raw]
    roles: list[Role] = []
    for item in raw:
        try:
            roles.append(Role(str(item)))
        except ValueError:
            continue
    return roles


class MockJwtVerifier(JwtVerifier):
    """HS256 verifier for local/dev/tests. Signs with ``ASEXT_MOCK_JWT_SECRET``."""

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
        return Principal(
            subject=str(claims["sub"]),
            roles=_roles_from_claims(claims),
            display_name=claims.get("name"),
            raw_claims=claims,
        )

    def issue(
        self,
        *,
        subject: str,
        roles: list[Role],
        expires_seconds: int = 3600,
        name: str | None = None,
    ) -> str:
        import time

        now = int(time.time())
        payload: dict[str, Any] = {
            "sub": subject,
            "iss": self._issuer,
            "aud": self._audience,
            "iat": now,
            "nbf": now,
            "exp": now + expires_seconds,
            "roles": [r.value for r in roles],
        }
        if name:
            payload["name"] = name
        return jwt.encode(payload, self._secret, algorithm="HS256")


class JwksJwtVerifier(JwtVerifier):
    """RS256 verifier using a Casdoor (or compatible) JWKS endpoint."""

    def __init__(
        self,
        jwks_url: str,
        issuer: str,
        audience: str,
        *,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._jwks_url = jwks_url
        self._issuer = issuer
        self._audience = audience
        self._client = http_client
        self._jwk_client = PyJWKClient(jwks_url)

    def verify(self, token: str) -> Principal:
        signing_key = self._jwk_client.get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=self._audience,
            issuer=self._issuer,
            options={"require": ["exp", "nbf", "sub", "iss", "aud"]},
        )
        return Principal(
            subject=str(claims["sub"]),
            roles=_roles_from_claims(claims),
            display_name=claims.get("name") or claims.get("displayName"),
            raw_claims=claims,
        )


def build_verifier(settings: Settings) -> JwtVerifier:
    if settings.auth_mode == "mock":
        return MockJwtVerifier(
            secret=settings.mock_jwt_secret,
            issuer=settings.casdoor_issuer,
            audience=settings.casdoor_audience,
        )
    return JwksJwtVerifier(
        jwks_url=settings.casdoor_jwks_url,
        issuer=settings.casdoor_issuer,
        audience=settings.casdoor_audience,
    )
