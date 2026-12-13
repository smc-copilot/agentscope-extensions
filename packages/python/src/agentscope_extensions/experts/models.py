"""Expert and taxonomy domain models."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, computed_field


def utc_now() -> datetime:
    return datetime.now(UTC)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


class ExpertStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    ARCHIVED = "archived"


class BindingHealth(StrEnum):
    HEALTHY = "HEALTHY"
    UNHEALTHY = "UNHEALTHY"
    UNKNOWN = "UNKNOWN"


class Category(BaseModel):
    id: str
    name: str
    created_at: datetime
    updated_at: datetime


class Folder(BaseModel):
    id: str
    name: str
    category_id: str | None = None
    created_at: datetime
    updated_at: datetime


class Tag(BaseModel):
    id: str
    name: str
    created_at: datetime
    updated_at: datetime


class Expert(BaseModel):
    expert_id: str
    agent_id: str
    name: str
    description: str = ""
    owner_id: str
    status: ExpertStatus = ExpertStatus.DRAFT
    category_id: str | None = None
    folder_id: str | None = None
    tag_ids: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None = None
    # Native owner recorded at bind time; distinct from the enterprise owner.
    native_owner_id: str | None = None


class ExpertView(Expert):
    binding_health: BindingHealth | None = None
    reason_code: str | None = None
    debug_url: str | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def binding_healthy(self) -> bool | None:
        if self.binding_health is None:
            return None
        if self.binding_health is BindingHealth.HEALTHY:
            return True
        if self.binding_health is BindingHealth.UNHEALTHY:
            return False
        return None


class CreateExpertRequest(BaseModel):
    name: str
    description: str = ""
    mode: Literal["create_agent", "bind_existing"] = "create_agent"
    agent_id: str | None = None
    status: ExpertStatus = ExpertStatus.DRAFT
    category_id: str | None = None
    folder_id: str | None = None
    tag_ids: list[str] = Field(default_factory=list)
    system_prompt: str = "You're a helpful assistant."


class UpdateExpertRequest(BaseModel):
    """Enterprise fields only — rebinding and ownership transfer are not PATCHable."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    description: str | None = None
    status: ExpertStatus | None = None
    category_id: str | None = None
    folder_id: str | None = None
    tag_ids: list[str] | None = None


class TaxonomyCreateRequest(BaseModel):
    name: str
    category_id: str | None = None


class RelationState(StrEnum):
    UNMANAGED = "unmanaged"
    MANAGED = "managed"
    ARCHIVED = "archived"
    RESTRICTED = "restricted"
    NOT_VISIBLE = "not_visible"
    UNVERIFIED = "unverified"
    CONFLICT = "conflict"


class SourceState(StrEnum):
    OK = "ok"
    UNMAPPED = "unmapped"
    FORBIDDEN = "forbidden"
    UNAVAILABLE = "unavailable"
    INVALID = "invalid"
    PARTIAL = "partial"


class SourceStatus(BaseModel):
    state: SourceState
    complete: bool
    visible_count: int | None = None


class NativeSummary(BaseModel):
    """Disclosable native projection — never prompts, tools or sessions."""

    agent_id: str
    name: str | None = None
    source: str | None = None
    user_id: str | None = None
    editable: bool | None = None


class ExpertSummary(BaseModel):
    expert_id: str
    name: str
    description: str = ""
    owner_id: str
    status: ExpertStatus
    category_id: str | None = None
    folder_id: str | None = None
    tag_ids: list[str] = Field(default_factory=list)
    updated_at: datetime


class RowCapabilities(BaseModel):
    can_bind: bool = False
    can_edit_native: bool = False
    can_edit_metadata: bool = False
    can_debug: bool = False
    can_archive: bool = False
    can_view_authorizations: bool = False
    can_view_subscriptions: bool = False
    can_view_resources: bool = False


class GlobalCapabilities(BaseModel):
    can_create_expert: bool = False
    can_bind_existing: bool = False
    can_manage_taxonomy: bool = False


class GovernanceItem(BaseModel):
    agent_id: str | None = None
    relation: RelationState
    binding_health: BindingHealth | None = None
    reason_code: str | None = None
    native: NativeSummary | None = None
    expert: ExpertSummary | None = None
    capabilities: RowCapabilities = Field(default_factory=RowCapabilities)


class GovernanceOverview(BaseModel):
    native: SourceStatus
    governance: SourceStatus
    items: list[GovernanceItem] = Field(default_factory=list)
    page: int
    page_size: int
    # Null whenever either source is incomplete — never a guessed count.
    total: int | None = None
    capabilities: GlobalCapabilities = Field(default_factory=GlobalCapabilities)
