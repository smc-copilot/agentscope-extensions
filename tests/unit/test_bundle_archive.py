"""Archive size limits and raw-manifest import validation."""

from __future__ import annotations

import io
import tarfile
from dataclasses import replace

import pytest
import yaml
from tests.unit.expert_fixtures import (
    SOP_BODY,
    SOP_PATH,
    SOP_SHA,
    populated_catalog,
    sample_files,
    sample_manifest,
)

from agentscope_extensions.bundle import archive as archive_mod
from agentscope_extensions.bundle.archive import MANIFEST_NAME, load_archive
from agentscope_extensions.bundle.models import BundlePackage
from agentscope_extensions.exceptions import BundleValidationError, SecretDetectedError
from agentscope_extensions.expert import create_expert_management

pytestmark = pytest.mark.unit


def _archive_with_manifest(manifest: dict, files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        payload = yaml.safe_dump(manifest, sort_keys=False).encode("utf-8")
        info = tarfile.TarInfo(name=MANIFEST_NAME)
        info.size = len(payload)
        archive.addfile(info, io.BytesIO(payload))
        for path, content in files.items():
            member = tarfile.TarInfo(name=f"files/{path}")
            member.size = len(content)
            archive.addfile(member, io.BytesIO(content))
    return buffer.getvalue()


def test_import_validates_raw_manifest_before_parse() -> None:
    manifest = sample_manifest()
    manifest["created_at"] = "2026-01-01T00:00:00+00:00"
    manifest["files"] = [{"path": SOP_PATH, "sha256": SOP_SHA, "size": len(SOP_BODY)}]
    manifest["skills"][0]["required"] = "yes"
    service = create_expert_management(catalog=populated_catalog())
    archive = _archive_with_manifest(manifest, sample_files())
    with pytest.raises(BundleValidationError, match="schema validation"):
        service.bundles.import_archive(archive, require_signature=False)


def test_archive_rejects_oversized_member(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(archive_mod, "MAX_MEMBER_BYTES", 8)
    monkeypatch.setattr(archive_mod, "MAX_TOTAL_BYTES", 16)
    archive = _archive_with_manifest(
        {
            "schema_version": "1.0",
            "expert_id": "legal-advisor",
            "created_at": "2026-01-01T00:00:00+00:00",
        },
        sample_files(),
    )
    with pytest.raises(BundleValidationError, match="size limit"):
        load_archive(archive)


def test_validate_uses_bundle_artifact_not_stale_source() -> None:
    service = create_expert_management(catalog=populated_catalog())
    manifest = sample_manifest()
    record = service.create_draft(manifest, sample_files(), "alice")
    package = service.releases.store.package(record.expert_id, record.expert_version)
    manifest["api_key"] = "sk-injected-after-build"
    if package.source_manifest is not None:
        package.source_manifest["api_key"] = "sk-injected-after-build"
    assert service.bundles.validate(package).ok
    dirty = BundlePackage(
        bundle=replace(
            package.bundle,
            description="https://user:pass@example.com/hooks",
        ),
        files=package.files,
        source_manifest={"schema_version": "1.0", "name": "stale clean mapping"},
    )
    with pytest.raises(SecretDetectedError):
        service.bundles.validate(dirty)
