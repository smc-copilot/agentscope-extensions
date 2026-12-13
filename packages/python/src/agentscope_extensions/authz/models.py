"""Authorization domain models and enums (Phase 2)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from agentscope_extensions.experts.models import new_id, utc_now


class Permission(StrEnum):
    DISCOVER = "expert:discover"
    INVOKE = "expert:invoke"
    MANAGE = "expert:manage"
    ADMIN = "expert:admin"


SUBSCRIPTION_PERMISSIONS = frozenset({Permission.DISCOVER, Permission.INVOKE})


class SubjectType(StrEnum):
    EMPLOYEE = "employee"
    DEPARTMENT = "department"
    ROLE = "role"


class GrantStatus(StrEnum):
    ACTIVE = "active"
    REVOKED = "revoked"
    EXPIRED = "expired"
    DENIED = "denied"


class DecisionResult(StrEnum):
    ALLOW = "ALLOW"
    DENY = "DENY"
    NOT_FOUND = "NOT_FOUND"
    EXPIRED = "EXPIRED"
    REVOKED = "REVOKED"
    INDETERMINATE = "INDETERMINATE"


class SubscriptionStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class SessionBindingStatus(StrEnum):
    CREATED = "CREATED"
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    COMPLETED = "COMPLETED"
    EXPIRED = "EXPIRED"
    REVOKED = "REVOKED"
    FAILED = "FAILED"


class Grant(BaseModel):
    grant_id: str
    subject_type: SubjectType
    subject_id: str
    expert_id: str
    permission: Permission
    status: GrantStatus = GrantStatus.ACTIVE
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    created_by: str | None = None
    reason: str | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def new(
        cls,
        *,
        subject_type: SubjectType,
        subject_id: str,
        expert_id: str,
        permission: Permission,
        status: GrantStatus = GrantStatus.ACTIVE,
        valid_from: datetime | None = None,
        valid_until: datetime | None = None,
        created_by: str | None = None,
        reason: str | None = None,
    ) -> Grant:
        now = utc_now()
        return cls(
            grant_id=new_id("grant"),
            subject_type=subject_type,
            subject_id=subject_id,
            expert_id=expert_id,
            permission=permission,
            status=status,
            valid_from=valid_from,
            valid_until=valid_until,
            created_by=created_by,
            reason=reason,
            created_at=now,
            updated_at=now,
        )


class SubscriptionRequest(BaseModel):
    request_id: str
    employee_id: str
    expert_id: str
    dept_id: str | None = None
    reason: str = ""
    status: SubscriptionStatus = SubscriptionStatus.PENDING
    requested_permissions: list[Permission] = Field(
        default_factory=lambda: [Permission.DISCOVER, Permission.INVOKE]
    )
    approved_permissions: list[Permission] | None = None
    expires_at: datetime | None = None
    valid_until: datetime | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def new(
        cls,
        *,
        employee_id: str,
        expert_id: str,
        dept_id: str | None = None,
        reason: str = "",
        requested_permissions: list[Permission] | None = None,
        expires_at: datetime | None = None,
        valid_until: datetime | None = None,
    ) -> SubscriptionRequest:
        now = utc_now()
        perms = (
            list(requested_permissions)
            if requested_permissions is not None
            else [Permission.DISCOVER, Permission.INVOKE]
        )
        return cls(
            request_id=new_id("sub"),
            employee_id=employee_id,
            expert_id=expert_id,
            dept_id=dept_id,
            reason=reason,
            status=SubscriptionStatus.PENDING,
            requested_permissions=perms,
            expires_at=expires_at,
            valid_until=valid_until or expires_at,
            created_at=now,
            updated_at=now,
        )


class ApprovalRecord(BaseModel):
    approval_id: str
    request_id: str
    approver_id: str
    decision: str
    comment: str = ""
    created_at: datetime

    @classmethod
    def new(
        cls,
        *,
        request_id: str,
        approver_id: str,
        decision: str,
        comment: str = "",
    ) -> ApprovalRecord:
        return cls(
            approval_id=new_id("appr"),
            request_id=request_id,
            approver_id=approver_id,
            decision=decision,
            comment=comment,
            created_at=utc_now(),
        )


class SessionBinding(BaseModel):
    session_id: str
    employee_id: str
    expert_id: str
    agent_id: str
    dept_id: str | None = None
    workspace_id: str | None = None
    auth_version: int = 0
    status: SessionBindingStatus = SessionBindingStatus.CREATED
    created_at: datetime
    updated_at: datetime


class WorkspaceBinding(BaseModel):
    workspace_id: str
    session_id: str
    employee_id: str
    expert_id: str
    runtime_ref: str | None = None
    status: str = "active"
    created_at: datetime
    updated_at: datetime


class AuthDecision(BaseModel):
    result: DecisionResult
    permission: Permission
    expert_id: str
    subject: str
    reasons: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)


class AuditEvent(BaseModel):
    event_id: str
    actor_id: str
    actor_context: str = "unknown"
    subject: str | None = None
    expert_id: str | None = None
    action: str
    decision: str | None = None
    reason: str | None = None
    timestamp: datetime
    metadata: dict = Field(default_factory=dict)

    @classmethod
    def new(
        cls,
        *,
        actor_id: str,
        action: str,
        actor_context: str = "unknown",
        subject: str | None = None,
        expert_id: str | None = None,
        decision: str | None = None,
        reason: str | None = None,
        metadata: dict | None = None,
    ) -> AuditEvent:
        return cls(
            event_id=new_id("aud"),
            actor_id=actor_id,
            actor_context=actor_context,
            subject=subject,
            expert_id=expert_id,
            action=action,
            decision=decision,
            reason=reason,
            timestamp=utc_now(),
            metadata=metadata or {},
        )
