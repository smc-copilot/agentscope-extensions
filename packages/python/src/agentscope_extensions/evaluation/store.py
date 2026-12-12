"""In-memory evaluation evidence archive."""

from __future__ import annotations

from dataclasses import dataclass, field

from agentscope_extensions.evaluation.models import EvaluationEvidence


@dataclass
class InMemoryEvaluationStore:
    by_id: dict[str, EvaluationEvidence] = field(default_factory=dict)
    by_version: dict[tuple[str, str], str] = field(default_factory=dict)

    def put(self, evidence: EvaluationEvidence) -> EvaluationEvidence:
        self.by_id[evidence.evidence_id] = evidence
        self.by_version[(evidence.expert_id, evidence.expert_version)] = (
            evidence.evidence_id
        )
        return evidence

    def get(self, evidence_id: str) -> EvaluationEvidence | None:
        return self.by_id.get(evidence_id)

    def for_version(
        self, expert_id: str, expert_version: str
    ) -> EvaluationEvidence | None:
        evidence_id = self.by_version.get((expert_id, expert_version))
        return None if evidence_id is None else self.by_id[evidence_id]
