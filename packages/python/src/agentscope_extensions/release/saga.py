"""Idempotent install Saga with retry, compensation, and PARTIAL (P2-C)."""

from __future__ import annotations

from dataclasses import dataclass, field

from agentscope_extensions.bundle.canonical import sha256_canonical
from agentscope_extensions.bundle.models import BundlePackage
from agentscope_extensions.clock import Clock, IdFactory, isoformat_utc, new_id, utcnow
from agentscope_extensions.exceptions import SagaError
from agentscope_extensions.release.handlers import (
    InstallContext,
    InstallHandler,
    default_handlers,
)
from agentscope_extensions.release.models import (
    INSTALL_STEPS,
    InstallSaga,
    LockedDependency,
    SagaStatus,
    SagaStep,
    StepStatus,
)
from agentscope_extensions.release.runtime import InMemoryExpertRuntime


@dataclass
class SagaStore:
    clock: Clock = utcnow
    new_id: IdFactory = new_id
    by_id: dict[str, InstallSaga] = field(default_factory=dict)
    by_key: dict[str, str] = field(default_factory=dict)

    def get(self, saga_id: str) -> InstallSaga:
        try:
            return self.by_id[saga_id]
        except KeyError as exc:
            raise SagaError(f"unknown saga {saga_id}") from exc

    def get_by_key(self, idempotency_key: str) -> InstallSaga | None:
        saga_id = self.by_key.get(idempotency_key)
        return None if saga_id is None else self.by_id[saga_id]

    def save(self, saga: InstallSaga) -> InstallSaga:
        saga.updated_at = isoformat_utc(self.clock())
        self.by_id[saga.saga_id] = saga
        self.by_key[saga.idempotency_key] = saga.saga_id
        return saga


