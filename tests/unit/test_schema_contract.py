"""Keep the contracts copy of ExpertBundle schema identical to the runtime copy."""

from __future__ import annotations

from pathlib import Path

import pytest

from agentscope_extensions.bundle.schema import load_schema

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[2]


def test_contract_schema_matches_runtime_schema() -> None:
    runtime = (
        ROOT
        / "packages/python/src/agentscope_extensions"
        / "bundle/schemas/expert-bundle-v1.json"
    ).read_text(encoding="utf-8")
    contract = (
        ROOT / "packages/contracts/json-schema/expert-bundle-v1.json"
    ).read_text(encoding="utf-8")
    assert runtime == contract
    schema = load_schema()
    assert schema["title"] == "ExpertBundle"
    assert schema["properties"]["schema_version"]["const"] == "1.0"
