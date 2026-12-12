"""Trusted caller identity after verification / forwarding."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field


class Role(StrEnum):
    PLATFORM_ADMIN = "platform_admin"
    EXPERT_DEVELOPER = "expert_developer"
    EXPERT_ADMIN = "expert_admin"
    DEPARTMENT_ADMIN = "department_admin"
    EXPERT_OWNER = "expert_owner"
    EMPLOYEE = "employee"
    AUDITOR = "auditor"


MANAGEMENT_ROLES = frozenset({Role.PLATFORM_ADMIN, Role.EXPERT_DEVELOPER})
APPROVER_ROLES = frozenset(
    {Role.PLATFORM_ADMIN, Role.EXPERT_ADMIN, Role.DEPARTMENT_ADMIN}
)
AUTHZ_ADMIN_ROLES = frozenset(
    {
        Role.PLATFORM_ADMIN,
        Role.EXPERT_ADMIN,
        Role.DEPARTMENT_ADMIN,
        Role.AUDITOR,
    }
)


class Principal(BaseModel):
    """Verified identity. Never accept client X-User-ID as a substitute."""

    subject: str
    roles: list[Role] = Field(default_factory=list)
    display_name: str | None = None
    dept_id: str | None = None
    raw_claims: dict = Field(default_factory=dict)

    def can_manage_experts(self) -> bool:
        return bool(MANAGEMENT_ROLES.intersection(self.roles))

    def can_approve_subscriptions(self) -> bool:
        return bool(APPROVER_ROLES.intersection(self.roles))

    def can_view_authz_admin(self) -> bool:
        return bool(AUTHZ_ADMIN_ROLES.intersection(self.roles))

    def is_employee_only(self) -> bool:
        return Role.EMPLOYEE in self.roles and not self.can_manage_experts()
