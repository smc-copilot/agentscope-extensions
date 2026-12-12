"""SQLite connection helpers and schema migration."""

from __future__ import annotations

import sqlite3
import threading
from importlib import resources
from pathlib import Path

SCHEMA_VERSION = 7


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def _ensure_orphan_agents(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS orphan_agents ("
        "id TEXT PRIMARY KEY,"
        "agent_id TEXT NOT NULL,"
        "owner_id TEXT NOT NULL,"
        "error TEXT NOT NULL,"
        "created_at TEXT NOT NULL"
        ")"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_orphan_agents_agent ON orphan_agents(agent_id)"
    )


def _ensure_folder_name_unique(conn: sqlite3.Connection) -> None:
    """Unique folder name per category_id (SQLite treats NULLs as distinct)."""
    indexes = {r["name"] for r in conn.execute("PRAGMA index_list(folders)").fetchall()}
    if "uq_folders_category_name" in indexes:
        return
    # Deduplicate before adding the unique index (keep oldest by created_at).
    dupes = conn.execute(
        "SELECT category_id, name, COUNT(*) AS c FROM folders "
        "GROUP BY category_id, name HAVING c > 1"
    ).fetchall()
    for row in dupes:
        keep = conn.execute(
            "SELECT id FROM folders WHERE category_id IS ? AND name = ? "
            "ORDER BY created_at ASC LIMIT 1",
            (row["category_id"], row["name"]),
        ).fetchone()
        if keep is None:
            continue
        conn.execute(
            "DELETE FROM folders WHERE category_id IS ? AND name = ? AND id != ?",
            (row["category_id"], row["name"], keep["id"]),
        )
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_folders_category_name "
        "ON folders(category_id, name)"
    )


def migrate(conn: sqlite3.Connection) -> None:
    sql = (
        resources.files("agentscope_extensions.experts")
        .joinpath("schema.sql")
        .read_text(encoding="utf-8")
    )
    conn.executescript(sql)
    row = conn.execute(
        "SELECT version FROM schema_version ORDER BY version DESC LIMIT 1",
    ).fetchone()
    current = int(row["version"]) if row is not None else 0
    if current < 2:
        cols = {
            r["name"] for r in conn.execute("PRAGMA table_info(experts)").fetchall()
        }
        if "deleted_at" not in cols:
            conn.execute("ALTER TABLE experts ADD COLUMN deleted_at TEXT")
        conn.execute(
            "INSERT INTO schema_version(version) VALUES (?)",
            (2,),
        )
        current = 2
    if current < 3:
        _ensure_orphan_agents(conn)
        _ensure_folder_name_unique(conn)
        conn.execute(
            "INSERT INTO schema_version(version) VALUES (?)",
            (3,),
        )
        current = 3
    if current < 4:
        authz_sql = (
            resources.files("agentscope_extensions.authz")
            .joinpath("schema.sql")
            .read_text(encoding="utf-8")
        )
        conn.executescript(authz_sql)
        conn.execute(
            "INSERT INTO schema_version(version) VALUES (?)",
            (4,),
        )
        current = 4
    if current < 5:
        # Fresh v4 installs already have actor_context from schema.sql;
        # upgrades from older authz tables need the column.
        audit_cols = {
            r["name"]
            for r in conn.execute("PRAGMA table_info(authorization_audit)").fetchall()
        }
        if audit_cols and "actor_context" not in audit_cols:
            conn.execute(
                "ALTER TABLE authorization_audit "
                "ADD COLUMN actor_context TEXT NOT NULL DEFAULT 'unknown'"
            )
        if not audit_cols:
            authz_sql = (
                resources.files("agentscope_extensions.authz")
                .joinpath("schema.sql")
                .read_text(encoding="utf-8")
            )
            conn.executescript(authz_sql)
        conn.execute(
            "INSERT INTO schema_version(version) VALUES (?)",
            (5,),
        )
        current = 5
    if current < 6:
        runtime_sql = (
            resources.files("agentscope_extensions.runtime")
            .joinpath("schema.sql")
            .read_text(encoding="utf-8")
        )
        conn.executescript(runtime_sql)
        conn.execute(
            "INSERT INTO schema_version(version) VALUES (?)",
            (6,),
        )
        current = 6
    if current < 7:
        resources_sql = (
            resources.files("agentscope_extensions.resources")
            .joinpath("schema.sql")
            .read_text(encoding="utf-8")
        )
        conn.executescript(resources_sql)
        conn.execute(
            "INSERT INTO schema_version(version) VALUES (?)",
            (7,),
        )
        current = 7
    # Fresh installs via schema.sql still need the unique index and orphan table
    # (schema.sql creates the table; unique index is migration-only for upgrades).
    _ensure_orphan_agents(conn)
    _ensure_folder_name_unique(conn)
    conn.commit()


class ConnectionGuard:
    """Serialize access to a shared SQLite connection across requests."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.lock = threading.RLock()
