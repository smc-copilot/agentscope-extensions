"""SQLite connection helpers and schema migration."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 13

ACTIVE_BINDING_INDEX = "uq_experts_active_agent"
ACTIVE_BINDING_PREDICATE = "deleted_at IS NULL AND status IN ('draft','active')"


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


def _ensure_expert_audit(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS expert_audit ("
        "id TEXT PRIMARY KEY,"
        "actor_id TEXT NOT NULL,"
        "action TEXT NOT NULL,"
        "expert_id TEXT,"
        "agent_id TEXT,"
        "result TEXT NOT NULL,"
        "detail_json TEXT,"
        "created_at TEXT NOT NULL"
        ")"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_expert_audit_agent ON expert_audit(agent_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_expert_audit_expert ON expert_audit(expert_id)"
    )


def _ensure_binding_conflicts(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS expert_binding_conflicts ("
        "agent_id TEXT PRIMARY KEY,"
        "expert_ids_json TEXT NOT NULL,"
        "detected_at TEXT NOT NULL"
        ")"
    )


def _ensure_native_owner_column(conn: sqlite3.Connection) -> None:
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(experts)").fetchall()}
    if "native_owner_id" not in cols:
        conn.execute("ALTER TABLE experts ADD COLUMN native_owner_id TEXT")


def _ensure_active_binding_unique(conn: sqlite3.Connection) -> list[str]:
    """One active binding per ``agent_id``, or quarantine the existing dupes.

    Returns the conflicting agent ids. Duplicates are never merged or deleted:
    the unique index is withheld and writes for those agents are blocked until
    an operator resolves them.
    """
    duplicates = conn.execute(
        "SELECT agent_id FROM experts "
        f"WHERE {ACTIVE_BINDING_PREDICATE} "
        "GROUP BY agent_id HAVING COUNT(*) > 1"
    ).fetchall()
    conflicting = [row["agent_id"] for row in duplicates]
    stale = conn.execute("SELECT agent_id FROM expert_binding_conflicts").fetchall()
    for row in stale:
        if row["agent_id"] not in conflicting:
            conn.execute(
                "DELETE FROM expert_binding_conflicts WHERE agent_id = ?",
                (row["agent_id"],),
            )
    if not conflicting:
        conn.execute(
            f"CREATE UNIQUE INDEX IF NOT EXISTS {ACTIVE_BINDING_INDEX} "
            f"ON experts(agent_id) WHERE {ACTIVE_BINDING_PREDICATE}"
        )
        return []
    detected_at = datetime.now(UTC).isoformat()
    for agent_id in conflicting:
        rows = conn.execute(
            "SELECT expert_id FROM experts "
            f"WHERE agent_id = ? AND {ACTIVE_BINDING_PREDICATE} "
            "ORDER BY created_at ASC, expert_id ASC",
            (agent_id,),
        ).fetchall()
        conn.execute(
            "INSERT INTO expert_binding_conflicts("
            "agent_id, expert_ids_json, detected_at) VALUES (?,?,?) "
            "ON CONFLICT(agent_id) DO UPDATE SET "
            "expert_ids_json = excluded.expert_ids_json",
            (
                agent_id,
                json.dumps([r["expert_id"] for r in rows]),
                detected_at,
            ),
        )
    return conflicting


def _ensure_column(
    conn: sqlite3.Connection,
    table: str,
    column: str,
    declaration: str,
) -> None:
    cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if cols and column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {declaration}")


def _ensure_phase2_columns(conn: sqlite3.Connection) -> None:
    """Additive columns and the employee→native user map (schema v9)."""
    for column in (
        "requested_permissions",
        "approved_permissions",
        "expires_at",
        "valid_until",
    ):
        _ensure_column(conn, "subscription_request", column, "TEXT")
    _ensure_column(conn, "invocation", "input_digest", "TEXT")
    _ensure_column(conn, "invocation", "app_id", "TEXT")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS employee_native_mapping ("
        "employee_id TEXT PRIMARY KEY, "
        "native_user_id TEXT NOT NULL, "
        "source TEXT, "
        "created_at TEXT NOT NULL, "
        "updated_at TEXT NOT NULL)"
    )


def _ensure_platform_members(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS platform_member ("
        "member_id TEXT PRIMARY KEY,"
        "identity_source TEXT NOT NULL,"
        "external_subject TEXT NOT NULL,"
        "display_name TEXT,"
        "dept_id TEXT,"
        "status TEXT NOT NULL,"
        "version INTEGER NOT NULL,"
        "mapping_status TEXT NOT NULL,"
        "identity_checked_at TEXT,"
        "created_at TEXT NOT NULL,"
        "updated_at TEXT NOT NULL,"
        "username TEXT,"
        "session_epoch INTEGER NOT NULL DEFAULT 0,"
        "native_user_id TEXT,"
        "UNIQUE(identity_source, external_subject)"
        ")"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS platform_member_role ("
        "id TEXT PRIMARY KEY,"
        "member_id TEXT NOT NULL,"
        "role TEXT NOT NULL,"
        "granted_by TEXT NOT NULL,"
        "status TEXT NOT NULL,"
        "created_at TEXT NOT NULL,"
        "updated_at TEXT NOT NULL"
        ")"
    )
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_member_role_active "
        "ON platform_member_role(member_id, role) WHERE status = 'active'"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS expert_delegation ("
        "id TEXT PRIMARY KEY,"
        "member_id TEXT NOT NULL,"
        "expert_id TEXT NOT NULL,"
        "status TEXT NOT NULL,"
        "granted_by TEXT NOT NULL,"
        "valid_from TEXT,"
        "valid_until TEXT,"
        "revoked_at TEXT,"
        "created_at TEXT NOT NULL,"
        "updated_at TEXT NOT NULL"
        ")"
    )
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_delegation_active "
        "ON expert_delegation(member_id, expert_id) WHERE status = 'active'"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS platform_member_audit ("
        "id TEXT PRIMARY KEY,"
        "member_id TEXT NOT NULL,"
        "actor_id TEXT NOT NULL,"
        "action TEXT NOT NULL,"
        "reason TEXT,"
        "detail_json TEXT,"
        "created_at TEXT NOT NULL"
        ")"
    )


def _ensure_governance_account_storage(conn: Any) -> None:
    """Governance usernames, password hashes, and server-side sessions.

    Fresh installs get the columns from ``_ensure_platform_members``. Existing
    databases gain them here. Password hashes live only in
    ``governance_credential``.
    """
    if isinstance(conn, sqlite3.Connection):
        _ensure_column(conn, "platform_member", "username", "TEXT")
        _ensure_column(
            conn,
            "platform_member",
            "session_epoch",
            "INTEGER NOT NULL DEFAULT 0",
        )
        _ensure_column(conn, "platform_member", "native_user_id", "TEXT")
    else:
        for column, declaration in (
            ("username", "TEXT"),
            ("session_epoch", "INTEGER NOT NULL DEFAULT 0"),
            ("native_user_id", "TEXT"),
        ):
            found = conn.execute(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_name = %s AND column_name = %s",
                ("platform_member", column),
            ).fetchone()
            if found is None:
                conn.execute(
                    f"ALTER TABLE platform_member ADD COLUMN {column} {declaration}"
                )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS governance_credential ("
        "member_id TEXT PRIMARY KEY,"
        "password_hash TEXT NOT NULL,"
        "salt TEXT NOT NULL,"
        "scrypt_n INTEGER NOT NULL,"
        "scrypt_r INTEGER NOT NULL,"
        "scrypt_p INTEGER NOT NULL,"
        "changed_at TEXT NOT NULL,"
        "must_change INTEGER NOT NULL"
        ")"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS governance_session ("
        "session_hash TEXT PRIMARY KEY,"
        "member_id TEXT NOT NULL,"
        "epoch INTEGER NOT NULL,"
        "expires_at TEXT NOT NULL,"
        "created_at TEXT NOT NULL"
        ")"
    )
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_governance_username "
        "ON platform_member(username) "
        "WHERE identity_source = 'governance' AND username IS NOT NULL"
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
    if current < 8:
        _ensure_expert_audit(conn)
        _ensure_binding_conflicts(conn)
        _ensure_native_owner_column(conn)
        conn.execute(
            "INSERT INTO schema_version(version) VALUES (?)",
            (8,),
        )
        current = 8
    if current < 9:
        _ensure_phase2_columns(conn)
        conn.execute(
            "INSERT INTO schema_version(version) VALUES (?)",
            (9,),
        )
        current = 9
    if current < 10:
        _ensure_platform_members(conn)
        conn.execute(
            "INSERT INTO schema_version(version) VALUES (?)",
            (10,),
        )
        current = 10
    if current < 11:
        _ensure_governance_account_storage(conn)
        conn.execute(
            "INSERT INTO schema_version(version) VALUES (?)",
            (11,),
        )
        current = 11
    if current < 12:
        conn.execute("INSERT INTO schema_version(version) VALUES (?)", (12,))
        current = 12
    if current < 13:
        conn.execute("INSERT INTO schema_version(version) VALUES (?)", (13,))
        current = 13
    # Fresh installs via schema.sql still need the unique indexes and orphan
    # table (schema.sql creates tables; unique indexes are migration-only
    # because an upgraded database may still hold duplicates).
    _ensure_orphan_agents(conn)
    _ensure_folder_name_unique(conn)
    _ensure_expert_audit(conn)
    _ensure_binding_conflicts(conn)
    _ensure_native_owner_column(conn)
    _ensure_phase2_columns(conn)
    _ensure_platform_members(conn)
    _ensure_governance_account_storage(conn)
    _ensure_active_binding_unique(conn)
    conn.commit()


class ConnectionGuard:
    """Serialize access to a shared database connection across requests."""

    def __init__(self, conn: Any) -> None:
        self.conn = conn
        self.lock = threading.RLock()
