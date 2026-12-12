"""Invocation assembly hook integration."""

from __future__ import annotations

from agentscope_extensions.auth.principal import Principal
from agentscope_extensions.authz.models import SessionBinding
from agentscope_extensions.experts.models import Expert
from agentscope_extensions.resources.assembly_service import AssemblyService
from agentscope_extensions.resources.models import AssemblyState
from agentscope_extensions.runtime.invocation import InvocationError


def make_assembly_hook(service: AssemblyService):
    def assembly_hook(
        principal: Principal,
        expert: Expert,
        binding: SessionBinding,
    ) -> str:
        view = service.ensure_assembly(principal, expert, binding)
        state = view.state
        if state == AssemblyState.FAILED:
            raise InvocationError(
                "resource assembly failed",
                status_code=503,
                error_code="ASSEMBLY_FAILED",
            )
        if state == AssemblyState.DEGRADED:
            for item in view.items:
                if item.state in ("FAILED", "UNAVAILABLE"):
                    # required failures would have set assembly FAILED
                    continue
            return AssemblyState.DEGRADED.value
        if state != AssemblyState.READY:
            return state.value
        return AssemblyState.READY.value

    return assembly_hook
