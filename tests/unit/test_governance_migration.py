"""Schema v9: active-binding uniqueness plus phase-2 columns."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from agentscope_extensions.adapters.agentscope.client import AgentScopeClient
from agentscope_extensions.api.app import create_app
from agentscope_extensions.auth.verifiers import MockJwtVerifier
from agentscope_extensions.config import Settings
from agentscope_extensions.experts.db import SCHEMA_VERSION, connect, migrate

pytestmark = pytest.mark.unit

ACTIVE_INDEX = "uq_experts_active_agent"


def _indexes(conn: sqlite3.Connection) -> set[str]:
    return {
        row["name"] for row in conn.execute("PRAGMA index_list(experts)").fetchall()
    }


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}


def _tables(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    return {row["name"] for row in rows}


def _insert_expert(
    conn: sqlite3.Connection,
    expert_id: str,
    agent_id: str,
    *,
    status: str = "active",
    deleted_at: str | None = None,
) -> None:
    conn.execute(
        "INSERT INTO experts("
        "expert_id, agent_id, name, description, owner_id, status, "
        "category_id, folder_id, created_at, updated_at, deleted_at"
        ") VALUES (?,?,'Legacy','','user-admin',?,NULL,NULL,?,?,?)",
        (
            expert_id,
            agent_id,
            status,
            "2026-01-01T00:00:00+00:00",
            "2026-01-01T00:00:00+00:00",
            deleted_at,
        ),
    )
    conn.commit()


def test_fresh_database_is_current_schema(tmp_path: Path) -> None:
    conn = connect(tmp_path / "fresh.db")
    migrate(conn)

    version = conn.execute("SELECT MAX(version) AS v FROM schema_version").fetchone()[
        "v"
    ]
    assert "workbench_intent" in _tables(conn)
    assert "expert_draft" in _tables(conn)
    assert version == SCHEMA_VERSION == 13
    assert "platform_member" in _tables(conn)
    assert "governance_credential" in _tables(conn)
    assert "governance_session" in _tables(conn)
    assert "username" in _columns(conn, "platform_member")
    assert "session_epoch" in _columns(conn, "platform_member")
    assert "native_user_id" in _columns(conn, "platform_member")
    assert "expert_delegation" in _tables(conn)
    assert "employee_native_mapping" in _tables(conn)
    assert "requested_permissions" in _columns(conn, "subscription_request")
    assert "approved_permissions" in _columns(conn, "subscription_request")
    assert "valid_until" in _columns(conn, "subscription_request")
    assert "input_digest" in _columns(conn, "invocation")
    assert "app_id" in _columns(conn, "invocation")
    assert ACTIVE_INDEX in _indexes(conn)
    assert "expert_audit" in _tables(conn)
    assert "expert_binding_conflicts" in _tables(conn)
    assert "native_owner_id" in _columns(conn, "experts")
    assert _columns(conn, "expert_audit") == {
        "id",
        "actor_id",
        "action",
        "expert_id",
        "agent_id",
        "result",
        "detail_json",
        "created_at",
    }
    conn.close()


def test_archived_rows_do_not_consume_the_active_slot(tmp_path: Path) -> None:
    conn = connect(tmp_path / "archived.db")
    migrate(conn)
    _insert_expert(
        conn,
        "exp_old",
        "rec_1",
        status="archived",
        deleted_at="2026-01-02T00:00:00+00:00",
    )
    _insert_expert(conn, "exp_new", "rec_1")
    with pytest.raises(sqlite3.IntegrityError):
        _insert_expert(conn, "exp_third", "rec_1", status="draft")
    conn.close()


def test_existing_duplicates_are_quarantined_not_merged(tmp_path: Path) -> None:
    path = tmp_path / "legacy.db"
    conn = connect(path)
    migrate(conn)
    # Simulate a pre-v8 database that never had the uniqueness guarantee.
    conn.execute(f"DROP INDEX {ACTIVE_INDEX}")
    _insert_expert(conn, "exp_a", "rec_dup")
    _insert_expert(conn, "exp_b", "rec_dup", status="draft")
    _insert_expert(conn, "exp_solo", "rec_solo")

    migrate(conn)
    assert ACTIVE_INDEX not in _indexes(conn)
    conflicts = conn.execute("SELECT * FROM expert_binding_conflicts").fetchall()
    assert [row["agent_id"] for row in conflicts] == ["rec_dup"]
    assert "exp_a" in conflicts[0]["expert_ids_json"]
    assert "exp_b" in conflicts[0]["expert_ids_json"]
    assert conflicts[0]["detected_at"]
    # Nothing was deleted or merged.
    assert conn.execute("SELECT COUNT(*) AS c FROM experts").fetchone()["c"] == 3

    # Re-running is safe and does not duplicate the conflict record.
    migrate(conn)
    assert (
        conn.execute("SELECT COUNT(*) AS c FROM expert_binding_conflicts").fetchone()[
            "c"
        ]
        == 1
    )
    conn.close()


def test_conflict_clears_and_index_lands_once_resolved(tmp_path: Path) -> None:
    conn = connect(tmp_path / "resolve.db")
    migrate(conn)
    conn.execute(f"DROP INDEX {ACTIVE_INDEX}")
    _insert_expert(conn, "exp_a", "rec_dup")
    _insert_expert(conn, "exp_b", "rec_dup")
    migrate(conn)
    assert ACTIVE_INDEX not in _indexes(conn)

    conn.execute(
        "UPDATE experts SET status='archived', deleted_at=? WHERE expert_id='exp_b'",
        ("2026-01-03T00:00:00+00:00",),
    )
    conn.commit()
    migrate(conn)

    assert ACTIVE_INDEX in _indexes(conn)
    assert (
        conn.execute("SELECT COUNT(*) AS c FROM expert_binding_conflicts").fetchone()[
            "c"
        ]
        == 0
    )
    conn.close()


def test_conflicted_agent_blocks_writes_and_shows_conflict_relation(
    tmp_path: Path,
    mock_verifier: MockJwtVerifier,
    admin_token: str,
    as_mock,
) -> None:
    db_path = tmp_path / "blocked.db"
    conn = connect(db_path)
    migrate(conn)
    conn.execute(f"DROP INDEX {ACTIVE_INDEX}")
    _insert_expert(conn, "exp_a", "rec_dup")
    _insert_expert(conn, "exp_b", "rec_dup")
    migrate(conn)
    conn.close()

    as_mock.agents["rec_dup"] = {
        "id": "rec_dup",
        "user_id": "user-admin",
        "editable": True,
        "data": {"id": "data_rec_dup", "name": "Duplicated"},
    }
    settings = Settings(
        auth_mode="mock",
        native_identity_mode="identity_dev_only",
        mock_token_issuer="agentscope-extensions-mock",
        mock_token_audience="agentscope-extensions",
        mock_jwt_secret="phase1-test-secret-32bytes-minimum!!",
        agentscope_base_url="http://agentscope.test",
        sqlite_path=db_path,
    )
    app = create_app(
        settings,
        jwt_verifier=mock_verifier,
        agentscope_client=AgentScopeClient(
            settings.agentscope_base_url,
            transport=httpx.MockTransport(as_mock.handler),
        ),
        sqlite_path=db_path,
    )
    headers = {"Authorization": f"Bearer {admin_token}"}
    with TestClient(app) as client:
        blocked = client.post(
            "/api/v1/experts",
            headers=headers,
            json={"name": "X", "mode": "bind_existing", "agent_id": "rec_dup"},
        )
        assert blocked.status_code == 409
        assert blocked.json()["detail"]["error_code"] == "BINDING_CONFLICT"

        overview = client.get(
            "/api/v1/expert-governance/overview",
            headers=headers,
        ).json()
        row = next(i for i in overview["items"] if i["agent_id"] == "rec_dup")
        assert row["relation"] == "conflict"
        assert row["expert"] is None
        assert row["capabilities"]["can_bind"] is False
