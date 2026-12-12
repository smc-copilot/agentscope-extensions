"""OpenAPI YAML ↔ FastAPI route contract."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from agentscope_extensions.api.app import create_app
from agentscope_extensions.config import Settings

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[2]
EXPERT_SPEC = ROOT / "packages" / "contracts" / "openapi" / "expert-api-v1.yaml"
AUTHZ_SPEC = ROOT / "packages" / "contracts" / "openapi" / "authorization-api-v1.yaml"
CHECKER = ROOT / "scripts" / "check_openapi.py"

HTTP_METHODS = frozenset(
    {"get", "post", "put", "patch", "delete", "head", "options"},
)


def _ops_from_doc(doc: dict) -> set[tuple[str, str]]:
    out: set[tuple[str, str]] = set()
    for path, item in (doc.get("paths") or {}).items():
        if not isinstance(item, dict):
            continue
        for method, op in item.items():
            if method in HTTP_METHODS and isinstance(op, dict):
                out.add((path, method))
    return out


def _merged_yaml_ops() -> set[tuple[str, str]]:
    merged: set[tuple[str, str]] = set()
    for spec in (EXPERT_SPEC, AUTHZ_SPEC):
        doc = yaml.safe_load(spec.read_text(encoding="utf-8"))
        merged |= _ops_from_doc(doc)
    return merged


def test_openapi_yaml_paths_match_fastapi(tmp_path: Path) -> None:
    settings = Settings(
        auth_mode="mock",
        mock_jwt_secret="openapi-contract-secret-32bytes!!",
        sqlite_path=tmp_path / "o.db",
    )
    app = create_app(settings)
    try:
        app_doc = app.openapi()
    finally:
        app.state.agentscope_client.close()
        app.state.db.close()

    assert _merged_yaml_ops() == _ops_from_doc(app_doc)


def test_check_openapi_script_exits_zero() -> None:
    result = subprocess.run(
        [sys.executable, str(CHECKER)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr or result.stdout
