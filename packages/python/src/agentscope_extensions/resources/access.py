"""Runtime resource access checks."""

from __future__ import annotations

from agentscope_extensions.resources.models import ResourceErrorCode
from agentscope_extensions.resources.store import ResourceStore


class AccessDenied(Exception):
    def __init__(self, message: str, *, code: ResourceErrorCode) -> None:
        super().__init__(message)
        self.code = code


def check_resource_access(
    store: ResourceStore,
    *,
    principal_subject: str,
    assembly_id: str,
    resource_ref: str,
    permission: str,
) -> None:
    """Verify grant for tool:invoke or knowledge:read on resource_ref."""
    assembly = store.get_assembly(assembly_id)
    if assembly is None:
        raise AccessDenied(
            "assembly not found", code=ResourceErrorCode.TOOL_NOT_ALLOWED
        )
    if assembly["employee_id"] != principal_subject:
        raise AccessDenied(
            "assembly subject mismatch", code=ResourceErrorCode.TOOL_NOT_ALLOWED
        )
    if not store.has_grant(assembly_id, resource_ref, permission, principal_subject):
        raise AccessDenied(
            f"no grant for {resource_ref}",
            code=ResourceErrorCode.TOOL_NOT_ALLOWED
            if permission == "tool:invoke"
            else ResourceErrorCode.KNOWLEDGE_NOT_ALLOWED,
        )
