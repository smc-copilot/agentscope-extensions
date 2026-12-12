"""Dependency locking, missing/revoked checks, and import preflight (P2-B)."""

from __future__ import annotations

from dataclasses import dataclass

from agentscope_extensions.bundle.models import ExpertBundle, SkillRef
from agentscope_extensions.exceptions import DependencyError
from agentscope_extensions.release.catalog import ResourceCatalog
from agentscope_extensions.release.compat import runtime_satisfies
from agentscope_extensions.release.models import (
    LockedDependency,
    ResourceAvailability,
    ResourceKind,
)

KIND_MAP = {
    "skill": ResourceKind.SKILL,
    "mcp": ResourceKind.MCP,
    "weknora": ResourceKind.WEKNORA,
    "sub_expert": ResourceKind.SUB_EXPERT,
    "sop": ResourceKind.SOP,
    "sandbox_image": ResourceKind.SANDBOX_IMAGE,
    "model_route": ResourceKind.MODEL_ROUTE,
    "agentscope": ResourceKind.AGENTSCOPE,
}


@dataclass(frozen=True)
class DependencyReport:
    locked: tuple[LockedDependency, ...]
    issues: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.issues


def lock_dependencies(
    bundle: ExpertBundle, catalog: ResourceCatalog
) -> DependencyReport:
    locked: list[LockedDependency] = []
    issues: list[str] = []
    runtime = catalog.agentscope_runtime()
    if not runtime_satisfies(runtime, bundle.agentscope.compatible):
        issues.append(
            "agentscope runtime "
            f"{runtime} does not satisfy {bundle.agentscope.compatible}"
        )
    for skill in bundle.skills:
        _check_skill_compat(skill, runtime, issues)
    for kind, resource_id, version, required in bundle.dependency_refs():
        if kind == "agentscope":
            locked.append(
                LockedDependency(
                    kind=kind,
                    resource_id=resource_id,
                    version=version,
                    required=required,
                    source="agentscope",
                )
            )
            continue
        record = catalog.get(KIND_MAP[kind], resource_id, version)
        declared_sha = _declared_sha(bundle, kind, resource_id)
        if record is None:
            availability = ResourceAvailability.MISSING.value
            if required:
                issues.append(f"missing required {kind} {resource_id}@{version}")
        else:
            availability = record.availability.value
            if record.availability is ResourceAvailability.REVOKED:
                issues.append(f"revoked {kind} {resource_id}@{version}")
            elif required and record.availability is ResourceAvailability.MISSING:
                issues.append(f"missing required {kind} {resource_id}@{version}")
            if record.sha256 and declared_sha and record.sha256 != declared_sha:
                issues.append(f"sha256 mismatch for {kind} {resource_id}@{version}")
        locked.append(
            LockedDependency(
                kind=kind,
                resource_id=resource_id,
                version=version,
                required=required,
                sha256=declared_sha or (None if record is None else record.sha256),
                source=None if record is None else record.source,
                availability=availability,
            )
        )
    return DependencyReport(locked=tuple(locked), issues=tuple(issues))


def assert_dependencies_ready(
    bundle: ExpertBundle, catalog: ResourceCatalog
) -> tuple[LockedDependency, ...]:
    report = lock_dependencies(bundle, catalog)
    if not report.ok:
        raise DependencyError(
            "bundle dependencies are not releasable",
            issues=list(report.issues),
        )
    return report.locked


def _declared_sha(bundle: ExpertBundle, kind: str, resource_id: str) -> str | None:
    if kind == "skill":
        for item in bundle.skills:
            if item.skill_id == resource_id:
                return item.sha256
    if kind == "sop":
        for item in bundle.sops:
            if item.sop_id == resource_id:
                return item.sha256
    return None


def _check_skill_compat(skill: SkillRef, runtime: str, issues: list[str]) -> None:
    if skill.compatibility and not runtime_satisfies(runtime, skill.compatibility):
        issues.append(
            f"skill {skill.skill_id}@{skill.version} compatibility "
            f"{skill.compatibility} excludes runtime {runtime}"
        )
