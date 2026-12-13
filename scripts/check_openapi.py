#!/usr/bin/env python3
"""Compare FastAPI routes with the checked-in OpenAPI YAML (bidirectional)."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import yaml

from agentscope_extensions.api.app import create_app
from agentscope_extensions.config import Settings

ROOT = Path(__file__).resolve().parents[1]
EXPERT_SPEC = ROOT / "packages" / "contracts" / "openapi" / "expert-api-v1.yaml"
AUTHZ_SPEC = ROOT / "packages" / "contracts" / "openapi" / "authorization-api-v1.yaml"

HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}

# Operations whose request/response contracts are checked field-by-field, not
# just counted. Governance and expert management are the Phase 1 surface.
CONTRACT_PREFIXES = (
    "/api/v1/expert-governance",
    "/api/v1/experts",
    "/api/v1/taxonomies",
)
# FastAPI emits 422 for every operation with parameters or a body; documenting
# it on each path would add noise without adding contract value.
IGNORED_STATUS_CODES = {"422"}
REQUIRED_SCHEMAS = (
    "ErrorResponse",
    "ExpertView",
    "GovernanceOverview",
    "GovernanceItem",
    "NativeSummary",
    "ExpertSummary",
    "SourceStatus",
    "RelationState",
    "RowCapabilities",
)


def _ops_from_openapi(doc: dict) -> set[tuple[str, str]]:
    ops: set[tuple[str, str]] = set()
    for path, item in (doc.get("paths") or {}).items():
        if not isinstance(item, dict):
            continue
        for method, op in item.items():
            if method.lower() in HTTP_METHODS and isinstance(op, dict):
                ops.add((path, method.lower()))
    return ops


def _load_merged_yaml_ops() -> set[tuple[str, str]]:
    merged: set[tuple[str, str]] = set()
    for spec in (EXPERT_SPEC, AUTHZ_SPEC):
        if not spec.is_file():
            print(f"MISSING {spec}", file=sys.stderr)
            raise SystemExit(1)
        doc = yaml.safe_load(spec.read_text(encoding="utf-8"))
        if not isinstance(doc, dict) or "openapi" not in doc:
            print(f"{spec} is not a valid OpenAPI document", file=sys.stderr)
            raise SystemExit(1)
        merged |= _ops_from_openapi(doc)
    return merged


def _json_schema(container: dict) -> dict | None:
    schema = ((container.get("content") or {}).get("application/json") or {}).get(
        "schema"
    )
    return schema if isinstance(schema, dict) else None


def _references_a_schema(schema: dict | None) -> bool:
    """True when the schema is a $ref, or an array/composition of $refs."""
    if not schema:
        return False
    if "$ref" in schema:
        return True
    if schema.get("type") == "array":
        items = schema.get("items")
        return isinstance(items, dict) and _references_a_schema(items)
    for key in ("allOf", "oneOf", "anyOf"):
        members = schema.get(key)
        if isinstance(members, list):
            return any(isinstance(m, dict) and _references_a_schema(m) for m in members)
    return False


def check_operation_contracts(expert_doc: dict, app_doc: dict) -> list[str]:
    """Request/response schema refs and documented status codes."""
    errors: list[str] = []
    app_paths = app_doc.get("paths") or {}
    for path, item in (expert_doc.get("paths") or {}).items():
        if not path.startswith(CONTRACT_PREFIXES) or not isinstance(item, dict):
            continue
        for method, op in item.items():
            if method not in HTTP_METHODS or not isinstance(op, dict):
                continue
            where = f"{method.upper()} {path}"
            responses = op.get("responses") or {}
            if method in {"post", "patch", "put"}:
                body = op.get("requestBody") or {}
                if not _references_a_schema(_json_schema(body)):
                    errors.append(f"{where}: requestBody must $ref a schema")
            for code, response in responses.items():
                if not isinstance(response, dict):
                    continue
                if code == "204" or not (code.startswith("2") or code[0] in "45"):
                    continue
                if not _references_a_schema(_json_schema(response)):
                    errors.append(f"{where}: response {code} must $ref a schema")
            app_op = (app_paths.get(path) or {}).get(method) or {}
            app_codes = set(app_op.get("responses") or {}) - IGNORED_STATUS_CODES
            for code in sorted(app_codes - set(responses)):
                errors.append(f"{where}: status {code} is served but undocumented")
    return errors


def compare(yaml_ops: set[tuple[str, str]], app_ops: set[tuple[str, str]]) -> list[str]:
    errors: list[str] = []
    missing_in_yaml = sorted(app_ops - yaml_ops)
    missing_in_app = sorted(yaml_ops - app_ops)
    for path, method in missing_in_yaml:
        errors.append(f"missing in YAML: {method.upper()} {path}")
    for path, method in missing_in_app:
        errors.append(f"extra in YAML (not in FastAPI): {method.upper()} {path}")
    return errors


def main() -> int:
    yaml_ops = _load_merged_yaml_ops()

    tmp = tempfile.mkdtemp()
    settings = Settings(
        auth_mode="mock",
        mock_jwt_secret="check-openapi-secret-32bytes-min!!",
        sqlite_path=Path(tmp) / "check.db",
    )
    app = create_app(settings)
    try:
        app_doc = app.openapi()
    finally:
        # create_app opens SQLite outside lifespan; close before deleting tmp.
        app.state.agentscope_client.close()
        app.state.db.close()

    errors = compare(yaml_ops, _ops_from_openapi(app_doc))
    if errors:
        print("OpenAPI route mismatch:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    expert_doc = yaml.safe_load(EXPERT_SPEC.read_text(encoding="utf-8"))
    schemas = (expert_doc.get("components") or {}).get("schemas") or {}
    missing = [name for name in REQUIRED_SCHEMAS if name not in schemas]
    if missing:
        print(f"Missing schemas: {', '.join(missing)}", file=sys.stderr)
        return 1
    expert_props = (schemas.get("ExpertView") or {}).get("properties") or {}
    for field in ("binding_health", "reason_code"):
        if field not in expert_props:
            print(f"ExpertView missing {field}", file=sys.stderr)
            return 1
    overview_props = (schemas.get("GovernanceOverview") or {}).get("properties") or {}
    for field in ("native", "governance", "items", "page", "page_size", "total"):
        if field not in overview_props:
            print(f"GovernanceOverview missing {field}", file=sys.stderr)
            return 1

    contract_errors = check_operation_contracts(expert_doc, app_doc)
    if contract_errors:
        print("OpenAPI operation contract mismatch:", file=sys.stderr)
        for err in contract_errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(
        f"OK merged OpenAPI ({EXPERT_SPEC.name} + {AUTHZ_SPEC.name}): "
        f"{len(yaml_ops)} operations match FastAPI; "
        "schemas and operation contracts checked"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
