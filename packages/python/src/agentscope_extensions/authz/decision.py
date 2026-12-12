"""Authorization decision engine (frozen Phase 2 matrix)."""

from __future__ import annotations

from datetime import datetime

from agentscope_extensions.auth.principal import Principal, Role
from agentscope_extensions.authz.models import (
    AuthDecision,
    DecisionResult,
    Grant,
    GrantStatus,
    Permission,
    SubjectType,
)
from agentscope_extensions.authz.store import AuthzStore
from agentscope_extensions.experts.models import utc_now

_MANAGE_ROLES = frozenset(
    {
        Role.PLATFORM_ADMIN,
        Role.EXPERT_DEVELOPER,
        Role.EXPERT_ADMIN,
    }
)
_ADMIN_ROLES = frozenset({Role.PLATFORM_ADMIN, Role.EXPERT_ADMIN})


class AuthzDecisionService:
    def __init__(self, store: AuthzStore) -> None:
        self._store = store

    def decide(
        self,
        principal: Principal,
        expert_id: str,
        permission: Permission,
    ) -> AuthDecision:
        base = AuthDecision(
            result=DecisionResult.DENY,
            permission=permission,
            expert_id=expert_id,
            subject=principal.subject,
        )
        if permission in (Permission.MANAGE, Permission.ADMIN):
            return self._decide_role(principal, expert_id, permission, base)
        if permission not in (Permission.DISCOVER, Permission.INVOKE):
            base.reasons.append("unsupported_permission")
            return base
        return self._decide_via_grants(principal, expert_id, permission, base)

    def _decide_role(
        self,
        principal: Principal,
        expert_id: str,
        permission: Permission,
        base: AuthDecision,
    ) -> AuthDecision:
        if permission == Permission.MANAGE and _MANAGE_ROLES.intersection(
            principal.roles,
        ):
            base.result = DecisionResult.ALLOW
            base.sources.append("role")
            base.reasons.append("management_role")
            return base
        if permission == Permission.ADMIN and _ADMIN_ROLES.intersection(
            principal.roles,
        ):
            base.result = DecisionResult.ALLOW
            base.sources.append("role")
            base.reasons.append("admin_role")
            return base
        base.reasons.append("no_management_role")
        return base

    def _subject_pairs(self, principal: Principal) -> list[tuple[SubjectType, str]]:
        pairs: list[tuple[SubjectType, str]] = [
            (SubjectType.EMPLOYEE, principal.subject),
        ]
        if principal.dept_id:
            pairs.append((SubjectType.DEPARTMENT, principal.dept_id))
        role_names = {r.value for r in principal.roles}
        role_names.update(self._store.list_role_ids_for_employee(principal.subject))
        for role_id in sorted(role_names):
            pairs.append((SubjectType.ROLE, role_id))
        return pairs

    def _grant_is_temporally_valid(
        self, grant: Grant, now: datetime
    ) -> tuple[bool, bool]:
        """Return (active_now, expired_only)."""
        if grant.valid_from is not None and grant.valid_from > now:
            return False, False
        if grant.valid_until is not None and grant.valid_until < now:
            return False, True
        return True, False

    def _decide_via_grants(
        self,
        principal: Principal,
        expert_id: str,
        permission: Permission,
        base: AuthDecision,
    ) -> AuthDecision:
        now = utc_now()
        subjects = self._subject_pairs(principal)
        matching: list[Grant] = []
        expired_hits = False

        for subject_type, subject_id in subjects:
            grants = self._store.list_active_grants_for_subject(
                subject_type,
                subject_id,
                expert_id=expert_id,
                permission=permission,
            )
            for grant in grants:
                if grant.status == GrantStatus.DENIED:
                    base.result = DecisionResult.DENY
                    base.reasons.append("explicit_deny_grant")
                    base.sources.append(grant.grant_id)
                    return base
                ok, expired = self._grant_is_temporally_valid(grant, now)
                if expired:
                    expired_hits = True
                    continue
                if not ok:
                    continue
                if grant.status == GrantStatus.ACTIVE:
                    matching.append(grant)

        for subject_type, subject_id in subjects:
            if self._store.has_revoke_barrier(
                subject_type, subject_id, expert_id, permission
            ):
                base.result = DecisionResult.REVOKED
                base.reasons.append("revoke_barrier")
                base.sources.append(f"{subject_type.value}:{subject_id}")
                return base

        active = [g for g in matching if g.status == GrantStatus.ACTIVE]
        if active:
            base.result = DecisionResult.ALLOW
            base.reasons.append("grant_allow")
            base.sources.extend(g.grant_id for g in active)
            return base

        if expired_hits:
            base.result = DecisionResult.EXPIRED
            base.reasons.append("grant_expired")
            return base

        base.reasons.append("default_deny")
        return base
