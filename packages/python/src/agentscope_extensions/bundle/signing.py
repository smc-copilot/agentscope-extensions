"""Ed25519 publisher signatures for ExpertBundle (plan §8.2)."""

from __future__ import annotations

import base64
from dataclasses import dataclass, replace

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from agentscope_extensions.bundle.canonical import canonical_json, sha256_bytes
from agentscope_extensions.bundle.models import ExpertBundle, PublisherSignature
from agentscope_extensions.clock import Clock, isoformat_utc, utcnow
from agentscope_extensions.exceptions import SignatureError


def key_id_for(public_key: Ed25519PublicKey) -> str:
    raw = public_key.public_bytes(Encoding.Raw, PublicFormat.Raw)
    return sha256_bytes(raw)[:16]


@dataclass
class Ed25519Signer:
    """Local Ed25519 signer. Private keys never enter a bundle."""

    private_key: Ed25519PrivateKey
    key_id: str
    clock: Clock = utcnow

    @classmethod
    def generate(cls, clock: Clock = utcnow) -> Ed25519Signer:
        private_key = Ed25519PrivateKey.generate()
        return cls(
            private_key=private_key,
            key_id=key_id_for(private_key.public_key()),
            clock=clock,
        )

    @property
    def public_key(self) -> Ed25519PublicKey:
        return self.private_key.public_key()

    def sign_bundle(self, bundle: ExpertBundle) -> ExpertBundle:
        payload = canonical_json(bundle.unsigned_dict())
        signature = self.private_key.sign(payload)
        stamped = PublisherSignature(
            algorithm="ed25519",
            key_id=self.key_id,
            signature=base64.b64encode(signature).decode("ascii"),
            signed_at=isoformat_utc(self.clock()),
            signed_payload_sha256=sha256_bytes(payload),
        )
        return replace(bundle, signature=stamped)


class SignatureVerifier:
    def __init__(self, keys: dict[str, Ed25519PublicKey] | None = None) -> None:
        self._keys = dict(keys or {})

    def register(self, key_id: str, public_key: Ed25519PublicKey) -> None:
        self._keys[key_id] = public_key

    def register_signer(self, signer: Ed25519Signer) -> None:
        self.register(signer.key_id, signer.public_key)

    def verify(self, bundle: ExpertBundle) -> None:
        signature = bundle.signature
        if signature is None:
            raise SignatureError("bundle is not signed")
        if signature.algorithm != "ed25519":
            raise SignatureError(
                f"unsupported signature algorithm {signature.algorithm}"
            )
        public_key = self._keys.get(signature.key_id)
        if public_key is None:
            raise SignatureError(f"unknown signing key {signature.key_id}")
        payload = canonical_json(bundle.unsigned_dict())
        digest = sha256_bytes(payload)
        if digest != signature.signed_payload_sha256:
            raise SignatureError("signed payload hash does not match bundle contents")
        try:
            raw = base64.b64decode(signature.signature.encode("ascii"), validate=True)
            public_key.verify(raw, payload)
        except (InvalidSignature, ValueError) as exc:
            raise SignatureError("publisher signature is invalid") from exc
