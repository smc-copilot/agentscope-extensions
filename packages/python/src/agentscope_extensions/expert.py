"""Composition root for expert asset management (plan §8, G3)."""

from __future__ import annotations

from dataclasses import dataclass, replace

from agentscope_extensions.bundle.canonical import sha256_canonical
from agentscope_extensions.bundle.service import BundleService
from agentscope_extensions.bundle.signing import Ed25519Signer, SignatureVerifier
from agentscope_extensions.clock import Clock, IdFactory, new_id, utcnow
from agentscope_extensions.evaluation.adapters import (
    EvaluationAdapter,
    LocalEvaluationAdapter,
)
from agentscope_extensions.evaluation.gate import EvaluationGate
from agentscope_extensions.evaluation.models import (
    EvaluationEvidence,
    EvaluationRequest,
)
from agentscope_extensions.evaluation.store import InMemoryEvaluationStore
from agentscope_extensions.exceptions import EvaluationGateError, ReleaseStateError
from agentscope_extensions.release.audit import InMemoryAuditLog
from agentscope_extensions.release.catalog import (
    InMemoryResourceCatalog,
    ResourceCatalog,
)
from agentscope_extensions.release.dependencies import lock_dependencies
from agentscope_extensions.release.handlers import InstallHandler
from agentscope_extensions.release.manager import ReleaseManager
from agentscope_extensions.release.models import (
    ExpertVersion,
    InstallSaga,
    VersionDiff,
    VersionStatus,
)
from agentscope_extensions.release.runtime import InMemoryExpertRuntime
from agentscope_extensions.release.saga import InstallSagaRunner, SagaStore
from agentscope_extensions.release.store import InMemoryReleaseStore

FROZEN_STATUSES = frozenset({VersionStatus.PUBLISHED, VersionStatus.DEPRECATED})

PRODUCTION_RUNTIME = "2.0.13"


@dataclass
class ExpertManagement:
    """In-process expert governance used by tests and local environments."""

    bundles: BundleService
    releases: ReleaseManager
    catalog: ResourceCatalog
    runtime: InMemoryExpertRuntime
    audit: InMemoryAuditLog
    evaluations: InMemoryEvaluationStore
    adapters: dict[str, EvaluationAdapter]
    signer: Ed25519Signer
    verifier: SignatureVerifier

    def create_draft(
        self, manifest: dict, files: dict[str, bytes], actor: str
    ) -> ExpertVersion:
        package = self.bundles.build(manifest, files)
        return self.releases.create_draft(package, actor)

    def sign(self, expert_id: str, expert_version: str, actor: str) -> ExpertVersion:
        record = self.releases.store.get(expert_id, expert_version)
        if record.status is not VersionStatus.DRAFT:
            raise ReleaseStateError(
                f"cannot sign from {record.status.value}; only drafts can be signed"
            )
        package = self.releases.store.package(expert_id, expert_version)
        signed = self.bundles.sign(package, self.signer)
        updated = replace(
            record, bundle_sha256=sha256_canonical(signed.bundle.unsigned_dict())
        )
        self.releases.store.put(updated, signed)
        self.audit.record(
            expert_id=expert_id,
            expert_version=expert_version,
            actor=actor,
            action="sign",
            from_status=record.status,
            to_status=record.status,
            details={"key_id": self.signer.key_id},
        )
        return updated

    def export(self, expert_id: str, expert_version: str) -> bytes:
        return self.bundles.export(
            self.releases.store.package(expert_id, expert_version)
        )

    def import_bundle(self, archive: bytes, actor: str) -> ExpertVersion:
        package = self.bundles.import_archive(archive, require_signature=True)
        report = lock_dependencies(package.bundle, self.catalog)
        if not report.ok:
            from agentscope_extensions.exceptions import DependencyError

            raise DependencyError("import preflight failed", issues=list(report.issues))
        return self.releases.create_draft(package, actor)

    def submit_for_approval(
        self, expert_id: str, expert_version: str, actor: str
    ) -> ExpertVersion:
        return self.releases.submit_for_approval(expert_id, expert_version, actor)

    def approve(
        self, expert_id: str, expert_version: str, actor: str, reason: str = ""
    ) -> ExpertVersion:
        return self.releases.approve(expert_id, expert_version, actor, reason)

    def reject(
        self, expert_id: str, expert_version: str, actor: str, reason: str
    ) -> ExpertVersion:
        return self.releases.reject(expert_id, expert_version, actor, reason)

    def evaluate(
        self,
        expert_id: str,
        expert_version: str,
        *,
        dataset_version: str,
        tool: str = "local",
        langfuse_trace_id: str | None = None,
    ) -> EvaluationEvidence:
        record = self.releases.store.get(expert_id, expert_version)
        if record.status in FROZEN_STATUSES:
            raise ReleaseStateError("cannot evaluate a published or deprecated version")
        package = self.releases.store.package(expert_id, expert_version)
        digest = sha256_canonical(package.bundle.unsigned_dict())
        if digest != record.bundle_sha256:
            raise EvaluationGateError(
                "stored bundle hash does not match the package being evaluated"
            )
        adapter = self.adapters.get(tool)
        if adapter is None:
            raise EvaluationGateError(f"unknown evaluation tool {tool}")
        request = EvaluationRequest(
            expert_id=expert_id,
            expert_version=expert_version,
            bundle_sha256=digest,
            dataset_version=dataset_version,
            tool=tool,
            langfuse_trace_id=langfuse_trace_id,
        )
        evidence = adapter.run(request)
        if evidence.bundle_sha256 != digest:
            raise EvaluationGateError(
                "evaluation evidence bundle hash does not match the evaluated version"
            )
        stored = self.releases.gate.attach(evidence)
        updated = replace(record, evaluation_evidence_id=stored.evidence_id)
        self.releases.store.put(updated, package)
        self.audit.record(
            expert_id=expert_id,
            expert_version=expert_version,
            actor="evaluation",
            action="evaluate",
            from_status=record.status,
            to_status=record.status,
            details={
                "evidence_id": stored.evidence_id,
                "bundle_sha256": stored.bundle_sha256,
                "passed": stored.passed,
                "tool": tool,
            },
        )
        return stored

    def publish(
        self,
        expert_id: str,
        expert_version: str,
        actor: str,
        *,
        idempotency_key: str,
    ) -> tuple[ExpertVersion, InstallSaga]:
        return self.releases.publish(
            expert_id, expert_version, actor, idempotency_key=idempotency_key
        )

    def retry_install(
        self, expert_id: str, expert_version: str, actor: str
    ) -> tuple[ExpertVersion, InstallSaga]:
        return self.releases.retry_install(expert_id, expert_version, actor)

    def compensate_install(
        self, expert_id: str, expert_version: str, actor: str
    ) -> tuple[ExpertVersion, InstallSaga]:
        return self.releases.compensate_install(expert_id, expert_version, actor)

    def rollback(
        self, expert_id: str, target_version: str, actor: str, reason: str = ""
    ) -> ExpertVersion:
        return self.releases.rollback(expert_id, target_version, actor, reason)

    def diff(self, expert_id: str, from_version: str, to_version: str) -> VersionDiff:
        return self.releases.diff(expert_id, from_version, to_version)

    def bind_session(self, expert_id: str, session_id: str) -> str:
        return self.releases.bind_session(expert_id, session_id)


