"""Resource plan and assembly domain models."""

from __future__ import annotations

import json
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from agentscope_extensions.experts.models import new_id, utc_now


class ResourceKind(StrEnum):
    SKILL = "SKILL"
    READONLY_ASSET = "READONLY_ASSET"
    MCP = "MCP"
    KNOWLEDGE = "KNOWLEDGE"
    RUNTIME = "RUNTIME"


class PlanStatus(StrEnum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    SUPERSEDED = "SUPERSEDED"


class AssemblyState(StrEnum):
    PENDING = "PENDING"
    PREPARING = "PREPARING"
    READY = "READY"
    DEGRADED = "DEGRADED"
    FAILED = "FAILED"
    REVOKED = "REVOKED"
    RELEASED = "RELEASED"


class ItemAssemblyState(StrEnum):
    PENDING = "PENDING"
    READY = "READY"
    SKIPPED = "SKIPPED"
    FAILED = "FAILED"
    DEGRADED = "DEGRADED"
    UNAVAILABLE = "UNAVAILABLE"


class ResourceErrorCode(StrEnum):
    PLAN_CONFLICT = "PLAN_CONFLICT"
    PLAN_NOT_FOUND = "PLAN_NOT_FOUND"
    VALIDATION_FAILED = "VALIDATION_FAILED"
    CYCLE_DETECTED = "CYCLE_DETECTED"
    ASSET_DIGEST_MISMATCH = "ASSET_DIGEST_MISMATCH"
    RESOURCE_UNRESOLVED = "RESOURCE_UNRESOLVED"
    ASSEMBLY_FAILED = "ASSEMBLY_FAILED"
    TOOL_NOT_ALLOWED = "TOOL_NOT_ALLOWED"
    KNOWLEDGE_NOT_ALLOWED = "KNOWLEDGE_NOT_ALLOWED"
    KNOWLEDGE_UNAVAILABLE = "KNOWLEDGE_UNAVAILABLE"
    DELEGATION_UNAVAILABLE = "DELEGATION_UNAVAILABLE"
    OBSERVED_DIGEST_UNKNOWN = "OBSERVED_DIGEST_UNKNOWN"
    DEPENDENCY_FAILED = "DEPENDENCY_FAILED"
    RUNTIME_PRECREATE_UNSUPPORTED = "RUNTIME_PRECREATE_UNSUPPORTED"


class RuntimeProfileBody(BaseModel):
    image_digest: str = ""
    dependency_lock_ref: str = ""
    mount_policy_ref: str = ""
    egress_policy_ref: str = ""


class ResourceItemBody(BaseModel):
    item_id: str | None = None
    kind: ResourceKind
    resource_ref: str
    source: str = ""
    version: str = ""
    digest: str = ""
    required: bool = True
    depends_on: list[str] = Field(default_factory=list)
    config: dict[str, Any] = Field(default_factory=dict)
    sort_order: int = 0


class DraftPlanBody(BaseModel):
    base_revision: int = 0
    draft_revision: int | None = None
    items: list[ResourceItemBody] = Field(default_factory=list)
    runtime_profile: RuntimeProfileBody | None = None


class ValidationIssue(BaseModel):
    item_id: str | None = None
    code: ResourceErrorCode | str
    message: str
    severity: str = "error"


class ValidatePlanResult(BaseModel):
    valid: bool
    issues: list[ValidationIssue] = Field(default_factory=list)
    plan_digest: str | None = None
    plan_id: str | None = None
    revision: int | None = None


class ValidationSnapshot(BaseModel):
    plan_digest: str
    valid: bool


class PlanRevisionView(BaseModel):
    plan_id: str
    revision: int
    status: str
    plan_digest: str


class ResourcePlanView(BaseModel):
    expert_id: str
    active_revision: int | None = None
    active_plan_id: str | None = None
    draft_revision: int | None = None
    draft_plan_id: str | None = None
    plan_digest: str | None = None
    items: list[ResourceItemBody] = Field(default_factory=list)
    active_items: list[ResourceItemBody] = Field(default_factory=list)
    draft_items: list[ResourceItemBody] = Field(default_factory=list)
    validation: ValidationSnapshot | None = None
    runtime_profile: RuntimeProfileBody | None = None


class AssemblyItemResultView(BaseModel):
    item_id: str
    resolved_ref: str = ""
    observed_digest: str = ""
    state: str
    reason_code: str = ""


class SessionAssemblyView(BaseModel):
    assembly_id: str
    session_id: str
    workspace_id: str
    expert_id: str
    agent_id: str
    employee_id: str
    revision: int
    plan_digest: str
    state: AssemblyState
    attempt: int
    items: list[AssemblyItemResultView] = Field(default_factory=list)
    created_at: str
    updated_at: str


def compute_plan_digest(items: list[ResourceItemBody]) -> str:
    import hashlib

    payload = [
        {
            "kind": i.kind.value,
            "ref": i.resource_ref,
            "version": i.version,
            "digest": i.digest,
            "required": i.required,
            "depends": sorted(i.depends_on),
        }
        for i in sorted(items, key=lambda x: (x.sort_order, x.resource_ref))
    ]
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def new_plan_id() -> str:
    return new_id("rplan")


def new_item_id() -> str:
    return new_id("ritem")


def now_iso() -> str:
    return utc_now().isoformat()
