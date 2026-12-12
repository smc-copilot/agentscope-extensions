"""High-level authorization operations."""

from __future__ import annotations

from agentscope_extensions.auth.principal import Principal
from agentscope_extensions.authz.decision import AuthzDecisionService
from agentscope_extensions.authz.models import (
    SUBSCRIPTION_PERMISSIONS,
    AuditEvent,
    AuthDecision,
    DecisionResult,
    Grant,
    GrantStatus,
    Permission,
    SubjectType,
    SubscriptionRequest,
    SubscriptionStatus,
)
from agentscope_extensions.authz.store import AuthzStore


class AuthzError(Exception):
    def __init__(self, message: str, *, decision: AuthDecision | None = None) -> None:
        super().__init__(message)
        self.decision = decision


class AuthzService:
    def __init__(
        self,
        store: AuthzStore,
        decision: AuthzDecisionService | None = None,
    ) -> None:
        self._store = store
        self._decision = decision or AuthzDecisionService(store)

    @property
    def store(self) -> AuthzStore:
        return self._store

    @property
    def decision(self) -> AuthzDecisionService:
        return self._decision

    def ensure_can(
        self,
        principal: Principal,
        expert_id: str,
        permission: Permission,
    ) -> AuthDecision:
        result = self._decision.decide(principal, expert_id, permission)
        if result.result != DecisionResult.ALLOW:
            raise AuthzError(
                f"denied: {result.result.value}",
                decision=result,
            )
        return result

    def grant(
        self,
        principal: Principal,
        grant: Grant,
    ) -> Grant:
        self.ensure_can(principal, grant.expert_id, Permission.ADMIN)
        created = self._store.create_grant(grant)
        self._store.bump_subject_version(grant.subject_id)
        self._store.bump_expert_version(grant.expert_id)
        self._store.append_audit(
            AuditEvent.new(
                actor_id=principal.subject,
                actor_context=principal.actor_context.value,
                action="grant.create",
                subject=grant.subject_id,
                expert_id=grant.expert_id,
                decision=grant.status.value,
                reason=grant.reason,
                metadata={"permission": grant.permission.value},
            ),
        )
        self._store.enqueue_outbox(
            grant.expert_id,
            "grant.created",
            {"grant_id": grant.grant_id},
        )
        return created

    def revoke(
        self,
        principal: Principal,
        grant_id: str,
        *,
        reason: str | None = None,
    ) -> bool:
        existing = self._store.get_grant(grant_id)
        if existing is None:
            return False
        self.ensure_can(principal, existing.expert_id, Permission.ADMIN)
        ok = self._store.revoke_grant(grant_id, reason=reason)
        self._store.set_revoke_barrier(
            existing.subject_type,
            existing.subject_id,
            existing.expert_id,
            existing.permission,
            reason=reason,
        )
        self._store.bump_subject_version(existing.subject_id)
        self._store.bump_expert_version(existing.expert_id)
        self._store.append_audit(
            AuditEvent.new(
                actor_id=principal.subject,
                actor_context=principal.actor_context.value,
                action="grant.revoke",
                subject=existing.subject_id,
                expert_id=existing.expert_id,
                decision=GrantStatus.REVOKED.value,
                reason=reason,
            ),
        )
        return ok

    def request_subscription(
        self,
        principal: Principal,
        expert_id: str,
        *,
        reason: str = "",
    ) -> SubscriptionRequest:
        req = SubscriptionRequest.new(
            employee_id=principal.subject,
            expert_id=expert_id,
            dept_id=principal.dept_id,
            reason=reason,
        )
        self._store.upsert_employee(
            principal.subject,
            display_name=principal.display_name,
            dept_id=principal.dept_id,
        )
        return self._store.create_subscription(req)

    def approve(
        self,
        principal: Principal,
        request_id: str,
        *,
        comment: str = "",
    ) -> SubscriptionRequest:
        sub = self._store.get_subscription(request_id)
        if sub is None:
            raise AuthzError("subscription not found")
        if sub.employee_id == principal.subject:
            raise AuthzError("self-approval not permitted")
        if not principal.can_approve_subscriptions():
            raise AuthzError("not an approver")
        updated, record = self._store.approve_subscription(
            request_id,
            principal.subject,
            comment=comment,
        )
        if updated is None or record is None:
            raise AuthzError("subscription not pending")
        for perm in (Permission.DISCOVER, Permission.INVOKE):
            grant = Grant.new(
                subject_type=SubjectType.EMPLOYEE,
                subject_id=sub.employee_id,
                expert_id=sub.expert_id,
                permission=perm,
                created_by=principal.subject,
                reason=f"subscription:{request_id}",
            )
            self._store.create_grant(grant)
        self._store.bump_subject_version(sub.employee_id)
        self._store.bump_expert_version(sub.expert_id)
        self._store.append_audit(
            AuditEvent.new(
                actor_id=principal.subject,
                actor_context=principal.actor_context.value,
                action="subscription.approve",
                subject=sub.employee_id,
                expert_id=sub.expert_id,
                decision=SubscriptionStatus.APPROVED.value,
                reason=comment,
            ),
        )
        return updated

    def reject(
        self,
        principal: Principal,
        request_id: str,
        *,
        comment: str = "",
    ) -> SubscriptionRequest:
        sub = self._store.get_subscription(request_id)
        if sub is None:
            raise AuthzError("subscription not found")
        if sub.employee_id == principal.subject:
            raise AuthzError("self-approval not permitted")
        if not principal.can_approve_subscriptions():
            raise AuthzError("not an approver")
        updated, record = self._store.reject_subscription(
            request_id,
            principal.subject,
            comment=comment,
        )
        if updated is None or record is None:
            raise AuthzError("subscription not pending")
        self._store.append_audit(
            AuditEvent.new(
                actor_id=principal.subject,
                actor_context=principal.actor_context.value,
                action="subscription.reject",
                subject=sub.employee_id,
                expert_id=sub.expert_id,
                decision=SubscriptionStatus.REJECTED.value,
                reason=comment,
            ),
        )
        return updated

    def cancel(
        self,
        principal: Principal,
        request_id: str,
    ) -> SubscriptionRequest:
        sub = self._store.get_subscription(request_id)
        if sub is None:
            raise AuthzError("subscription not found")
        is_owner = sub.employee_id == principal.subject
        if not is_owner and not principal.can_approve_subscriptions():
            raise AuthzError("cannot cancel this request")
        updated = self._store.cancel_subscription(request_id)
        if updated is None:
            raise AuthzError("subscription not pending")
        return updated

    def catalog_entries_for_employee(
        self,
        principal: Principal,
        expert_ids: list[str],
    ) -> list[str]:
        visible: list[str] = []
        for expert_id in expert_ids:
            decision = self._decision.decide(
                principal,
                expert_id,
                Permission.DISCOVER,
            )
            if decision.result == DecisionResult.ALLOW:
                visible.append(expert_id)
        return visible

    def on_expert_archived(self, expert_id: str, *, actor_id: str = "system") -> None:
        self._store.bump_expert_version(expert_id)
        for grant in self._store.list_grants_for_expert(expert_id):
            if grant.status != GrantStatus.ACTIVE:
                continue
            if grant.permission != Permission.INVOKE:
                continue
            self._store.set_revoke_barrier(
                grant.subject_type,
                grant.subject_id,
                expert_id,
                Permission.INVOKE,
                reason="expert_archived",
            )
        self._store.append_audit(
            AuditEvent.new(
                actor_id=actor_id,
                actor_context="admin",
                action="expert.archived",
                expert_id=expert_id,
                decision="revoke_invoke_barriers",
            ),
        )
        self._store.enqueue_outbox(
            expert_id,
            "expert.archived",
            {"expert_id": expert_id},
        )

    def assert_subscription_permissions(self, permissions: list[Permission]) -> None:
        for perm in permissions:
            if perm not in SUBSCRIPTION_PERMISSIONS:
                msg = f"subscription cannot grant {perm.value}"
                raise AuthzError(msg)
