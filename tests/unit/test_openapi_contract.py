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
SPEC = ROOT / "packages" / "contracts" / "openapi" / "expert-api-v1.yaml"
CHECKER = ROOT / "scripts" / "check_openapi.py"


def test_openapi_yaml_paths_match_fastapi(tmp_path: Path) -> None:
    doc = yaml.safe_load(SPEC.read_text(encoding="utf-8"))
    settings = Settings(
        auth_mode="mock",
        mock_jwt_secret="openapi-contract-secret-32bytes!!",
        sqlite_path=tmp_path / "o.db",
    )
    app_doc = create_app(settings).openapi()

    def ops(d: dict) -> set[tuple[str, str]]:
        out: set[tuple[str, str]] = set()
        for path, item in (d.get("paths") or {}).items():
            for method, op in item.items():
                if method in {
                    "get",
                    "post",
                    "put",
                    "patch",
                    "delete",
                    "head",
                    "options",
                } and isinstance(op, dict):
                    out.add((path, method))
        return out

    assert ops(doc) == ops(app_doc)


def test_check_openapi_script_exits_zero() -> None:
    result = subprocess.run(
        [sys.executable, str(CHECKER)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr or result.stdout
