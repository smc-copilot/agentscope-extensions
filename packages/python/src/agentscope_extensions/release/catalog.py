"""Resource catalog port and in-memory implementation (P2-B)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from agentscope_extensions.release.models import (
    ResourceAvailability,
    ResourceKind,
    ResourceRecord,
)


class ResourceCatalog(Protocol):
    def get(
        self, kind: ResourceKind | str, resource_id: str, version: str
    ) -> ResourceRecord | None: ...

    def agentscope_runtime(self) -> str: ...


@dataclass
class InMemoryResourceCatalog:
    """Local catalog used by tests and environments without live backends."""

    runtime_version: str
    resources: dict[tuple[str, str, str], ResourceRecord] = field(default_factory=dict)

    def add(self, record: ResourceRecord) -> None:
        key = (record.kind.value, record.resource_id, record.version)
        self.resources[key] = record

    def revoke(self, kind: ResourceKind | str, resource_id: str, version: str) -> None:
        record = self.get(kind, resource_id, version)
        if record is None:
            kind_value = kind.value if isinstance(kind, ResourceKind) else kind
            self.add(
                ResourceRecord(
                    kind=ResourceKind(kind_value),
                    resource_id=resource_id,
                    version=version,
                    availability=ResourceAvailability.REVOKED,
                )
            )
            return
        self.add(
            ResourceRecord(
                kind=record.kind,
                resource_id=record.resource_id,
                version=record.version,
                availability=ResourceAvailability.REVOKED,
                sha256=record.sha256,
                source=record.source,
                runtime_compat=record.runtime_compat,
            )
        )

    def get(
        self, kind: ResourceKind | str, resource_id: str, version: str
    ) -> ResourceRecord | None:
        kind_value = kind.value if isinstance(kind, ResourceKind) else kind
        return self.resources.get((kind_value, resource_id, version))

    def agentscope_runtime(self) -> str:
        return self.runtime_version
