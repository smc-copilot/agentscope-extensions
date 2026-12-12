"""Local verification of development plan V1.0 §8.3 / G3 acceptance items."""

from __future__ import annotations

from dataclasses import replace

import pytest
from tests.unit.expert_fixtures import populated_catalog, sample_files, sample_manifest

from agentscope_extensions.bundle.models import BundlePackage
from agentscope_extensions.evaluation.adapters import LocalEvaluationAdapter
from agentscope_extensions.exceptions import (
    BundleValidationError,
    DependencyError,
    EvaluationGateError,
    ReleaseStateError,
    SagaError,
    SecretDetectedError,
)
from agentscope_extensions.expert import create_expert_management
from agentscope_extensions.release.handlers import (
    MemoryInstallHandler,
    default_handlers,
)
from agentscope_extensions.release.models import SagaStatus, VersionStatus

pytestmark = pytest.mark.unit


def _ready_service(**kwargs):
    return create_expert_management(catalog=populated_catalog(), **kwargs)


def _draft_and_sign(service, actor="alice", **manifest_kwargs):
    record = service.create_draft(
        sample_manifest(**manifest_kwargs), sample_files(), actor
    )
    return service.sign(record.expert_id, record.expert_version, actor)


def _release(service, expert_id: str, version: str, actor: str, key: str):
    service.submit_for_approval(expert_id, version, actor)
    service.approve(expert_id, version, actor, reason="ok")
    service.evaluate(expert_id, version, dataset_version="legal-eval-2026.11")
    return service.publish(expert_id, version, actor, idempotency_key=key)


def test_bundle_validate_sign_import_export() -> None:
    service = _ready_service()
    signed = _draft_and_sign(service)
    package = service.releases.store.package(signed.expert_id, signed.expert_version)
    report = service.bundles.validate(package, require_signature=True)
    assert report.ok
    assert report.signed
    archive = service.export(signed.expert_id, signed.expert_version)
    other = _ready_service()
    other.verifier.register_signer(service.signer)
    imported = other.import_bundle(archive, "bob")
    assert imported.expert_id == signed.expert_id
    roundtrip = other.releases.store.package(
        imported.expert_id, imported.expert_version
    )
    assert roundtrip.bundle.signature is not None
    assert roundtrip.files == package.files
    assert roundtrip.bundle.unsigned_dict() == package.bundle.unsigned_dict()


def test_dependency_versions_are_traceable() -> None:
    service = _ready_service()
    signed = _draft_and_sign(service)
    package = service.releases.store.package(signed.expert_id, signed.expert_version)
    from agentscope_extensions.release.dependencies import lock_dependencies

    report = lock_dependencies(package.bundle, service.catalog)
    assert report.ok
    locked = {item.key: item for item in report.locked}
    assert "skill:contract-review@3.1.0" in locked
    skill = locked["skill:contract-review@3.1.0"]
    assert skill.sha256
    assert skill.source == "skillhub://contract-review@3.1.0"
    assert locked["mcp:erp-query@1.0.4"].version == "1.0.4"
    assert locked["weknora:legal-cn@2026.11.01"].version == "2026.11.01"
    assert locked[
        "sandbox_image:ghcr.io/example/legal-sandbox@" + package.bundle.sandbox.digest
    ]


