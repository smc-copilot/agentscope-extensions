"""Map enterprise employee subjects to AgentScope native user ids.

Clients must never supply a native user id. Resolution is server-side:
an ``employee_native_mapping`` row, else a verified forwarded header the
caller passes in, else the development identity-dev-only shortcut.
"""

from __future__ import annotations

from typing import Any

from agentscope_extensions.config import Settings

FORWARDED_SOURCE = "agentscope_forwarded"


class EmployeeNativeMappingMissing(LookupError):
    error_code = "EMPLOYEE_NATIVE_MAPPING_MISSING"

    def __init__(self, employee_id: str) -> None:
        self.employee_id = employee_id
        super().__init__(f"no native user mapping for employee {employee_id}")


def forwarded_native_user_id(principal: Any) -> str | None:
    """Return a native user id only when the forward proof already stored it."""
    claims = getattr(principal, "raw_claims", None) or {}
    if not isinstance(claims, dict):
        return None
    if claims.get("source") != FORWARDED_SOURCE:
        return None
    raw = claims.get("native_user_id")
    if raw is None:
        return None
    text = str(raw).strip()
    return text or None


def _identity_dev_only(settings: Settings | None) -> bool:
    if settings is None:
        return False
    return (
        settings.native_identity_mode == "identity_dev_only"
        and settings.env == "development"
        and settings.auth_mode == "mock"
    )


def resolve_native_user_id(
    employee_id: str,
    store: Any | None = None,
    *,
    settings: Settings | None = None,
    forwarded_native_user_id: str | None = None,
) -> str:
    """Resolve AgentScope ``X-User-ID`` for a trusted employee subject."""
    if not employee_id or not str(employee_id).strip():
        raise ValueError("employee_id required for native user resolution")
    employee_id = str(employee_id).strip()
    if store is not None:
        getter = getattr(store, "get_employee_native_mapping", None)
        if callable(getter):
            mapped = getter(employee_id)
            if isinstance(mapped, str) and mapped.strip():
                return mapped.strip()
    header = (forwarded_native_user_id or "").strip()
    if header:
        return header
    if _identity_dev_only(settings):
        return employee_id
    raise EmployeeNativeMappingMissing(employee_id)
