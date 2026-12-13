"""High-level authorization operations."""

from __future__ import annotations

from datetime import datetime

from agentscope_extensions.auth.principal import Principal
from agentscope_extensions.authz.decision import AuthzDecisionService
from agentscope_extensions.authz.epoch import AuthEpochService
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
    def __init__(
        self,
        message: str,
        *,
        decision: AuthDecision | None = None,
        status_code: int | None = None,
        error_code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.decision = decision
        self.status_code = status_code
        self.error_code = error_code


class AuthzService:
    def __init__(
        self,
        store: AuthzStore,
        decision: AuthzDecisionService | None = None,
        epoch: AuthEpochService | None = None,
    ) -> None:
        self._store = store
        self._decision = decision or AuthzDecisionService(store)
        self._epoch = epoch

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
        if (
            result.result == DecisionResult.INDETERMINATE
            and "AUTHZ_EPOCH_UNAVAILABLE" in result.reasons
        ):
            raise AuthzError(
                "AUTHZ_EPOCH_UNAVAILABLE",
                decision=result,
                status_code=403,
                error_code="AUTHZ_EPOCH_UNAVAILABLE",
            )
        if result.result != DecisionResult.ALLOW:
            raise AuthzError(
                f"denied: {result.result.value}",
                decision=result,
            )
        return result

    def _publish_epoch(self, subject_id: str, expert_id: str, event_id: str) -> None:
        epoch = self._epoch
        if epoch is None:
            return
        published = epoch.publish_current(subject_id, expert_id)
        if published:
            self._store.mark_outbox_published(event_id)

    def grant(
        self,
        principal: Principal,
        grant: Grant,
    ) -> Grant:
        self.ensure_can(principal, grant.expert_id, Permission.ADMIN)
        created = self._store.create_grant(grant)
        self._store.bump_subject_version(grant.subject_id)
        self._store.bump_expert_version(grant.expert_id)
        sub_v, exp_v = self._store.get_versions(grant.subject_id, grant.expert_id)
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
        event_id = self._store.enqueue_outbox(
            grant.expert_id,
            "grant.created",
            {
                "grant_id": grant.grant_id,
                "subject_id": grant.subject_id,
                "expert_id": grant.expert_id,
                "subject_version": sub_v,
                "expert_version": exp_v,
            },
        )
        self._publish_epoch(grant.subject_id, grant.expert_id, event_id)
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
        sub_v, exp_v = self._store.get_versions(
            existing.subject_id,
            existing.expert_id,
        )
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
        event_id = self._store.enqueue_outbox(
            existing.expert_id,
            "grant.revoked",
            {
                "grant_id": existing.grant_id,
                "subject_id": existing.subject_id,
                "expert_id": existing.expert_id,
                "subject_version": sub_v,
                "expert_version": exp_v,
            },
        )
        self._publish_epoch(existing.subject_id, existing.expert_id, event_id)
        return ok

    def request_subscription(
        self,
        principal: Principal,
        expert_id: str,
        *,
        reason: str = "",
        requested_permissions: list[Permission] | None = None,
    ) -> SubscriptionRequest:
        perms = (
            list(requested_permissions)
            if requested_permissions is not None
            else [Permission.DISCOVER, Permission.INVOKE]
        )
        self.assert_subscription_permissions(perms)
        req = SubscriptionRequest.new(
            employee_id=principal.subject,
            expert_id=expert_id,
            dept_id=principal.dept_id,
            reason=reason,
            requested_permissions=perms,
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
        permissions: list[Permission] | None = None,
        valid_until: datetime | None = None,
    ) -> SubscriptionRequest:
        sub = self._store.get_subscription(request_id)
        if sub is None:
            raise AuthzError("subscription not found")
        if sub.employee_id == principal.subject:
            raise AuthzError("self-approval not permitted")
        if not principal.can_approve_subscriptions():
            raise AuthzError("not an approver")
        requested = list(sub.requested_permissions) or [
            Permission.DISCOVER,
            Permission.INVOKE,
        ]
        if permissions is None:
            both = [Permission.DISCOVER, Permission.INVOKE]
            chosen = both if set(both).issubset(set(requested)) else list(requested)
        else:
            chosen = list(permissions)
        if not chosen or not set(chosen).issubset(set(requested)):
            raise AuthzError(
                "approved permissions must be a subset of requested",
                status_code=400,
                error_code="PERMISSION_NOT_SUBSET",
            )
        self.assert_subscription_permissions(chosen)
        grants = [
            Grant.new(
                subject_type=SubjectType.EMPLOYEE,
                subject_id=sub.employee_id,
                expert_id=sub.expert_id,
                permission=perm,
                created_by=principal.subject,
                reason=f"subscription:{request_id}",
                valid_until=valid_until,
            )
            for perm in chosen
        ]
        audit = AuditEvent.new(
            actor_id=principal.subject,
            actor_context=principal.actor_context.value,
            action="subscription.approve",
            subject=sub.employee_id,
            expert_id=sub.expert_id,
            decision=SubscriptionStatus.APPROVED.value,
            reason=comment,
            metadata={"permissions": [perm.value for perm in chosen]},
        )
        updated, record, event_id = self._store.commit_subscription_approval(
            request_id,
            principal.subject,
            comment=comment,
            approved_permissions=chosen,
            valid_until=valid_until,
            grants=grants,
            audit=audit,
        )
        if updated is None or record is None or event_id is None:
            raise AuthzError(
                "subscription is not pending",
                status_code=409,
                error_code="SUBSCRIPTION_NOT_PENDING",
            )
        self._publish_epoch(sub.employee_id, sub.expert_id, event_id)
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
            raise AuthzError(
                "subscription is not pending",
                status_code=409,
                error_code="SUBSCRIPTION_NOT_PENDING",
            )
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
