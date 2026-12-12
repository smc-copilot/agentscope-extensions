"""Employee delegation for MCP/Knowledge boundaries."""

from __future__ import annotations

from typing import Protocol

from agentscope_extensions.auth.principal import Principal


class DelegationProvider(Protocol):
    def obtain_delegation(
        self,
        principal: Principal,
        *,
        resource_ref: str,
        service_kind: str,
    ) -> dict[str, str] | None:
        """Return delegation headers/tokens, or None when unavailable."""


class NoopDelegationProvider:
    """Marks employee-boundary resources unavailable until a real provider ships."""

    def obtain_delegation(
        self,
        principal: Principal,
        *,
        resource_ref: str,
        service_kind: str,
    ) -> dict[str, str] | None:
        del principal, resource_ref, service_kind
        return None
