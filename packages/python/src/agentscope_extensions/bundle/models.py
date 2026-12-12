"""ExpertBundle domain objects (plan §8.2 ExpertBundle / P2-A)."""

from __future__ import annotations

from dataclasses import dataclass, field, fields, is_dataclass
from typing import Any


def _drop_none(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        out: dict[str, Any] = {}
        for item in fields(value):
            nested = getattr(value, item.name)
            if nested is None:
                continue
            out[item.name] = _drop_none(nested)
        return out
    if isinstance(value, tuple):
        return [_drop_none(item) for item in value]
    if isinstance(value, dict):
        return {key: _drop_none(val) for key, val in value.items() if val is not None}
    return value


@dataclass(frozen=True)
class FileEntry:
    path: str
    sha256: str
    size: int
    media_type: str | None = None


@dataclass(frozen=True)
class SkillRef:
    skill_id: str
    version: str
    sha256: str
    source: str
    mount_mode: str = "readonly"
    compatibility: str | None = None
    required: bool = True


@dataclass(frozen=True)
class MCPRef:
    mcp_id: str
    version: str
    transport: str
    endpoint_ref: str
    tool_allowlist: tuple[str, ...] = ()
    required: bool = True


@dataclass(frozen=True)
class KnowledgeRef:
    partition_id: str
    rule_version: str
    required: bool = True


@dataclass(frozen=True)
class SubExpertRef:
    expert_id: str
    version: str
    required: bool = True


@dataclass(frozen=True)
class SOPRef:
    sop_id: str
    version: str
    sha256: str
    path: str
    required: bool = True


@dataclass(frozen=True)
class SandboxRef:
    image: str
    digest: str
    required: bool = True


@dataclass(frozen=True)
class ModelRouteRef:
    route_id: str
    version: str
    required: bool = True


@dataclass(frozen=True)
class SourceProvenance:
    commit: str
    tag: str | None = None
    repository: str | None = None


@dataclass(frozen=True)
class AgentScopeCompat:
    compatible: str


@dataclass(frozen=True)
class EvaluationRef:
    evidence_id: str
    report_sha256: str
    dataset_version: str
    gate_status: str


@dataclass(frozen=True)
class PublisherSignature:
    algorithm: str
    key_id: str
    signature: str
    signed_at: str
    signed_payload_sha256: str


@dataclass(frozen=True)
class ExpertBundle:
    """Declarative expert asset. Must not contain secrets or raw knowledge."""

    schema_version: str
    expert_id: str
    expert_version: str
    name: str
    agentscope: AgentScopeCompat
    source: SourceProvenance
    files: tuple[FileEntry, ...]
    created_at: str
    description: str = ""
    skills: tuple[SkillRef, ...] = ()
    mcp: tuple[MCPRef, ...] = ()
    knowledge: tuple[KnowledgeRef, ...] = ()
    sub_experts: tuple[SubExpertRef, ...] = ()
    sops: tuple[SOPRef, ...] = ()
    sandbox: SandboxRef | None = None
    model_routes: tuple[ModelRouteRef, ...] = ()
    evaluation: EvaluationRef | None = None
    signature: PublisherSignature | None = None

    def to_dict(self) -> dict[str, Any]:
        return _drop_none(self)

    def unsigned_dict(self) -> dict[str, Any]:
        payload = self.to_dict()
        payload.pop("signature", None)
        return payload

    def dependency_refs(self) -> list[tuple[str, str, str, bool]]:
        """Return ``(kind, id, version, required)`` for every locked dependency."""
        refs: list[tuple[str, str, str, bool]] = [
            ("skill", item.skill_id, item.version, item.required)
            for item in self.skills
        ]
        refs.extend(
            ("mcp", item.mcp_id, item.version, item.required) for item in self.mcp
        )
        refs.extend(
            ("weknora", item.partition_id, item.rule_version, item.required)
            for item in self.knowledge
        )
        refs.extend(
            ("sub_expert", item.expert_id, item.version, item.required)
            for item in self.sub_experts
        )
        refs.extend(
            ("sop", item.sop_id, item.version, item.required) for item in self.sops
        )
        if self.sandbox is not None:
            refs.append(
                (
                    "sandbox_image",
                    self.sandbox.image,
                    self.sandbox.digest,
                    self.sandbox.required,
                )
            )
        refs.extend(
            ("model_route", item.route_id, item.version, item.required)
            for item in self.model_routes
        )
        refs.append(("agentscope", "core", self.agentscope.compatible, True))
        return refs


@dataclass
class BundlePackage:
    """In-memory bundle plus payload files keyed by relative path."""

    bundle: ExpertBundle
    files: dict[str, bytes] = field(default_factory=dict)
    source_manifest: dict[str, Any] | None = None