def test_secrets_are_rejected() -> None:
    service = _ready_service()
    manifest = sample_manifest()
    manifest["api_key"] = "sk-this-must-never-ship"
    with pytest.raises(SecretDetectedError):
        service.create_draft(manifest, sample_files(), "alice")
    files = sample_files()
    files["sops/MEMORY.md"] = b"personal notes"
    with pytest.raises(SecretDetectedError):
        service.create_draft(sample_manifest(), files, "alice")
    files = sample_files()
    files["sops/intake.md"] = b"endpoint uses Bearer supersecret-token-value"
    with pytest.raises(SecretDetectedError):
        service.create_draft(sample_manifest(), files, "alice")
    host = sample_manifest()
    host["description"] = "reads /home/employee/.ssh/id_rsa"
    with pytest.raises(SecretDetectedError):
        service.create_draft(host, sample_files(), "alice")
    credential_url = sample_manifest()
    credential_url["description"] = "callback https://user:pass@example.com/hooks"
    with pytest.raises(SecretDetectedError) as err:
        service.create_draft(credential_url, sample_files(), "alice")
    assert any("url_credentials" in issue for issue in err.value.issues)
    query_url = sample_manifest()
    query_url["source"]["repository"] = "https://example.com/repo.git?api_key=secret"
    with pytest.raises(SecretDetectedError) as err:
        service.create_draft(query_url, sample_files(), "alice")
    assert any("url_credentials" in issue for issue in err.value.issues)
    encoded = sample_manifest()
    encoded["description"] = "callback https://user%3Apass@example.com/hooks"
    with pytest.raises(SecretDetectedError) as err:
        service.create_draft(encoded, sample_files(), "alice")
    assert any("url_credentials" in issue for issue in err.value.issues)
    encoded_host = sample_manifest()
    encoded_host["source"]["repository"] = (
        "https://user%3Asecret%40example.com/repo.git"
    )
    with pytest.raises(SecretDetectedError) as err:
        service.create_draft(encoded_host, sample_files(), "alice")
    assert any("url_credentials" in issue for issue in err.value.issues)
    for url in (
        "postgres://user:pass@localhost/db",
        "redis://:secret@localhost:6379/0",
        "ssh://git:token@github.com/org/repo.git",
        "git+https://user:pass@github.com/org/repo.git",
    ):
        embedded = sample_manifest()
        embedded["description"] = f"connect {url}"
        with pytest.raises(SecretDetectedError) as err:
            service.create_draft(embedded, sample_files(), "alice")
        assert any("url_credentials" in issue for issue in err.value.issues)
    user_only = sample_manifest()
    user_only["description"] = "docs at https://user@example.com/readme"
    service.create_draft(user_only, sample_files(), "alice")
    nested_query = sample_manifest()
    nested_query["description"] = (
        "https://user@example.com/?next=https://evil:pw@inner.example/x"
    )
    with pytest.raises(SecretDetectedError) as err:
        service.create_draft(nested_query, sample_files(), "alice")
    assert any("url_credentials" in issue for issue in err.value.issues)
    nested_path = sample_manifest()
    nested_path["description"] = "https://example.com/https://user:pass@evil.example/"
    with pytest.raises(SecretDetectedError) as err:
        service.create_draft(nested_path, sample_files(), "alice")
    assert any("url_credentials" in issue for issue in err.value.issues)
    glued = sample_manifest()
    glued["description"] = "https://example.comhttps://user:pass@evil.example/"
    with pytest.raises(SecretDetectedError) as err:
        service.create_draft(glued, sample_files(), "alice")
    assert any("url_credentials" in issue for issue in err.value.issues)
    deep = sample_manifest()
    deep["description"] = (
        "https://a.example/?n=https://b.example/?n=https://c.example/"
        "?n=https://d.example/?n=https://e.example/?n=https://user:pass@z.example/"
    )
    with pytest.raises(SecretDetectedError) as err:
        service.create_draft(deep, sample_files(), "alice")
    assert any("url_credentials" in issue for issue in err.value.issues)
    encoded_slash = sample_manifest()
    encoded_slash["description"] = (
        "https://example.com/%2F%2Fuser%3Apass%40evil.example/"
    )
    with pytest.raises(SecretDetectedError) as err:
        service.create_draft(encoded_slash, sample_files(), "alice")
    assert any("url_credentials" in issue for issue in err.value.issues)
    slash_password = sample_manifest()
    slash_password["description"] = "https://user%3Ap%2Fss@example.com/"
    with pytest.raises(SecretDetectedError) as err:
        service.create_draft(slash_password, sample_files(), "alice")
    assert any("url_credentials" in issue for issue in err.value.issues)
    for query_name in ("secret_key", "db_password", "x-api-key"):
        query_name_url = sample_manifest()
        query_name_url["source"]["repository"] = (
            f"https://example.com/repo?{query_name}=hidden"
        )
        with pytest.raises(SecretDetectedError) as err:
            service.create_draft(query_name_url, sample_files(), "alice")
        assert any("url_credentials" in issue for issue in err.value.issues)
    relative_files = sample_files()
    relative_files["sops/intake.md"] = b"endpoint //user:pass@db.internal:5432\n"
    with pytest.raises(SecretDetectedError) as err:
        service.create_draft(sample_manifest(), relative_files, "alice")
    assert any("url_credentials" in issue for issue in err.value.issues)
    port_and_email = sample_manifest(expert_version="1.0.1")
    port_and_email["description"] = (
        "docs at https://legal-api.internal:8443/v1 contact owner@example.com"
    )
    service.create_draft(port_and_email, sample_files(), "alice")
    port_file = sample_files()
    port_file["docs/contacts.md"] = (
        b"Connect to https://legal-api.internal:8443/v1\nContact owner@example.com\n"
    )
    service.create_draft(sample_manifest(expert_version="1.0.2"), port_file, "alice")
    email_userinfo = sample_manifest()
    email_userinfo["description"] = (
        "callback https://user@example.com:secret@db.internal/hooks"
    )
    with pytest.raises(SecretDetectedError) as err:
        service.create_draft(email_userinfo, sample_files(), "alice")
    assert any("url_credentials" in issue for issue in err.value.issues)
    encoded_email_userinfo = sample_manifest()
    encoded_email_userinfo["source"]["repository"] = (
        "https://user%40example.com:secret@db.internal/repo.git"
    )
    with pytest.raises(SecretDetectedError) as err:
        service.create_draft(encoded_email_userinfo, sample_files(), "alice")
    assert any("url_credentials" in issue for issue in err.value.issues)


