"""Credential resolution for resource assembly (refs only, never log secrets)."""

from __future__ import annotations

import os
from typing import Protocol


class CredentialResolver(Protocol):
    def resolve(self, credential_ref: str) -> str | None:
        """Return secret value for a reference, or None if unresolvable."""


class EnvCredentialResolver:
    """Resolve ``env:NAME`` refs to ``ASEXT_CRED_NAME`` environment variables."""

    def __init__(self, prefix: str = "ASEXT_CRED_") -> None:
        self._prefix = prefix

    def resolve(self, credential_ref: str) -> str | None:
        if not credential_ref:
            return None
        ref = credential_ref.strip()
        if ref.startswith("env:"):
            name = ref[4:].strip().upper().replace("-", "_")
            return os.environ.get(f"{self._prefix}{name}")
        if ref.startswith("ASEXT_CRED_"):
            return os.environ.get(ref)
        return None
