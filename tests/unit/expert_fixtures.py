"""Shared builders for expert-management tests."""

from __future__ import annotations

from agentscope_extensions.bundle.canonical import sha256_bytes
from agentscope_extensions.release.catalog import InMemoryResourceCatalog
from agentscope_extensions.release.models import (
    ResourceAvailability,
    ResourceKind,
    ResourceRecord,
)

SOP_PATH = "sops/intake.md"
SOP_BODY = b"# Intake SOP\nConfirm identity. Do not store secrets.\n"
SKILL_SHA = sha256_bytes(b"skill-contract-review-3.1.0")
SOP_SHA = sha256_bytes(SOP_BODY)
SANDBOX_DIGEST = "sha256:" + "ab" * 32
COMMIT = "2a736ad65c8be91f59717bb6093af0d8f7633a98"


def sample_files() -> dict[str, bytes]:
    return {SOP_PATH: SOP_BODY}


def skill_sha_for(version: str) -> str:
    if version == "3.1.0":
        return SKILL_SHA
    return sha256_bytes(f"skill-contract-review-{version}".encode())


def sample_manifest(
    *,
    expert_id: str = "legal-advisor",
    expert_version: str = "1.0.0",
    skill_version: str = "3.1.0",
    include_optional: bool = False,
) -> dict:
    skill_sha = skill_sha_for(skill_version)
    manifest: dict = {
        "schema_version": "1.0",
        "expert_id": expert_id,
        "expert_version": expert_version,
        "name": "Legal Advisor",
        "description": "Enterprise legal intake expert.",
        "agentscope": {"compatible": "==2.0.13"},
        "source": {
            "commit": COMMIT,
            "tag": "v1.0.0",
            "repository": "https://github.com/smc-copilot/agentscope-extensions",
        },
        "skills": [
            {
                "skill_id": "contract-review",
                "version": skill_version,
                "sha256": skill_sha,
                "source": "skillhub://contract-review@3.1.0",
                "mount_mode": "readonly",
                "compatibility": ">=2.0.13,<2.1",
                "required": True,
            }
        ],
        "mcp": [
            {
                "mcp_id": "erp-query",
                "version": "1.0.4",
                "transport": "http",
                "endpoint_ref": "erp-query",
                "tool_allowlist": ["search_orders"],
                "required": True,
            }
        ],
        "knowledge": [
            {
                "partition_id": "legal-cn",
                "rule_version": "2026.11.01",
                "required": True,
            }
        ],
        "sops": [
            {
                "sop_id": "intake",
                "version": "1.0.0",
                "sha256": SOP_SHA,
                "path": SOP_PATH,
                "required": True,
            }
        ],
        "sandbox": {
            "image": "ghcr.io/example/legal-sandbox",
            "digest": SANDBOX_DIGEST,
            "required": True,
        },
        "model_routes": [
            {
                "route_id": "default-chat",
                "version": "1.0.0",
                "required": True,
            }
        ],
        "sub_experts": [
            {
                "expert_id": "citation-checker",
                "version": "2.0.0",
                "required": True,
            }
        ],
    }
    if include_optional:
        manifest["mcp"].append(
            {
                "mcp_id": "optional-search",
                "version": "0.1.0",
                "transport": "sse",
                "endpoint_ref": "optional-search",
                "required": False,
            }
        )
    return manifest


def populated_catalog(*, runtime: str = "2.0.13") -> InMemoryResourceCatalog:
    catalog = InMemoryResourceCatalog(runtime_version=runtime)
    records = [
        ResourceRecord(
            kind=ResourceKind.SKILL,
            resource_id="contract-review",
            version="3.1.0",
            availability=ResourceAvailability.AVAILABLE,
            sha256=SKILL_SHA,
            source="skillhub://contract-review@3.1.0",
            runtime_compat=">=2.0.13,<2.1",
        ),
        ResourceRecord(
            kind=ResourceKind.SKILL,
            resource_id="contract-review",
            version="3.2.0",
            availability=ResourceAvailability.AVAILABLE,
            sha256=sha256_bytes(b"skill-contract-review-3.2.0"),
            source="skillhub://contract-review@3.2.0",
        ),
        ResourceRecord(
            kind=ResourceKind.MCP,
            resource_id="erp-query",
            version="1.0.4",
            availability=ResourceAvailability.AVAILABLE,
            source="mcp://erp-query",
        ),
        ResourceRecord(
            kind=ResourceKind.WEKNORA,
            resource_id="legal-cn",
            version="2026.11.01",
            availability=ResourceAvailability.AVAILABLE,
        ),
        ResourceRecord(
            kind=ResourceKind.SOP,
            resource_id="intake",
            version="1.0.0",
            availability=ResourceAvailability.AVAILABLE,
            sha256=SOP_SHA,
        ),
        ResourceRecord(
            kind=ResourceKind.SANDBOX_IMAGE,
            resource_id="ghcr.io/example/legal-sandbox",
            version=SANDBOX_DIGEST,
            availability=ResourceAvailability.AVAILABLE,
        ),
        ResourceRecord(
            kind=ResourceKind.MODEL_ROUTE,
            resource_id="default-chat",
            version="1.0.0",
            availability=ResourceAvailability.AVAILABLE,
        ),
        ResourceRecord(
            kind=ResourceKind.SUB_EXPERT,
            resource_id="citation-checker",
            version="2.0.0",
            availability=ResourceAvailability.AVAILABLE,
        ),
        ResourceRecord(
            kind=ResourceKind.AGENTSCOPE,
            resource_id="core",
            version="2.0.13",
            availability=ResourceAvailability.AVAILABLE,
            source="agentscope",
        ),
    ]
    for record in records:
        catalog.add(record)
    return catalog