def create_expert_management(
    *,
    catalog: InMemoryResourceCatalog | None = None,
    signer: Ed25519Signer | None = None,
    adapters: dict[str, EvaluationAdapter] | None = None,
    handlers: dict[str, InstallHandler] | None = None,
    clock: Clock = utcnow,
    new_id_factory: IdFactory = new_id,
    runtime_version: str = PRODUCTION_RUNTIME,
) -> ExpertManagement:
    verifier = SignatureVerifier()
    signer = signer or Ed25519Signer.generate(clock=clock)
    verifier.register_signer(signer)
    bundles = BundleService(verifier=verifier, clock=clock)
    catalog = catalog or InMemoryResourceCatalog(runtime_version=runtime_version)
    store = InMemoryReleaseStore()
    audit = InMemoryAuditLog(clock=clock, new_id=new_id_factory)
    runtime = InMemoryExpertRuntime(clock=clock)
    evaluations = InMemoryEvaluationStore()
    gate = EvaluationGate(store=evaluations)
    saga = InstallSagaRunner(
        runtime=runtime,
        store=SagaStore(clock=clock, new_id=new_id_factory),
        handlers=handlers,
        clock=clock,
        new_id=new_id_factory,
    )
    releases = ReleaseManager(
        bundles=bundles,
        catalog=catalog,
        store=store,
        audit=audit,
        saga=saga,
        runtime=runtime,
        gate=gate,
        clock=clock,
    )
    local = LocalEvaluationAdapter(
        datasets={
            "legal-eval-2026.11": {
                "passed": True,
                "score": 0.91,
                "cases": [{"id": "intake", "passed": True}],
            }
        },
        clock=clock,
        new_id=new_id_factory,
    )
    merged_adapters: dict[str, EvaluationAdapter] = {"local": local}
    if adapters:
        merged_adapters.update(adapters)
    return ExpertManagement(
        bundles=bundles,
        releases=releases,
        catalog=catalog,
        runtime=runtime,
        audit=audit,
        evaluations=evaluations,
        adapters=merged_adapters,
        signer=signer,
        verifier=verifier,
    )
