"""Expert version lifecycle: draft, approval, publish, rollback (P2-C)."""

from __future__ import annotations

from dataclasses import replace

from agentscope_extensions.bundle.canonical import sha256_canonical
from agentscope_extensions.bundle.models import BundlePackage
from agentscope_extensions.bundle.service import BundleService
from agentscope_extensions.clock import Clock, isoformat_utc, utcnow
from agentscope_extensions.evaluation.gate import EvaluationGate
from agentscope_extensions.exceptions import ReleaseStateError, SagaError
from agentscope_extensions.release.audit import InMemoryAuditLog
from agentscope_extensions.release.catalog import ResourceCatalog
from agentscope_extensions.release.dependencies import assert_dependencies_ready
from agentscope_extensions.release.diff import diff_bundles
from agentscope_extensions.release.models import (
    ExpertVersion,
    InstallSaga,
    LockedDependency,
    VersionDiff,
    VersionStatus,
)
from agentscope_extensions.release.runtime import InMemoryExpertRuntime
from agentscope_extensions.release.saga import InstallSagaRunner
from agentscope_extensions.release.store import InMemoryReleaseStore

ALLOWED = {
    (VersionStatus.DRAFT, VersionStatus.VALIDATING),
    (VersionStatus.VALIDATING, VersionStatus.PENDING_APPROVAL),
    (VersionStatus.VALIDATING, VersionStatus.DRAFT),
    (VersionStatus.PENDING_APPROVAL, VersionStatus.APPROVED),
    (VersionStatus.PENDING_APPROVAL, VersionStatus.DRAFT),
    (VersionStatus.APPROVED, VersionStatus.PUBLISHED),
    (VersionStatus.PUBLISHED, VersionStatus.DEPRECATED),
}


