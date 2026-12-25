"""SQLite workbench storage: migrate twice, keep one draft head."""

from pathlib import Path

import pytest

from agentscope_extensions.experts.db import SCHEMA_VERSION, connect, migrate

pytestmark = pytest.mark.unit


def test_wb_07_01_sqlite_migration_is_idempotent(tmp_path: Path):
    db = tmp_path / "wb.db"
    conn = connect(db)
    migrate(conn)
    migrate(conn)
    version = conn.execute("SELECT max(version) AS v FROM schema_version").fetchone()[0]
    assert version == SCHEMA_VERSION == 13
    tables = {
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    assert {"workbench_intent", "expert_draft", "draft_receipt"} <= tables
    heads = conn.execute("SELECT count(*) FROM expert_draft").fetchone()[0]
    assert heads == 0
    conn.close()
