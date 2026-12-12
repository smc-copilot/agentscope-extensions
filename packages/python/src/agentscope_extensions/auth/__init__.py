"""Authentication and principal resolution."""

from __future__ import annotations

from agentscope_extensions.auth.principal import Principal, Role
from agentscope_extensions.auth.verifiers import (
    JwksJwtVerifier,
    JwtVerifier,
    MockJwtVerifier,
    build_verifier,
)

__all__ = [
    "JwtVerifier",
    "JwksJwtVerifier",
    "MockJwtVerifier",
    "Principal",
    "Role",
    "build_verifier",
]