def test_build_schema_checks_raw_manifest() -> None:
    service = _ready_service()
    extra = sample_manifest()
    extra["not_a_field"] = "dropped-if-parsed-first"
    with pytest.raises(BundleValidationError, match="schema validation"):
        service.create_draft(extra, sample_files(), "alice")
    coerced = sample_manifest()
    coerced["mcp"][0]["tool_allowlist"] = "search_orders"
    with pytest.raises(BundleValidationError, match="schema validation"):
        service.create_draft(coerced, sample_files(), "alice")


def test_missing_or_revoked_resources_block_release() -> None:
    catalog = populated_catalog()
    service = create_expert_management(catalog=catalog)
    signed = _draft_and_sign(service)
    catalog.resources.pop(("skill", "contract-review", "3.1.0"))
    with pytest.raises(ReleaseStateError, match="missing required skill"):
        service.submit_for_approval(signed.expert_id, signed.expert_version, "alice")
    catalog = populated_catalog()
    service = create_expert_management(catalog=catalog)
    signed = _draft_and_sign(service, expert_version="1.0.1")
    catalog.revoke("mcp", "erp-query", "1.0.4")
    with pytest.raises(ReleaseStateError, match="revoked mcp"):
        service.submit_for_approval(signed.expert_id, signed.expert_version, "alice")
    catalog = populated_catalog()
    service = create_expert_management(catalog=catalog)
    signed = _draft_and_sign(service, expert_version="1.0.2")
    catalog.revoke("agentscope", "core", "2.0.13")
    with pytest.raises(ReleaseStateError, match="revoked agentscope"):
        service.submit_for_approval(signed.expert_id, signed.expert_version, "alice")
    catalog = populated_catalog()
    skill = catalog.get("skill", "contract-review", "3.1.0")
    assert skill is not None
    catalog.add(replace(skill, sha256=None))
    service = create_expert_management(catalog=catalog)
    signed = _draft_and_sign(service, expert_version="1.0.3")
    with pytest.raises(ReleaseStateError, match="catalog sha256 missing"):
        service.submit_for_approval(signed.expert_id, signed.expert_version, "alice")


def test_release_approval_and_audit_trail() -> None:
    service = _ready_service()
    signed = _draft_and_sign(service)
    pending = service.submit_for_approval(
        signed.expert_id, signed.expert_version, "alice"
    )
    assert pending.status is VersionStatus.PENDING_APPROVAL
    approved = service.approve(
        signed.expert_id, signed.expert_version, "approver", reason="looks good"
    )
    assert approved.status is VersionStatus.APPROVED
    assert approved.approved_by == "approver"
    actions = [event.action for event in service.audit.for_expert(signed.expert_id)]
    assert "create_draft" in actions
    assert "sign" in actions
    assert "submit_for_approval" in actions
    assert "approve" in actions
    with pytest.raises(EvaluationGateError, match="no evaluation evidence"):
        service.publish(
            signed.expert_id,
            signed.expert_version,
            "alice",
            idempotency_key="no-eval",
        )


