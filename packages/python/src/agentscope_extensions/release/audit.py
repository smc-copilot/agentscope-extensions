"""Append-only release audit log (plan §8.3 发布审批和审计)."""

from __future__ import annotations

from dataclasses import dataclass, field

from agentscope_extensions.clock import Clock, IdFactory, isoformat_utc, new_id, utcnow
from agentscope_extensions.release.models import AuditEvent, VersionStatus


@dataclass
class InMemoryAuditLog:
    clock: Clock = utcnow
    new_id: IdFactory = new_id
    events: list[AuditEvent] = field(default_factory=list)

    def record(
        self,
        *,
        expert_id: str,
        expert_version: str,
        actor: str,
        action: str,
        from_status: VersionStatus | str | None,
        to_status: VersionStatus | str | None,
        reason: str = "",
        details: dict | None = None,
    ) -> AuditEvent:
        event = AuditEvent(
            event_id=self.new_id(),
            expert_id=expert_id,
            expert_version=expert_version,
            actor=actor,
            action=action,
            from_status=None if from_status is None else str(from_status),
            to_status=None if to_status is None else str(to_status),
            at=isoformat_utc(self.clock()),
            reason=reason,
            details=dict(details or {}),
        )
        self.events.append(event)
        return event

    def for_expert(
        self, expert_id: str, expert_version: str | None = None
    ) -> list[AuditEvent]:
        result = [item for item in self.events if item.expert_id == expert_id]
        if expert_version is not None:
            result = [item for item in result if item.expert_version == expert_version]
        return list(result)
