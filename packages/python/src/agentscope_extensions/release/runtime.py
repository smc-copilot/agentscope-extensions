"""In-memory expert runtime snapshots used by Saga install and rollback."""

from __future__ import annotations

from dataclasses import dataclass, field

from agentscope_extensions.clock import Clock, isoformat_utc, utcnow
from agentscope_extensions.release.models import (
    ExpertRuntimeState,
    LockedDependency,
    VersionSnapshot,
)


@dataclass
class InMemoryExpertRuntime:
    clock: Clock = utcnow
    states: dict[str, ExpertRuntimeState] = field(default_factory=dict)
    snapshots: dict[tuple[str, str], VersionSnapshot] = field(default_factory=dict)

    def state(self, expert_id: str) -> ExpertRuntimeState:
        return self.states.setdefault(
            expert_id, ExpertRuntimeState(expert_id=expert_id)
        )

    def capture_snapshot(
        self,
        *,
        expert_id: str,
        expert_version: str,
        bundle_sha256: str,
        config: dict,
        dependency_refs: tuple[LockedDependency, ...],
    ) -> VersionSnapshot:
        snapshot = VersionSnapshot(
            expert_id=expert_id,
            expert_version=expert_version,
            bundle_sha256=bundle_sha256,
            config=dict(config),
            dependency_refs=dependency_refs,
            captured_at=isoformat_utc(self.clock()),
        )
        self.snapshots[(expert_id, expert_version)] = snapshot
        return snapshot

    def get_snapshot(
        self, expert_id: str, expert_version: str
    ) -> VersionSnapshot | None:
        return self.snapshots.get((expert_id, expert_version))

    def apply_activation(
        self,
        *,
        expert_id: str,
        expert_version: str,
        config: dict,
        dependency_refs: tuple[LockedDependency, ...],
        step_name: str,
        step_output: dict,
    ) -> ExpertRuntimeState:
        state = self.state(expert_id)
        previous = state.active_version
        if previous and previous != expert_version:
            state.protected_sessions.setdefault(previous, set())
        state.active_version = expert_version
        state.config = dict(config)
        state.dependency_refs = {item.key: item for item in dependency_refs}
        state.applied_steps[step_name] = dict(step_output)
        return state

    def record_step(self, expert_id: str, step_name: str, output: dict) -> None:
        self.state(expert_id).applied_steps[step_name] = dict(output)

    def drop_step(self, expert_id: str, step_name: str) -> None:
        self.state(expert_id).applied_steps.pop(step_name, None)

    def restore_snapshot(self, snapshot: VersionSnapshot) -> ExpertRuntimeState:
        state = self.state(snapshot.expert_id)
        outgoing = state.active_version
        if outgoing and outgoing != snapshot.expert_version:
            state.protected_sessions.setdefault(outgoing, set())
        state.active_version = snapshot.expert_version
        state.config = dict(snapshot.config)
        state.dependency_refs = {item.key: item for item in snapshot.dependency_refs}
        state.applied_steps["activate_expert"] = {
            "restored_from": snapshot.expert_version
        }
        return state

    def bind_session(self, expert_id: str, session_id: str, version: str) -> None:
        state = self.state(expert_id)
        state.protected_sessions.setdefault(version, set()).add(session_id)
