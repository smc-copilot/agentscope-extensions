"""Expert and taxonomy domain models."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field, computed_field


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


class ExpertView(Expert):
    binding_health: BindingHealth | None = None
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
    name: str | None = None
    description: str | None = None
    status: ExpertStatus | None = None
    category_id: str | None = None
    folder_id: str | None = None
    tag_ids: list[str] | None = None


class TaxonomyCreateRequest(BaseModel):
    name: str
    category_id: str | None = None
