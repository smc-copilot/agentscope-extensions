"""Runtime invocation domain models (Phase 2 PR-A)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from agentscope_extensions.experts.models import new_id, utc_now


class InvocationStatus(StrEnum):
    PENDING = "PENDING"
    ASSEMBLING = "ASSEMBLING"
    STARTED = "STARTED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    REVOKED = "REVOKED"


class InvocationRecord(BaseModel):
    invocation_id: str
    request_id: str
    session_id: str | None = None
    native_session_id: str | None = None
    expert_id: str
    agent_id: str
    employee_id: str
    native_user_id: str
    message_id: str | None = None
    status: InvocationStatus
    result_summary: str | None = None
    auth_version: int = 0
    error_code: str | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def new(
        cls,
        *,
        request_id: str,
        expert_id: str,
        agent_id: str,
        employee_id: str,
        native_user_id: str,
        auth_version: int = 0,
        session_id: str | None = None,
        native_session_id: str | None = None,
    ) -> InvocationRecord:
        now = utc_now()
        return cls(
            invocation_id=new_id("inv"),
            request_id=request_id,
            session_id=session_id,
            native_session_id=native_session_id,
            expert_id=expert_id,
            agent_id=agent_id,
            employee_id=employee_id,
            native_user_id=native_user_id,
            status=InvocationStatus.PENDING,
            auth_version=auth_version,
            created_at=now,
            updated_at=now,
        )


class InvocationView(BaseModel):
    invocation_id: str
    request_id: str
    session_id: str | None = None
    native_session_id: str | None = None
    expert_id: str
    agent_id: str
    status: InvocationStatus
    message_id: str | None = None
    result_summary: str | None = None
    error_code: str | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_record(cls, record: InvocationRecord) -> InvocationView:
        return cls(
            invocation_id=record.invocation_id,
            request_id=record.request_id,
            session_id=record.session_id,
            native_session_id=record.native_session_id,
            expert_id=record.expert_id,
            agent_id=record.agent_id,
            status=record.status,
            message_id=record.message_id,
            result_summary=record.result_summary,
            error_code=record.error_code,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )


class CreateInvocationBody(BaseModel):
    expert_id: str
    input: str = Field(min_length=1)
    request_id: str | None = None
    session_id: str | None = None
    wait_for_result: bool = True
    timeout_seconds: float = Field(default=120.0, ge=1.0, le=600.0)


class SessionMessageBody(BaseModel):
    input: str = Field(min_length=1)
    wait_for_result: bool = True
    timeout_seconds: float = Field(default=120.0, ge=1.0, le=600.0)
