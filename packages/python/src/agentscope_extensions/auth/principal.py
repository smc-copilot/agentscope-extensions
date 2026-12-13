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


class ActorContext(StrEnum):
    """Which of the two PRD-02 identity chains produced this principal."""

    ADMIN = "admin"  # Expert Console / management entry
    RUNTIME = "runtime"  # External Agent → AgentScope employee
    UNKNOWN = "unknown"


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
    app_id: str | None = None
    actor_context: ActorContext = ActorContext.UNKNOWN
    raw_claims: dict = Field(default_factory=dict)

    def can_manage_experts(self) -> bool:
        return bool(MANAGEMENT_ROLES.intersection(self.roles))

    def can_approve_subscriptions(self) -> bool:
        return bool(APPROVER_ROLES.intersection(self.roles))

    def can_view_authz_admin(self) -> bool:
        return bool(AUTHZ_ADMIN_ROLES.intersection(self.roles))

    def is_admin_actor(self) -> bool:
        return self.actor_context == ActorContext.ADMIN

    def is_runtime_employee(self) -> bool:
        return self.actor_context == ActorContext.RUNTIME

    def is_employee_only(self) -> bool:
        return Role.EMPLOYEE in self.roles and not self.can_manage_experts()

    def default_actor_context_from_roles(self) -> ActorContext:
        if (
            self.can_manage_experts()
            or self.can_approve_subscriptions()
            or self.can_view_authz_admin()
        ):
            return ActorContext.ADMIN
        return ActorContext.RUNTIME
