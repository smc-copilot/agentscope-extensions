"""Compose schema, secret, and file checks for an ExpertBundle."""

from __future__ import annotations

from dataclasses import dataclass

from agentscope_extensions.bundle.files import verify_files
from agentscope_extensions.bundle.models import BundlePackage, ExpertBundle
from agentscope_extensions.bundle.schema import validate_schema
from agentscope_extensions.bundle.secrets import assert_no_secrets
from agentscope_extensions.bundle.signing import SignatureVerifier
from agentscope_extensions.exceptions import BundleValidationError, SignatureError


@dataclass(frozen=True)
class ValidationReport:
    expert_id: str
    expert_version: str
    signed: bool
    issues: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.issues


def validate_package(
    package: BundlePackage,
    *,
    verifier: SignatureVerifier | None = None,
    require_signature: bool = False,
) -> ValidationReport:
    manifest = (
        package.source_manifest
        if package.source_manifest is not None
        else package.bundle.to_dict()
    )
    assert_no_secrets(manifest, package.files)
    validate_schema(manifest)
    verify_files(package.bundle.files, package.files)
    _validate_sop_paths(package.bundle)
    signed = package.bundle.signature is not None
    if require_signature or signed:
        if verifier is None:
            raise SignatureError("signature verifier is required")
        verifier.verify(package.bundle)
        signed = True
    return ValidationReport(
        expert_id=package.bundle.expert_id,
        expert_version=package.bundle.expert_version,
        signed=signed,
    )


def _validate_sop_paths(bundle: ExpertBundle) -> None:
    file_hashes = {item.path: item.sha256 for item in bundle.files}
    issues: list[str] = []
    for sop in bundle.sops:
        expected = file_hashes.get(sop.path)
        if expected is None:
            issues.append(
                f"sop {sop.sop_id} path {sop.path} is not in the file manifest"
            )
        elif expected != sop.sha256:
            issues.append(f"sop {sop.sop_id} sha256 does not match file {sop.path}")
    if issues:
        raise BundleValidationError("SOP file references are invalid", issues=issues)
