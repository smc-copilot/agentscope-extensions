"""Trusted caller identity after JWT verification."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field


class Role(StrEnum):
    PLATFORM_ADMIN = "platform_admin"
    EXPERT_DEVELOPER = "expert_developer"


MANAGEMENT_ROLES = frozenset({Role.PLATFORM_ADMIN, Role.EXPERT_DEVELOPER})


class Principal(BaseModel):
    """Verified identity. Never accept client X-User-ID as a substitute."""

    subject: str
    roles: list[Role] = Field(default_factory=list)
    display_name: str | None = None
    raw_claims: dict = Field(default_factory=dict)

    def can_manage_experts(self) -> bool:
        return bool(MANAGEMENT_ROLES.intersection(self.roles))
