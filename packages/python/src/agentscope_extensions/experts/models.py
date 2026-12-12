"""Expert and taxonomy domain models."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(UTC)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


class ExpertStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    ARCHIVED = "archived"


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
    binding_healthy: bool | None = None
    debug_url: str | None = None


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
