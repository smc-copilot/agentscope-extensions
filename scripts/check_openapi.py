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
        app_ops = _ops_from_openapi(app.openapi())
    finally:
        # create_app opens SQLite outside lifespan; close before deleting tmp.
        app.state.agentscope_client.close()
        app.state.db.close()

    errors = compare(yaml_ops, app_ops)
    if errors:
        print("OpenAPI route mismatch:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    # Schema sanity for Phase 1 closeout fields
    expert_doc = yaml.safe_load(EXPERT_SPEC.read_text(encoding="utf-8"))
    schemas = (expert_doc.get("components") or {}).get("schemas") or {}
    expert = schemas.get("ExpertView") or {}
    props = expert.get("properties") or {}
    if "binding_health" not in props:
        print("ExpertView missing binding_health", file=sys.stderr)
        return 1
    if "ErrorResponse" not in schemas:
        print("Missing ErrorResponse schema", file=sys.stderr)
        return 1

    print(
        f"OK merged OpenAPI ({EXPERT_SPEC.name} + {AUTHZ_SPEC.name}): "
        f"{len(yaml_ops)} operations match FastAPI; schemas checked"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
