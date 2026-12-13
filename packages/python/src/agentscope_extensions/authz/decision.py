"""Authorization decision engine (frozen Phase 2 matrix)."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from agentscope_extensions.auth.principal import ActorContext, Principal, Role
from agentscope_extensions.authz.models import (
    AuthDecision,
    DecisionResult,
    Grant,
    GrantStatus,
    Permission,
    SubjectType,
)
from agentscope_extensions.authz.store import AuthzStore
from agentscope_extensions.experts.models import ExpertStatus, utc_now

if TYPE_CHECKING:
    from agentscope_extensions.authz.epoch import AuthEpochService
    from agentscope_extensions.experts.store import ExpertStore

_MANAGE_ROLES = frozenset(
    {
        Role.PLATFORM_ADMIN,
        Role.EXPERT_DEVELOPER,
        Role.EXPERT_ADMIN,
    }
)
_ADMIN_ROLES = frozenset({Role.PLATFORM_ADMIN, Role.EXPERT_ADMIN})


def principal_for_employee(store: AuthzStore, employee_id: str) -> Principal:
    """Build a runtime principal from directory dept/role bindings."""
    row = store.get_employee(employee_id)
    dept_id = None if row is None else row.get("dept_id")
    return Principal(
        subject=employee_id,
        roles=[Role.EMPLOYEE],
        dept_id=dept_id,
        actor_context=ActorContext.RUNTIME,
    )


class AuthzDecisionService:
    def __init__(
        self,
        store: AuthzStore,
        expert_store: ExpertStore | None = None,
        epoch: AuthEpochService | None = None,
    ) -> None:
        self._store = store
        self._experts = expert_store
        self._epoch = epoch

    def decide(
        self,
        principal: Principal,
        expert_id: str,
        permission: Permission,
        *,
        exclude_grant_ids: set[str] | None = None,
        subject_pairs: list[tuple[SubjectType, str]] | None = None,
    ) -> AuthDecision:
        base = AuthDecision(
            result=DecisionResult.DENY,
            permission=permission,
            expert_id=expert_id,
            subject=principal.subject,
        )
        if (
            permission in (Permission.DISCOVER, Permission.INVOKE)
            and self._epoch is not None
            and self._epoch.protected_blocked()
        ):
            base.result = DecisionResult.INDETERMINATE
            base.reasons.append("AUTHZ_EPOCH_UNAVAILABLE")
            return base
        if permission in (Permission.MANAGE, Permission.ADMIN):
            return self._decide_role(principal, expert_id, permission, base)
        if permission not in (Permission.DISCOVER, Permission.INVOKE):
            base.reasons.append("unsupported_permission")
            return base
        gated = self._expert_status_gate(expert_id, permission, base)
        if gated is not None:
            return gated
        return self._decide_via_grants(
            principal,
            expert_id,
            permission,
            base,
            exclude_grant_ids=exclude_grant_ids,
            subject_pairs=subject_pairs,
        )

    def preview_without_grant(
        self,
        grant: Grant,
    ) -> tuple[AuthDecision, AuthDecision]:
        """Read-only discover/invoke as if ``grant`` were already revoked."""
        exclude = {grant.grant_id}
        if grant.subject_type == SubjectType.EMPLOYEE:
            principal = principal_for_employee(self._store, grant.subject_id)
            pairs = None
        elif grant.subject_type == SubjectType.DEPARTMENT:
            principal = Principal(
                subject=grant.subject_id,
                dept_id=grant.subject_id,
                actor_context=ActorContext.RUNTIME,
            )
            pairs = [(SubjectType.DEPARTMENT, grant.subject_id)]
        else:
            principal = Principal(
                subject=grant.subject_id,
                actor_context=ActorContext.RUNTIME,
            )
            pairs = [(SubjectType.ROLE, grant.subject_id)]
        discover = self.decide(
            principal,
            grant.expert_id,
            Permission.DISCOVER,
            exclude_grant_ids=exclude,
            subject_pairs=pairs,
        )
        invoke = self.decide(
            principal,
            grant.expert_id,
            Permission.INVOKE,
            exclude_grant_ids=exclude,
            subject_pairs=pairs,
        )
        return discover, invoke

    def _expert_status_gate(
        self,
        expert_id: str,
        permission: Permission,
        base: AuthDecision,
    ) -> AuthDecision | None:
        """Apply expert lifecycle when a store is wired.

        Callers without an expert store keep the grant-only matrix. A missing
        row denies invoke as not-found and leaves discover to grants.
        """
        if self._experts is None:
            return None
        expert = self._experts.get_expert(expert_id, include_archived=True)
        if expert is None:
            if permission == Permission.INVOKE:
                base.result = DecisionResult.NOT_FOUND
                base.reasons.append("expert_not_found")
                return base
            return None
        archived = (
            expert.deleted_at is not None or expert.status == ExpertStatus.ARCHIVED
        )
        if archived:
            base.result = DecisionResult.DENY
            base.reasons.append("EXPERT_ARCHIVED")
            return base
        if expert.status == ExpertStatus.DRAFT and permission == Permission.INVOKE:
            base.result = DecisionResult.DENY
            base.reasons.append("EXPERT_NOT_ACTIVE")
            return base
        if (
            expert.status != ExpertStatus.ACTIVE
            and expert.status != ExpertStatus.DRAFT
            and permission == Permission.INVOKE
        ):
            base.result = DecisionResult.DENY
            base.reasons.append("EXPERT_NOT_ACTIVE")
            return base
        return None

    def _decide_role(
        self,
        principal: Principal,
        expert_id: str,
        permission: Permission,
        base: AuthDecision,
    ) -> AuthDecision:
        del expert_id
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
        """Half-open window ``[valid_from, valid_until)``."""
        if grant.valid_from is not None and now < grant.valid_from:
            return False, False
        if grant.valid_until is not None and now >= grant.valid_until:
            return False, True
        return True, False

    def _decide_via_grants(
        self,
        principal: Principal,
        expert_id: str,
        permission: Permission,
        base: AuthDecision,
        *,
        exclude_grant_ids: set[str] | None = None,
        subject_pairs: list[tuple[SubjectType, str]] | None = None,
    ) -> AuthDecision:
        now = utc_now()
        subjects = subject_pairs or self._subject_pairs(principal)
        excluded = exclude_grant_ids or set()
        allows: list[Grant] = []
        valid_denies: list[Grant] = []
        expired_hits = False
        saw_barrier = False

        for subject_type, subject_id in subjects:
            grants = self._store.list_active_grants_for_subject(
                subject_type,
                subject_id,
                expert_id=expert_id,
                permission=permission,
            )
            barrier = self._store.has_revoke_barrier(
                subject_type,
                subject_id,
                expert_id,
                permission,
            )
            if barrier:
                saw_barrier = True
            subject_allows: list[Grant] = []
            for grant in grants:
                if grant.grant_id in excluded:
                    continue
                active_now, expired = self._grant_is_temporally_valid(grant, now)
                if grant.status == GrantStatus.DENIED:
                    if active_now:
                        valid_denies.append(grant)
                    elif expired:
                        expired_hits = True
                    continue
                if expired:
                    expired_hits = True
                    continue
                if not active_now:
                    continue
                if grant.status == GrantStatus.ACTIVE and not barrier:
                    subject_allows.append(grant)
            allows.extend(subject_allows)

        if valid_denies:
            base.result = DecisionResult.DENY
            base.reasons.append("explicit_deny_grant")
            base.sources.append(valid_denies[0].grant_id)
            return base

        if allows:
            base.result = DecisionResult.ALLOW
            base.reasons.append("grant_allow")
            base.sources.extend(grant.grant_id for grant in allows)
            return base

        if saw_barrier:
            base.result = DecisionResult.REVOKED
            base.reasons.append("revoke_barrier")
            return base

        if expired_hits:
            base.result = DecisionResult.EXPIRED
            base.reasons.append("grant_expired")
            return base

        base.reasons.append("default_deny")
        return base
