"""Release, audit, dependency, and saga records (plan §8.2 / P2-B / P2-C)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class VersionStatus(StrEnum):
    DRAFT = "draft"
    VALIDATING = "validating"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    PUBLISHED = "published"
    DEPRECATED = "deprecated"


class ResourceKind(StrEnum):
    SKILL = "skill"
    MCP = "mcp"
    WEKNORA = "weknora"
    SUB_EXPERT = "sub_expert"
    SOP = "sop"
    SANDBOX_IMAGE = "sandbox_image"
    MODEL_ROUTE = "model_route"
    AGENTSCOPE = "agentscope"


class ResourceAvailability(StrEnum):
    AVAILABLE = "available"
    MISSING = "missing"
    REVOKED = "revoked"


class SagaStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    PARTIAL = "partial"
    COMPENSATED = "compensated"


class StepStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    COMPENSATED = "compensated"
    SKIPPED = "skipped"


INSTALL_STEPS = (
    "lock_dependencies",
    "stage_agentscope",
    "stage_skills",
    "stage_mcp",
    "stage_weknora",
    "stage_sandbox",
    "activate_expert",
)


@dataclass(frozen=True)
class LockedDependency:
    kind: str
    resource_id: str
    version: str
    required: bool
    sha256: str | None = None
    source: str | None = None
    availability: str = ResourceAvailability.AVAILABLE.value

    @property
    def key(self) -> str:
        return f"{self.kind}:{self.resource_id}@{self.version}"


@dataclass(frozen=True)
class ResourceRecord:
    kind: ResourceKind
    resource_id: str
    version: str
    availability: ResourceAvailability
    sha256: str | None = None
    source: str | None = None
    runtime_compat: str | None = None


@dataclass
class AuditEvent:
    event_id: str
    expert_id: str
    expert_version: str
    actor: str
    action: str
    from_status: str | None
    to_status: str | None
    at: str
    reason: str = ""
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class VersionDiff:
    expert_id: str
    from_version: str
    to_version: str
    added: dict[str, list[str]]
    removed: dict[str, list[str]]
    changed: dict[str, list[str]]


@dataclass
class ExpertVersion:
    expert_id: str
    expert_version: str
    status: VersionStatus
    bundle_sha256: str
    created_at: str
    updated_at: str
    approved_by: str | None = None
    published_at: str | None = None
    install_saga_id: str | None = None
    evaluation_evidence_id: str | None = None


@dataclass
class SagaStep:
    name: str
    status: StepStatus = StepStatus.PENDING
    attempts: int = 0
    last_error: str | None = None
    output: dict[str, Any] = field(default_factory=dict)


@dataclass
class InstallSaga:
    saga_id: str
    idempotency_key: str
    expert_id: str
    expert_version: str
    status: SagaStatus
    steps: list[SagaStep]
    created_at: str
    updated_at: str
    max_attempts: int = 3
    rollback_evidence: dict[str, Any] | None = None

    def step(self, name: str) -> SagaStep:
        for item in self.steps:
            if item.name == name:
                return item
        raise KeyError(name)


@dataclass
class VersionSnapshot:
    """Frozen expert configuration and dependency refs used by rollback."""

    expert_id: str
    expert_version: str
    bundle_sha256: str
    config: dict[str, Any]
    dependency_refs: tuple[LockedDependency, ...]
    captured_at: str


@dataclass
class ExpertRuntimeState:
    expert_id: str
    active_version: str | None = None
    config: dict[str, Any] = field(default_factory=dict)
    dependency_refs: dict[str, LockedDependency] = field(default_factory=dict)
    applied_steps: dict[str, dict[str, Any]] = field(default_factory=dict)
    protected_sessions: dict[str, set[str]] = field(default_factory=dict)

    def sessions_for(self, version: str) -> set[str]:
        return set(self.protected_sessions.get(version, set()))