def test_failed_install_retry_and_compensation() -> None:
    handlers = default_handlers()
    handlers["stage_weknora"] = MemoryInstallHandler(name="stage_weknora", fail_times=1)
    service = _ready_service(handlers=handlers)
    signed = _draft_and_sign(service)
    _release(service, signed.expert_id, signed.expert_version, "alice", "install-1")
    # The first publish hit a simulated WeKnora failure, then retry succeeds.
    record = service.releases.store.get(signed.expert_id, signed.expert_version)
    if record.status is VersionStatus.APPROVED:
        retried, saga = service.retry_install(
            signed.expert_id, signed.expert_version, "alice"
        )
        assert saga.status is SagaStatus.SUCCEEDED
        assert retried.status is VersionStatus.PUBLISHED

    handlers = default_handlers()
    handlers["stage_sandbox"] = MemoryInstallHandler(
        name="stage_sandbox", fail_times=99
    )
    service = _ready_service(handlers=handlers)
    signed = _draft_and_sign(service, expert_version="2.0.0")
    service.submit_for_approval(signed.expert_id, signed.expert_version, "alice")
    service.approve(signed.expert_id, signed.expert_version, "approver")
    service.evaluate(
        signed.expert_id, signed.expert_version, dataset_version="legal-eval-2026.11"
    )
    record, saga = service.publish(
        signed.expert_id, signed.expert_version, "alice", idempotency_key="install-fail"
    )
    assert record.status is VersionStatus.APPROVED
    assert saga.status is SagaStatus.PARTIAL
    assert any(step.status.value == "succeeded" for step in saga.steps)
    _record, compensated = service.compensate_install(
        signed.expert_id, signed.expert_version, "alice"
    )
    assert compensated.status is SagaStatus.COMPENSATED
    assert all(step.status.value != "succeeded" for step in compensated.steps)
    runtime = service.runtime.state(signed.expert_id)
    assert runtime.active_version is None


def test_rollback_restores_config_and_dependency_refs() -> None:
    service = _ready_service()
    v1 = _draft_and_sign(service, expert_version="1.0.0")
    published, _saga = _release(service, v1.expert_id, v1.expert_version, "alice", "p1")
    assert published.status is VersionStatus.PUBLISHED
    session_version = service.bind_session(v1.expert_id, "sess-old")
    assert session_version == "1.0.0"
    v1_refs = dict(service.runtime.state(v1.expert_id).dependency_refs)

    v2 = _draft_and_sign(service, expert_version="1.1.0", skill_version="3.2.0")
    published2, _saga2 = _release(
        service, v2.expert_id, v2.expert_version, "alice", "p2"
    )
    assert published2.status is VersionStatus.PUBLISHED
    assert service.runtime.state(v2.expert_id).active_version == "1.1.0"
    assert (
        "skill:contract-review@3.2.0"
        in service.runtime.state(v2.expert_id).dependency_refs
    )
    assert "sess-old" in service.runtime.state(v2.expert_id).sessions_for("1.0.0")

    restored = service.rollback(v2.expert_id, "1.0.0", "alice", reason="regression")
    assert restored.expert_version == "1.0.0"
    state = service.runtime.state(v2.expert_id)
    assert state.active_version == "1.0.0"
    assert state.config["expert_version"] == "1.0.0"
    assert state.dependency_refs.keys() == v1_refs.keys()
    assert "skill:contract-review@3.1.0" in state.dependency_refs
    assert "sess-old" in state.sessions_for("1.0.0")


def test_evaluation_evidence_is_bound_to_released_version() -> None:
    service = _ready_service()
    v1 = _draft_and_sign(service, expert_version="1.0.0")
    service.submit_for_approval(v1.expert_id, v1.expert_version, "alice")
    service.approve(v1.expert_id, v1.expert_version, "approver")
    signed_record = service.releases.store.get(v1.expert_id, v1.expert_version)
    signed_hash = signed_record.bundle_sha256
    evidence = service.evaluate(
        v1.expert_id,
        v1.expert_version,
        dataset_version="legal-eval-2026.11",
        langfuse_trace_id="trace-local-only",
    )
    record, saga = service.publish(
        v1.expert_id, v1.expert_version, "alice", idempotency_key="eval-bind"
    )
    assert saga.status is SagaStatus.SUCCEEDED
    assert record.status is VersionStatus.PUBLISHED
    assert record.evaluation_evidence_id == evidence.evidence_id
    assert record.bundle_sha256 == signed_hash
    stored = service.evaluations.get(evidence.evidence_id)
    assert stored is not None
    assert stored.expert_version == "1.0.0"
    assert stored.bundle_sha256 == record.bundle_sha256
    assert stored.bundle_sha256 == evidence.bundle_sha256
    package = service.releases.store.package(v1.expert_id, v1.expert_version)
    assert package.bundle.evaluation is None
    with pytest.raises(ReleaseStateError, match="cannot sign"):
        service.sign(v1.expert_id, v1.expert_version, "alice")
    with pytest.raises(ReleaseStateError, match="cannot evaluate"):
        service.evaluate(
            v1.expert_id, v1.expert_version, dataset_version="legal-eval-2026.11"
        )

    v2 = _draft_and_sign(service, expert_version="1.0.1")
    service.submit_for_approval(v2.expert_id, v2.expert_version, "alice")
    service.approve(v2.expert_id, v2.expert_version, "approver")
    # Reusing v1 evidence is impossible: gate looks up the version key.
    with pytest.raises(EvaluationGateError, match="no evaluation evidence"):
        service.publish(
            v2.expert_id, v2.expert_version, "alice", idempotency_key="eval-mismatch"
        )


