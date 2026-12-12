"""Evaluation runners. Live DeepEval/Promptfoo stay unconfigured unless injected."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from agentscope_extensions.bundle.canonical import sha256_canonical
from agentscope_extensions.clock import Clock, IdFactory, isoformat_utc, new_id, utcnow
from agentscope_extensions.evaluation.models import (
    EvaluationEvidence,
    EvaluationRequest,
)
from agentscope_extensions.exceptions import (
    EvaluationGateError,
    IntegrationNotConfiguredError,
)


class EvaluationAdapter(Protocol):
    name: str

    def run(self, request: EvaluationRequest) -> EvaluationEvidence: ...


@dataclass
class LocalEvaluationAdapter:
    """Deterministic in-process gate used when DeepEval/Promptfoo are unavailable."""

    datasets: dict[str, dict[str, Any]]
    clock: Clock = utcnow
    new_id: IdFactory = new_id
    name: str = "local"

    def run(self, request: EvaluationRequest) -> EvaluationEvidence:
        dataset = self.datasets.get(request.dataset_version)
        if dataset is None:
            raise KeyError(f"unknown dataset {request.dataset_version}")
        passed = _explicit_passed(dataset.get("passed"), source=self.name)
        report = {
            "tool": self.name,
            "dataset_version": request.dataset_version,
            "cases": list(dataset.get("cases") or []),
            "passed": passed,
            "score": dataset.get("score", 1.0 if passed else 0.0),
            "expert_id": request.expert_id,
            "expert_version": request.expert_version,
            "bundle_sha256": request.bundle_sha256,
        }
        return EvaluationEvidence(
            evidence_id=self.new_id(),
            expert_id=request.expert_id,
            expert_version=request.expert_version,
            bundle_sha256=request.bundle_sha256,
            dataset_version=request.dataset_version,
            tool=self.name,
            report=report,
            report_sha256=sha256_canonical(report),
            passed=passed,
            created_at=isoformat_utc(self.clock()),
            langfuse_trace_id=request.langfuse_trace_id,
        )


@dataclass
class ExternalEvaluationAdapter:
    """DeepEval / Promptfoo adapter. Live runs require an injected runner."""

    name: str
    runner: Callable[[EvaluationRequest], dict[str, Any]] | None = None
    clock: Clock = utcnow
    new_id: IdFactory = new_id

    def run(self, request: EvaluationRequest) -> EvaluationEvidence:
        if self.runner is None:
            raise IntegrationNotConfiguredError(
                f"{self.name} live runner is not configured; execution was not verified"
            )
        raw = self.runner(request)
        report = dict(raw)
        report.setdefault("tool", self.name)
        report.setdefault("bundle_sha256", request.bundle_sha256)
        passed = _explicit_passed(report.get("passed"), source=self.name)
        return EvaluationEvidence(
            evidence_id=str(report.get("evidence_id") or self.new_id()),
            expert_id=request.expert_id,
            expert_version=request.expert_version,
            bundle_sha256=request.bundle_sha256,
            dataset_version=request.dataset_version,
            tool=self.name,
            report=report,
            report_sha256=sha256_canonical(report),
            passed=passed,
            created_at=isoformat_utc(self.clock()),
            langfuse_trace_id=request.langfuse_trace_id
            or report.get("langfuse_trace_id"),
        )


def _explicit_passed(value: Any, *, source: str) -> bool:
    if value is True:
        return True
    if value is False:
        return False
    raise EvaluationGateError(
        f"{source} evaluation did not declare an explicit boolean passed flag"
    )


def deepeval_adapter(
    runner: Callable[[EvaluationRequest], dict[str, Any]] | None = None,
) -> ExternalEvaluationAdapter:
    return ExternalEvaluationAdapter(name="deepeval", runner=runner)


def promptfoo_adapter(
    runner: Callable[[EvaluationRequest], dict[str, Any]] | None = None,
) -> ExternalEvaluationAdapter:
    return ExternalEvaluationAdapter(name="promptfoo", runner=runner)
