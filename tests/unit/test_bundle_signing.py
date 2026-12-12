"""Signing and tamper detection for ExpertBundle."""

from __future__ import annotations

from dataclasses import replace

import pytest
from tests.unit.expert_fixtures import populated_catalog, sample_files, sample_manifest

from agentscope_extensions.bundle.signing import Ed25519Signer, SignatureVerifier
from agentscope_extensions.exceptions import SignatureError
from agentscope_extensions.expert import create_expert_management

pytestmark = pytest.mark.unit


def test_tampered_bundle_fails_signature_check() -> None:
    service = create_expert_management(catalog=populated_catalog())
    record = service.create_draft(sample_manifest(), sample_files(), "alice")
    signed = service.sign(record.expert_id, record.expert_version, "alice")
    package = service.releases.store.package(signed.expert_id, signed.expert_version)
    tampered = replace(package.bundle, description="changed after signing")
    verifier = SignatureVerifier()
    verifier.register_signer(service.signer)
    with pytest.raises(SignatureError):
        verifier.verify(tampered)


def test_unknown_key_is_rejected() -> None:
    service = create_expert_management(catalog=populated_catalog())
    record = service.create_draft(sample_manifest(), sample_files(), "alice")
    signed = service.sign(record.expert_id, record.expert_version, "alice")
    package = service.releases.store.package(signed.expert_id, signed.expert_version)
    with pytest.raises(SignatureError, match="unknown signing key"):
        SignatureVerifier().verify(package.bundle)
    other = Ed25519Signer.generate()
    assert other.key_id != service.signer.key_id
