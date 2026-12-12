"""Version diff over locked dependencies."""

from __future__ import annotations

import pytest
from tests.unit.expert_fixtures import populated_catalog, sample_files, sample_manifest

from agentscope_extensions.expert import create_expert_management

pytestmark = pytest.mark.unit


def test_diff_reports_skill_version_change() -> None:
    service = create_expert_management(catalog=populated_catalog())
    service.create_draft(
        sample_manifest(expert_version="1.0.0", skill_version="3.1.0"),
        sample_files(),
        "alice",
    )
    service.create_draft(
        sample_manifest(expert_version="1.1.0", skill_version="3.2.0"),
        sample_files(),
        "alice",
    )
    diff = service.diff("legal-advisor", "1.0.0", "1.1.0")
    assert "skill" in diff.changed
    assert any(
        item.startswith("contract-review:3.1.0->3.2.0")
        for item in diff.changed["skill"]
    )