class ReleaseManager:
    def __init__(
        self,
        *,
        bundles: BundleService,
        catalog: ResourceCatalog,
        store: InMemoryReleaseStore,
        audit: InMemoryAuditLog,
        saga: InstallSagaRunner,
        runtime: InMemoryExpertRuntime,
        gate: EvaluationGate,
        clock: Clock = utcnow,
    ) -> None:
        self.bundles = bundles
        self.catalog = catalog
        self.store = store
        self.audit = audit
        self.saga = saga
        self.runtime = runtime
        self.gate = gate
        self.clock = clock

    def create_draft(self, package: BundlePackage, actor: str) -> ExpertVersion:
        self.bundles.validate(package, require_signature=False)
        key = (package.bundle.expert_id, package.bundle.expert_version)
        if key in self.store.versions:
            raise ReleaseStateError(
                f"{package.bundle.expert_id}@"
                f"{package.bundle.expert_version} already exists"
            )
        record = ExpertVersion(
            expert_id=package.bundle.expert_id,
            expert_version=package.bundle.expert_version,
            status=VersionStatus.DRAFT,
            bundle_sha256=sha256_canonical(package.bundle.unsigned_dict()),
            created_at=isoformat_utc(self.clock()),
            updated_at=isoformat_utc(self.clock()),
        )
        self.store.put(record, package)
        self.audit.record(
            expert_id=record.expert_id,
            expert_version=record.expert_version,
            actor=actor,
            action="create_draft",
            from_status=None,
            to_status=record.status,
        )
        return record

    def submit_for_approval(
        self, expert_id: str, expert_version: str, actor: str
    ) -> ExpertVersion:
        record, package = self._get(expert_id, expert_version)
        validating = self._transition(
            record, VersionStatus.VALIDATING, actor, "validate"
        )
        try:
            self.bundles.validate(package, require_signature=True)
            locked = assert_dependencies_ready(package.bundle, self.catalog)
        except Exception as exc:
            issues = getattr(exc, "issues", None)
            reason = str(exc)
            if issues:
                reason = f"{reason}: {'; '.join(issues)}"
            self._transition(
                validating,
                VersionStatus.DRAFT,
                actor,
                "validation_failed",
                reason=reason,
            )
            raise ReleaseStateError(reason) from exc
        pending = self._transition(
            validating,
            VersionStatus.PENDING_APPROVAL,
            actor,
            "submit_for_approval",
            details={"locked": [item.key for item in locked]},
        )
        return pending

    def approve(
        self, expert_id: str, expert_version: str, actor: str, reason: str = ""
    ) -> ExpertVersion:
        record, _package = self._get(expert_id, expert_version)
        approved = self._transition(
            record, VersionStatus.APPROVED, actor, "approve", reason=reason
        )
        approved.approved_by = actor
        approved.updated_at = isoformat_utc(self.clock())
        self.store.put(approved, self.store.package(expert_id, expert_version))
        return approved

    def reject(
        self, expert_id: str, expert_version: str, actor: str, reason: str
    ) -> ExpertVersion:
        record, _package = self._get(expert_id, expert_version)
        return self._transition(
            record, VersionStatus.DRAFT, actor, "reject", reason=reason
        )

    def publish(
        self,
        expert_id: str,
        expert_version: str,
        actor: str,
        *,
        idempotency_key: str,
    ) -> tuple[ExpertVersion, InstallSaga]:
        record, package = self._get(expert_id, expert_version)
        existing = self.saga.store.get_by_key(idempotency_key)
        if (
            record.status is VersionStatus.PUBLISHED
            and existing is not None
            and existing.expert_id == expert_id
            and existing.expert_version == expert_version
        ):
            expected = (existing.rollback_evidence or {}).get("target_bundle_sha256")
            if expected is not None and expected != record.bundle_sha256:
                raise SagaError("idempotency key already used for a different bundle")
            return record, existing
        if record.status is not VersionStatus.APPROVED:
            raise ReleaseStateError(
                f"cannot publish from {record.status.value}; approval is required"
            )
        self.bundles.validate(package, require_signature=True)
        locked = assert_dependencies_ready(package.bundle, self.catalog)
        evidence = self.gate.require_for_release(
            expert_id=expert_id,
            expert_version=expert_version,
            bundle_sha256=record.bundle_sha256,
        )
        record.evaluation_evidence_id = evidence.evidence_id
        saga = self.saga.start(
            package, locked, actor=actor, idempotency_key=idempotency_key
        )
        record.install_saga_id = saga.saga_id
        if saga.status.value != "succeeded":
            self.store.put(record, package)
            self.audit.record(
                expert_id=expert_id,
                expert_version=expert_version,
                actor=actor,
                action="publish_blocked_by_saga",
                from_status=record.status,
                to_status=record.status,
                reason=saga.status.value,
                details={"saga_id": saga.saga_id},
            )
            return record, saga
        published = self._finish_publish(record, package, locked, actor)
        return published, saga

    def retry_install(
        self, expert_id: str, expert_version: str, actor: str
    ) -> tuple[ExpertVersion, InstallSaga]:
        record, package = self._get(expert_id, expert_version)
        if record.install_saga_id is None:
            raise SagaError("no install saga to retry")
        locked = assert_dependencies_ready(package.bundle, self.catalog)
        saga = self.saga.retry(record.install_saga_id, package, locked, actor=actor)
        if saga.status.value == "succeeded" and record.status is VersionStatus.APPROVED:
            record = self._finish_publish(record, package, locked, actor)
        return record, saga

    def compensate_install(
        self, expert_id: str, expert_version: str, actor: str
    ) -> tuple[ExpertVersion, InstallSaga]:
        record, package = self._get(expert_id, expert_version)
        if record.install_saga_id is None:
            raise SagaError("no install saga to compensate")
        locked = tuple(
            self.runtime.state(expert_id).dependency_refs.values()
        ) or assert_dependencies_ready(package.bundle, self.catalog)
        saga = self.saga.compensate(
            record.install_saga_id, package, locked, actor=actor
        )
        self.audit.record(
            expert_id=expert_id,
            expert_version=expert_version,
            actor=actor,
            action="compensate_install",
            from_status=record.status,
            to_status=record.status,
            details={"saga_id": saga.saga_id},
        )
        return record, saga

    def rollback(
        self, expert_id: str, target_version: str, actor: str, reason: str = ""
    ) -> ExpertVersion:
        target = self.store.get(expert_id, target_version)
        if target.status is not VersionStatus.PUBLISHED:
            raise ReleaseStateError("rollback target must be a published version")
        snapshot = self.runtime.get_snapshot(expert_id, target_version)
        if snapshot is None:
            raise ReleaseStateError(
                f"no rollback snapshot for {expert_id}@{target_version}"
            )
        current = self.store.current_version(expert_id)
        restored = self.runtime.restore_snapshot(snapshot)
        self.store.set_current(expert_id, target_version)
        self.audit.record(
            expert_id=expert_id,
            expert_version=target_version,
            actor=actor,
            action="rollback",
            from_status=current,
            to_status=target_version,
            reason=reason,
            details={
                "restored_config_version": restored.active_version,
                "dependency_refs": [item.key for item in snapshot.dependency_refs],
                "bundle_sha256": snapshot.bundle_sha256,
            },
        )
        return target

    def deprecate(
        self, expert_id: str, expert_version: str, actor: str
    ) -> ExpertVersion:
        record, _package = self._get(expert_id, expert_version)
        return self._transition(record, VersionStatus.DEPRECATED, actor, "deprecate")

    def diff(self, expert_id: str, from_version: str, to_version: str) -> VersionDiff:
        left = self.store.package(expert_id, from_version).bundle
        right = self.store.package(expert_id, to_version).bundle
        return diff_bundles(left, right)

    def bind_session(self, expert_id: str, session_id: str) -> str:
        current = self.store.current_version(expert_id)
        if current is None:
            raise ReleaseStateError(f"expert {expert_id} has no published version")
        self.runtime.bind_session(expert_id, session_id, current)
        return current

    def _finish_publish(
        self,
        record: ExpertVersion,
        package: BundlePackage,
        locked: tuple[LockedDependency, ...],
        actor: str,
    ) -> ExpertVersion:
        published = self._transition(record, VersionStatus.PUBLISHED, actor, "publish")
        published.published_at = isoformat_utc(self.clock())
        self.store.put(published, package)
        self.store.set_current(published.expert_id, published.expert_version)
        self.runtime.capture_snapshot(
            expert_id=published.expert_id,
            expert_version=published.expert_version,
            bundle_sha256=published.bundle_sha256,
            config=package.bundle.unsigned_dict(),
            dependency_refs=locked,
        )
        return published

    def _get(
        self, expert_id: str, expert_version: str
    ) -> tuple[ExpertVersion, BundlePackage]:
        return (
            self.store.get(expert_id, expert_version),
            self.store.package(expert_id, expert_version),
        )

    def _transition(
        self,
        record: ExpertVersion,
        new_status: VersionStatus,
        actor: str,
        action: str,
        reason: str = "",
        details: dict | None = None,
    ) -> ExpertVersion:
        pair = (record.status, new_status)
        if pair not in ALLOWED:
            raise ReleaseStateError(
                f"cannot move {record.expert_id}@{record.expert_version} "
                f"from {record.status.value} to {new_status.value}"
            )
        updated = replace(
            record,
            status=new_status,
            updated_at=isoformat_utc(self.clock()),
        )
        package = self.store.package(record.expert_id, record.expert_version)
        self.store.put(updated, package)
        self.audit.record(
            expert_id=record.expert_id,
            expert_version=record.expert_version,
            actor=actor,
            action=action,
            from_status=record.status,
            to_status=new_status,
            reason=reason,
            details=details,
        )
        return updated