def test_failed_evaluation_blocks_publish() -> None:
    failing = LocalEvaluationAdapter(
        datasets={"legal-eval-2026.11": {"passed": False, "score": 0.1, "cases": []}}
    )
    service = _ready_service(adapters={"local": failing})
    signed = _draft_and_sign(service)
    service.submit_for_approval(signed.expert_id, signed.expert_version, "alice")
    service.approve(signed.expert_id, signed.expert_version, "approver")
    evidence = service.evaluate(
        signed.expert_id, signed.expert_version, dataset_version="legal-eval-2026.11"
    )
    assert evidence.passed is False
    with pytest.raises(EvaluationGateError):
        service.publish(
            signed.expert_id,
            signed.expert_version,
            "alice",
            idempotency_key="eval-fail",
        )


def test_idempotent_publish_key() -> None:
    service = _ready_service()
    signed = _draft_and_sign(service)
    first, saga1 = _release(
        service, signed.expert_id, signed.expert_version, "alice", "same-key"
    )
    second, saga2 = service.publish(
        signed.expert_id, signed.expert_version, "alice", idempotency_key="same-key"
    )
    assert first.status is VersionStatus.PUBLISHED
    assert second.status is VersionStatus.PUBLISHED
    assert saga1.saga_id == saga2.saga_id
    other = _draft_and_sign(service, expert_version="1.1.0", skill_version="3.2.0")
    service.submit_for_approval(other.expert_id, other.expert_version, "alice")
    service.approve(other.expert_id, other.expert_version, "approver")
    service.evaluate(
        other.expert_id, other.expert_version, dataset_version="legal-eval-2026.11"
    )
    with pytest.raises(SagaError, match="different expert version"):
        service.publish(
            other.expert_id,
            other.expert_version,
            "alice",
            idempotency_key="same-key",
        )


def test_import_preflight_rejects_missing_deps() -> None:
    source = _ready_service()
    signed = _draft_and_sign(source)
    archive = source.export(signed.expert_id, signed.expert_version)
    empty = create_expert_management()
    empty.verifier.register_signer(source.signer)
    with pytest.raises(DependencyError, match="import preflight"):
        empty.import_bundle(archive, "carol")


def test_failed_install_retry_rejects_bundle_hash_change() -> None:
    handlers = default_handlers()
    handlers["stage_sandbox"] = MemoryInstallHandler(
        name="stage_sandbox", fail_times=99
    )
    service = _ready_service(handlers=handlers)
    signed = _draft_and_sign(service, expert_version="3.0.0")
    service.submit_for_approval(signed.expert_id, signed.expert_version, "alice")
    service.approve(signed.expert_id, signed.expert_version, "approver")
    service.evaluate(
        signed.expert_id, signed.expert_version, dataset_version="legal-eval-2026.11"
    )
    record, saga = service.publish(
        signed.expert_id,
        signed.expert_version,
        "alice",
        idempotency_key="retry-hash",
    )
    assert saga.status is SagaStatus.PARTIAL
    package = service.releases.store.package(signed.expert_id, signed.expert_version)
    mutated = BundlePackage(
        bundle=replace(package.bundle, description="changed after saga start"),
        files=package.files,
        source_manifest=package.source_manifest,
    )
    service.releases.store.put(record, mutated)
    with pytest.raises(SagaError, match="bundle hash"):
        service.retry_install(signed.expert_id, signed.expert_version, "alice")