class InstallSagaRunner:
    def __init__(
        self,
        *,
        runtime: InMemoryExpertRuntime,
        store: SagaStore | None = None,
        handlers: dict[str, InstallHandler] | None = None,
        clock: Clock = utcnow,
        new_id: IdFactory = new_id,
        max_attempts: int = 3,
    ) -> None:
        self.runtime = runtime
        self.store = store or SagaStore(clock=clock, new_id=new_id)
        self.handlers = handlers or default_handlers()
        self.clock = clock
        self.new_id = new_id
        self.max_attempts = max_attempts

    def start(
        self,
        package: BundlePackage,
        locked: tuple[LockedDependency, ...],
        *,
        actor: str,
        idempotency_key: str,
    ) -> InstallSaga:
        digest = sha256_canonical(package.bundle.unsigned_dict())
        existing = self.store.get_by_key(idempotency_key)
        if existing is not None:
            _assert_same_install_target(existing, package, digest)
            return existing
        now = isoformat_utc(self.clock())
        saga = InstallSaga(
            saga_id=self.new_id(),
            idempotency_key=idempotency_key,
            expert_id=package.bundle.expert_id,
            expert_version=package.bundle.expert_version,
            status=SagaStatus.PENDING,
            steps=[SagaStep(name=name) for name in INSTALL_STEPS],
            created_at=now,
            updated_at=now,
            max_attempts=self.max_attempts,
            rollback_evidence={
                "previous_snapshot": _snapshot_payload(
                    self.runtime, package.bundle.expert_id
                ),
                "target_bundle_sha256": digest,
            },
        )
        self.store.save(saga)
        return self.run(saga.saga_id, package, locked, actor=actor)

    def run(
        self,
        saga_id: str,
        package: BundlePackage,
        locked: tuple[LockedDependency, ...],
        *,
        actor: str,
    ) -> InstallSaga:
        saga = self.store.get(saga_id)
        _assert_same_install_target(
            saga, package, sha256_canonical(package.bundle.unsigned_dict())
        )
        if saga.status is SagaStatus.SUCCEEDED:
            return saga
        saga.status = SagaStatus.RUNNING
        context = InstallContext(
            package=package, locked=locked, runtime=self.runtime, actor=actor
        )
        succeeded = 0
        for step in saga.steps:
            if step.status is StepStatus.SUCCEEDED:
                succeeded += 1
                continue
            handler = self.handlers[step.name]
            step.status = StepStatus.RUNNING
            step.attempts += 1
            try:
                step.output = handler.execute(context)
                step.status = StepStatus.SUCCEEDED
                step.last_error = None
                succeeded += 1
            except Exception as exc:  # noqa: BLE001 — saga must record any step failure
                step.status = StepStatus.FAILED
                step.last_error = str(exc)
                saga.status = SagaStatus.PARTIAL if succeeded else SagaStatus.FAILED
                return self.store.save(saga)
        saga.status = SagaStatus.SUCCEEDED
        return self.store.save(saga)

    def retry(
        self,
        saga_id: str,
        package: BundlePackage,
        locked: tuple[LockedDependency, ...],
        *,
        actor: str,
    ) -> InstallSaga:
        saga = self.store.get(saga_id)
        _assert_same_install_target(
            saga, package, sha256_canonical(package.bundle.unsigned_dict())
        )
        if saga.status is SagaStatus.SUCCEEDED:
            return saga
        failed = [step for step in saga.steps if step.status is StepStatus.FAILED]
        if not failed:
            raise SagaError("saga has no failed step to retry")
        if failed[0].attempts >= saga.max_attempts:
            raise SagaError(
                f"step {failed[0].name} exceeded max attempts ({saga.max_attempts})"
            )
        return self.run(saga_id, package, locked, actor=actor)

    def compensate(
        self,
        saga_id: str,
        package: BundlePackage,
        locked: tuple[LockedDependency, ...],
        *,
        actor: str,
    ) -> InstallSaga:
        saga = self.store.get(saga_id)
        _assert_same_install_target(
            saga, package, sha256_canonical(package.bundle.unsigned_dict())
        )
        if saga.status is SagaStatus.SUCCEEDED:
            raise SagaError("successful saga must be rolled back via release rollback")
        context = InstallContext(
            package=package, locked=locked, runtime=self.runtime, actor=actor
        )
        for step in reversed(saga.steps):
            if step.status is not StepStatus.SUCCEEDED:
                continue
            handler = self.handlers[step.name]
            handler.compensate(context)
            step.status = StepStatus.COMPENSATED
        saga.status = SagaStatus.COMPENSATED
        return self.store.save(saga)

    def mark_step_recovered(
        self, saga_id: str, step_name: str, actor: str
    ) -> InstallSaga:
        saga = self.store.get(saga_id)
        step = saga.step(step_name)
        if step.status is not StepStatus.FAILED:
            raise SagaError(f"step {step_name} is not failed")
        step.status = StepStatus.SUCCEEDED
        step.last_error = None
        step.output = {"recovered_by": actor}
        remaining_failed = any(item.status is StepStatus.FAILED for item in saga.steps)
        saga.status = SagaStatus.PARTIAL if remaining_failed else SagaStatus.RUNNING
        return self.store.save(saga)


def _assert_same_install_target(
    saga: InstallSaga, package: BundlePackage, digest: str
) -> None:
    expected = (saga.rollback_evidence or {}).get("target_bundle_sha256")
    if saga.expert_id != package.bundle.expert_id:
        raise SagaError("idempotency key already used for a different expert")
    if saga.expert_version != package.bundle.expert_version:
        raise SagaError("idempotency key already used for a different expert version")
    if expected is not None and expected != digest:
        raise SagaError("bundle hash does not match the saga target")


def _snapshot_payload(runtime: InMemoryExpertRuntime, expert_id: str) -> dict | None:
    state = runtime.state(expert_id)
    if state.active_version is None:
        return None
    snapshot = runtime.get_snapshot(expert_id, state.active_version)
    if snapshot is None:
        return {
            "expert_id": expert_id,
            "expert_version": state.active_version,
            "config": dict(state.config),
            "dependency_refs": [item.key for item in state.dependency_refs.values()],
        }
    return {
        "expert_id": snapshot.expert_id,
        "expert_version": snapshot.expert_version,
        "bundle_sha256": snapshot.bundle_sha256,
        "dependency_refs": [item.key for item in snapshot.dependency_refs],
    }
