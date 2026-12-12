"""Release evaluation gate: evidence must pass and bind to the version (P2-D)."""

from __future__ import annotations

from dataclasses import dataclass

from agentscope_extensions.evaluation.models import EvaluationEvidence
from agentscope_extensions.evaluation.store import InMemoryEvaluationStore
from agentscope_extensions.exceptions import EvaluationGateError


@dataclass
class EvaluationGate:
    store: InMemoryEvaluationStore

    def attach(self, evidence: EvaluationEvidence) -> EvaluationEvidence:
        return self.store.put(evidence)

    def require_for_release(
        self,
        *,
        expert_id: str,
        expert_version: str,
        bundle_sha256: str,
    ) -> EvaluationEvidence:
        evidence = self.store.for_version(expert_id, expert_version)
        if evidence is None:
            raise EvaluationGateError(
                f"no evaluation evidence bound to {expert_id}@{expert_version}"
            )
        if evidence.expert_id != expert_id or evidence.expert_version != expert_version:
            raise EvaluationGateError(
                "evaluation evidence is bound to a different version"
            )
        if evidence.bundle_sha256 != bundle_sha256:
            raise EvaluationGateError(
                "evaluation evidence bundle hash does not match the released version"
            )
        if not evidence.passed:
            raise EvaluationGateError("evaluation evidence did not pass the gate")
        return evidence
