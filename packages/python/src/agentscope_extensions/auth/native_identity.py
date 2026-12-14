"""Resolve the AgentScope native user id behind an admin-chain principal.

The Extension never lets a browser pick which native user it acts as. The
mapping is only trusted when AgentScope (or its gateway) already validated the
identity proof and forwarded ``X-AS-Native-User-Id`` next to the subject.
An unmapped admin may still read governance data, but must not drive native
reads or writes on someone's behalf.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from typing import Any

from agentscope_extensions.auth.principal import Principal
from agentscope_extensions.config import Settings

NATIVE_USER_HEADER = "X-AS-Native-User-Id"
FORWARDED_SOURCE = "agentscope_forwarded"


class NativeIdentityState(StrEnum):
    MAPPED = "mapped"
    UNMAPPED = "unmapped"


def _header_value(source: Any, name: str) -> str | None:
    if source is None:
        return None
    headers = getattr(source, "headers", source)
    getter = getattr(headers, "get", None)
    if getter is None:
        return None
    value = getter(name)
    if value is None and isinstance(headers, Mapping):
        lowered = name.lower()
        for key, candidate in headers.items():
            if str(key).lower() == lowered:
                value = candidate
                break
    return None if value is None else str(value)


def resolve_admin_native_user(
    principal: Principal,
    source: Any,
    settings: Settings,
) -> tuple[str | None, NativeIdentityState]:
    """Return ``(native_user_id, state)`` for the admin chain.

    ``source`` may be a ``Request``, a header mapping, or ``None`` to fall back
    to the claims captured when the principal was verified.
    """
    if principal.raw_claims.get("source") == "governance":
        if principal.raw_claims.get("mapping_status") == "unverifiable":
            return None, NativeIdentityState.UNMAPPED
        native_user = str(principal.raw_claims.get("native_user_id") or "").strip()
        if not native_user:
            return None, NativeIdentityState.UNMAPPED
        return native_user, NativeIdentityState.MAPPED

    proof_validated = (
        settings.auth_mode == "forwarded"
        and principal.raw_claims.get("source") == FORWARDED_SOURCE
    )
    if settings.native_identity_mode == "forwarded_header":
        if not proof_validated:
            return None, NativeIdentityState.UNMAPPED
        raw = _header_value(source, NATIVE_USER_HEADER)
        if raw is None:
            raw = principal.raw_claims.get("native_user_id")
        native_user = (raw or "").strip()
        if not native_user:
            return None, NativeIdentityState.UNMAPPED
        return native_user, NativeIdentityState.MAPPED

    # identity_dev_only: same-subject mapping, isolated dev/test configs only.
    if settings.env != "development" or settings.auth_mode != "mock":
        return None, NativeIdentityState.UNMAPPED
    subject = (principal.subject or "").strip()
    if not subject:
        return None, NativeIdentityState.UNMAPPED
    return subject, NativeIdentityState.MAPPED
