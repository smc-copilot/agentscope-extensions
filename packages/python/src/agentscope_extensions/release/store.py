"""In-memory persistence for expert versions and their packages."""

from __future__ import annotations

from dataclasses import dataclass, field

from agentscope_extensions.bundle.models import BundlePackage
from agentscope_extensions.exceptions import ReleaseStateError
from agentscope_extensions.release.models import ExpertVersion


@dataclass
class InMemoryReleaseStore:
    versions: dict[tuple[str, str], ExpertVersion] = field(default_factory=dict)
    packages: dict[tuple[str, str], BundlePackage] = field(default_factory=dict)
    current: dict[str, str] = field(default_factory=dict)

    def put(self, version: ExpertVersion, package: BundlePackage) -> ExpertVersion:
        key = (version.expert_id, version.expert_version)
        self.versions[key] = version
        self.packages[key] = package
        return version

    def get(self, expert_id: str, expert_version: str) -> ExpertVersion:
        try:
            return self.versions[(expert_id, expert_version)]
        except KeyError as exc:
            raise ReleaseStateError(
                f"unknown expert version {expert_id}@{expert_version}"
            ) from exc

    def package(self, expert_id: str, expert_version: str) -> BundlePackage:
        try:
            return self.packages[(expert_id, expert_version)]
        except KeyError as exc:
            raise ReleaseStateError(
                f"unknown expert package {expert_id}@{expert_version}"
            ) from exc

    def list_versions(self, expert_id: str) -> list[ExpertVersion]:
        return [
            item for (eid, _), item in sorted(self.versions.items()) if eid == expert_id
        ]

    def set_current(self, expert_id: str, expert_version: str) -> None:
        self.current[expert_id] = expert_version

    def current_version(self, expert_id: str) -> str | None:
        return self.current.get(expert_id)
