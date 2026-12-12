"""Bundle packaging, validation, signing, and import/export (P2-A)."""

from __future__ import annotations

import copy
from dataclasses import replace

from agentscope_extensions.bundle.archive import export_archive, load_archive
from agentscope_extensions.bundle.files import file_entry_for
from agentscope_extensions.bundle.models import (
    BundlePackage,
    ExpertBundle,
    FileEntry,
)
from agentscope_extensions.bundle.parse import bundle_from_dict
from agentscope_extensions.bundle.schema import validate_schema
from agentscope_extensions.bundle.secrets import assert_no_secrets
from agentscope_extensions.bundle.signing import Ed25519Signer, SignatureVerifier
from agentscope_extensions.bundle.validate import ValidationReport, validate_package
from agentscope_extensions.clock import Clock, isoformat_utc, utcnow
from agentscope_extensions.exceptions import BundleValidationError


class BundleService:
    def __init__(
        self,
        *,
        verifier: SignatureVerifier,
        clock: Clock = utcnow,
    ) -> None:
        self.verifier = verifier
        self.clock = clock

    def build(
        self,
        manifest: dict,
        files: dict[str, bytes],
        *,
        media_types: dict[str, str] | None = None,
    ) -> BundlePackage:
        types = media_types or {}
        assert_no_secrets(manifest, files)
        entries = tuple(
            file_entry_for(path, content, types.get(path))
            for path, content in sorted(files.items())
        )
        data = copy.deepcopy(manifest)
        data["files"] = [_file_dict(entry) for entry in entries]
        data.setdefault("created_at", isoformat_utc(self.clock()))
        validate_schema(data)
        bundle = _parse_manifest(data)
        return BundlePackage(
            bundle=bundle,
            files=dict(files),
            source_manifest=copy.deepcopy(data),
        )

    def validate(
        self,
        package: BundlePackage,
        *,
        require_signature: bool = False,
    ) -> ValidationReport:
        return validate_package(
            package,
            verifier=self.verifier,
            require_signature=require_signature,
        )

    def sign(self, package: BundlePackage, signer: Ed25519Signer) -> BundlePackage:
        unsigned = BundlePackage(
            bundle=replace(package.bundle, signature=None),
            files=package.files,
            source_manifest=package.source_manifest,
        )
        self.validate(unsigned, require_signature=False)
        signed = signer.sign_bundle(unsigned.bundle)
        self.verifier.register_signer(signer)
        result = BundlePackage(
            bundle=signed,
            files=package.files,
            source_manifest=package.source_manifest,
        )
        self.validate(result, require_signature=True)
        return result

    def export(self, package: BundlePackage) -> bytes:
        self.validate(
            package,
            require_signature=package.bundle.signature is not None,
        )
        return export_archive(package)

    def import_archive(
        self, data: bytes, *, require_signature: bool = True
    ) -> BundlePackage:
        loaded, files = load_archive(data)
        snapshot = copy.deepcopy(loaded)
        assert_no_secrets(snapshot, files)
        validate_schema(snapshot)
        package = BundlePackage(
            bundle=_parse_manifest(snapshot),
            files=files,
            source_manifest=snapshot,
        )
        self.validate(package, require_signature=require_signature)
        return package


def _parse_manifest(data: dict) -> ExpertBundle:
    try:
        return bundle_from_dict(data)
    except (ValueError, KeyError, TypeError) as exc:
        raise BundleValidationError(
            "ExpertBundle parse failed",
            issues=[str(exc)],
        ) from exc


def _file_dict(entry: FileEntry) -> dict:
    payload = {"path": entry.path, "sha256": entry.sha256, "size": entry.size}
    if entry.media_type:
        payload["media_type"] = entry.media_type
    return payload
