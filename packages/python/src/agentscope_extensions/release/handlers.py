"""Install step handlers. In-memory by default; live systems plug in here."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from agentscope_extensions.bundle.models import BundlePackage
from agentscope_extensions.release.models import LockedDependency
from agentscope_extensions.release.runtime import InMemoryExpertRuntime


class InstallHandler(Protocol):
    name: str

    def execute(self, context: InstallContext) -> dict[str, Any]: ...

    def compensate(self, context: InstallContext) -> dict[str, Any]: ...


@dataclass
class InstallContext:
    package: BundlePackage
    locked: tuple[LockedDependency, ...]
    runtime: InMemoryExpertRuntime
    actor: str
    extras: dict[str, Any] = field(default_factory=dict)

    @property
    def expert_id(self) -> str:
        return self.package.bundle.expert_id

    @property
    def expert_version(self) -> str:
        return self.package.bundle.expert_version


@dataclass
class MemoryInstallHandler:
    """Records a step against the in-memory runtime. Failures are injectable."""

    name: str
    fail_times: int = 0
    _failures: int = 0

    def execute(self, context: InstallContext) -> dict[str, Any]:
        if self._failures < self.fail_times:
            self._failures += 1
            raise RuntimeError(f"{self.name} failed (simulated)")
        refs = [
            item.key for item in context.locked if item.kind == _kind_for(self.name)
        ]
        output = {"applied": refs, "version": context.expert_version}
        if self.name == "activate_expert":
            config = context.package.bundle.unsigned_dict()
            context.runtime.apply_activation(
                expert_id=context.expert_id,
                expert_version=context.expert_version,
                config=config,
                dependency_refs=context.locked,
                step_name=self.name,
                step_output=output,
            )
        else:
            context.runtime.record_step(context.expert_id, self.name, output)
        return output

    def compensate(self, context: InstallContext) -> dict[str, Any]:
        context.runtime.drop_step(context.expert_id, self.name)
        if self.name == "activate_expert":
            state = context.runtime.state(context.expert_id)
            if state.active_version == context.expert_version:
                state.active_version = None
                state.config = {}
                state.dependency_refs = {}
        return {"compensated": self.name}


def default_handlers() -> dict[str, MemoryInstallHandler]:
    from agentscope_extensions.release.models import INSTALL_STEPS

    return {name: MemoryInstallHandler(name=name) for name in INSTALL_STEPS}


def _kind_for(step_name: str) -> str:
    return {
        "lock_dependencies": "agentscope",
        "stage_agentscope": "agentscope",
        "stage_skills": "skill",
        "stage_mcp": "mcp",
        "stage_weknora": "weknora",
        "stage_sandbox": "sandbox_image",
        "activate_expert": "agentscope",
    }.get(step_name, step_name)
