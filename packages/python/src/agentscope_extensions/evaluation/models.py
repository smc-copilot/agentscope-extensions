"""Evaluation evidence bound to a specific expert version (P2-D)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class EvaluationRequest:
    expert_id: str
    expert_version: str
    bundle_sha256: str
    dataset_version: str
    tool: str
    langfuse_trace_id: str | None = None


@dataclass(frozen=True)
class EvaluationEvidence:
    evidence_id: str
    expert_id: str
    expert_version: str
    bundle_sha256: str
    dataset_version: str
    tool: str
    report: dict[str, Any]
    report_sha256: str
    passed: bool
    created_at: str
    langfuse_trace_id: str | None = None
    extras: dict[str, Any] = field(default_factory=dict)
