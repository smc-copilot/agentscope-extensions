"""Load an ExpertBundle from a mapping (JSON/YAML)."""

from __future__ import annotations

from typing import Any

from agentscope_extensions.bundle.models import (
    AgentScopeCompat,
    EvaluationRef,
    ExpertBundle,
    FileEntry,
    KnowledgeRef,
    MCPRef,
    ModelRouteRef,
    PublisherSignature,
    SandboxRef,
    SkillRef,
    SOPRef,
    SourceProvenance,
    SubExpertRef,
)


def _req(data: dict[str, Any], key: str) -> Any:
    if key not in data:
        raise ValueError(f"missing field {key!r}")
    return data[key]


def _as_bool(value: Any, *, field: str) -> bool:
    if value is True or value is False:
        return value
    raise ValueError(f"{field} must be a boolean, got {value!r}")


def _required(item: dict[str, Any], default: bool = True) -> bool:
    if "required" not in item:
        return default
    return _as_bool(item["required"], field="required")


def _as_object_list(value: Any, *, field: str) -> list[dict[str, Any]]:
    if value is None:
        return []
    if isinstance(value, str) or not isinstance(value, list | tuple):
        raise ValueError(f"{field} must be a list of objects")
    items: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            raise ValueError(f"{field} items must be objects")
        items.append(item)
    return items


def _as_str_tuple(value: Any, *, field: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str) or not isinstance(value, list | tuple):
        raise ValueError(f"{field} must be a list of strings")
    return tuple(str(item) for item in value)


def bundle_from_dict(data: dict[str, Any]) -> ExpertBundle:
    sandbox_raw = data.get("sandbox")
    evaluation_raw = data.get("evaluation")
    signature_raw = data.get("signature")
    return ExpertBundle(
        schema_version=str(_req(data, "schema_version")),
        expert_id=str(_req(data, "expert_id")),
        expert_version=str(_req(data, "expert_version")),
        name=str(_req(data, "name")),
        description=str(data.get("description") or ""),
        created_at=str(_req(data, "created_at")),
        agentscope=AgentScopeCompat(
            compatible=str(_req(_req(data, "agentscope"), "compatible"))
        ),
        source=SourceProvenance(
            commit=str(_req(_req(data, "source"), "commit")),
            tag=data["source"].get("tag"),
            repository=data["source"].get("repository"),
        ),
        files=tuple(
            FileEntry(
                path=str(item["path"]),
                sha256=str(item["sha256"]),
                size=int(item["size"]),
                media_type=item.get("media_type"),
            )
            for item in _as_object_list(data.get("files"), field="files")
        ),
        skills=tuple(
            SkillRef(
                skill_id=str(item["skill_id"]),
                version=str(item["version"]),
                sha256=str(item["sha256"]),
                source=str(item["source"]),
                mount_mode=str(item.get("mount_mode") or "readonly"),
                compatibility=item.get("compatibility"),
                required=_required(item),
            )
            for item in _as_object_list(data.get("skills"), field="skills")
        ),
        mcp=tuple(
            MCPRef(
                mcp_id=str(item["mcp_id"]),
                version=str(item["version"]),
                transport=str(item["transport"]),
                endpoint_ref=str(item["endpoint_ref"]),
                tool_allowlist=_as_str_tuple(
                    item.get("tool_allowlist"), field="tool_allowlist"
                ),
                required=_required(item),
            )
            for item in _as_object_list(data.get("mcp"), field="mcp")
        ),
        knowledge=tuple(
            KnowledgeRef(
                partition_id=str(item["partition_id"]),
                rule_version=str(item["rule_version"]),
                required=_required(item),
            )
            for item in _as_object_list(data.get("knowledge"), field="knowledge")
        ),
        sub_experts=tuple(
            SubExpertRef(
                expert_id=str(item["expert_id"]),
                version=str(item["version"]),
                required=_required(item),
            )
            for item in _as_object_list(data.get("sub_experts"), field="sub_experts")
        ),
        sops=tuple(
            SOPRef(
                sop_id=str(item["sop_id"]),
                version=str(item["version"]),
                sha256=str(item["sha256"]),
                path=str(item["path"]),
                required=_required(item),
            )
            for item in _as_object_list(data.get("sops"), field="sops")
        ),
        sandbox=(
            None
            if sandbox_raw is None
            else SandboxRef(
                image=str(sandbox_raw["image"]),
                digest=str(sandbox_raw["digest"]),
                required=_required(sandbox_raw),
            )
        ),
        model_routes=tuple(
            ModelRouteRef(
                route_id=str(item["route_id"]),
                version=str(item["version"]),
                required=_required(item),
            )
            for item in _as_object_list(data.get("model_routes"), field="model_routes")
        ),
        evaluation=(
            None
            if evaluation_raw is None
            else EvaluationRef(
                evidence_id=str(evaluation_raw["evidence_id"]),
                report_sha256=str(evaluation_raw["report_sha256"]),
                dataset_version=str(evaluation_raw["dataset_version"]),
                gate_status=str(evaluation_raw["gate_status"]),
            )
        ),
        signature=(
            None
            if signature_raw is None
            else PublisherSignature(
                algorithm=str(signature_raw["algorithm"]),
                key_id=str(signature_raw["key_id"]),
                signature=str(signature_raw["signature"]),
                signed_at=str(signature_raw["signed_at"]),
                signed_payload_sha256=str(signature_raw["signed_payload_sha256"]),
            )
        ),
    )
