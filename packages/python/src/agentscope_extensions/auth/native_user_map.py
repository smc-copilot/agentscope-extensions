"""Map enterprise employee subjects to AgentScope native user ids.

Clients must never supply a native user id; resolution is server-side only.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agentscope_extensions.authz.store import AuthzStore


def resolve_native_user_id(
    employee_id: str,
    store: AuthzStore | None = None,
) -> str:
    """Resolve AgentScope ``X-User-ID`` for a trusted employee subject.

    Default policy is **identity mapping**: ``employee_id`` equals the native
    user id until ``employee_identity`` gains an explicit native-user field in
    a later WP. The optional store is reserved for future overrides.
    """
    del store
    if not employee_id or not employee_id.strip():
        raise ValueError("employee_id required for native user resolution")
    return employee_id.strip()
