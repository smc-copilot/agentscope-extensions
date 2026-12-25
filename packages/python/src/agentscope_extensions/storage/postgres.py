"""PostgreSQL connection and schema migrate.

Unit tests stay on sqlite. This module is used only when
``storage_backend=postgresql`` and must fail closed if psycopg is missing
or the server rejects the connection.
"""

from __future__ import annotations

from importlib import resources
from typing import Any

from agentscope_extensions.experts.db import SCHEMA_VERSION
from agentscope_extensions.storage.sql import adapt_placeholders

_SCHEMA_PACKAGES = (
    "agentscope_extensions.experts",
    "agentscope_extensions.authz",
    "agentscope_extensions.runtime",
    "agentscope_extensions.resources",
)

_PHASE2_COLUMNS = (
    ("subscription_request", "requested_permissions", "TEXT"),
    ("subscription_request", "approved_permissions", "TEXT"),
    ("subscription_request", "expires_at", "TEXT"),
    ("subscription_request", "valid_until", "TEXT"),
    ("invocation", "input_digest", "TEXT"),
    ("invocation", "app_id", "TEXT"),
)


def statements_from_script(script: str) -> list[str]:
    """Split a sqlite-oriented script into statements PostgreSQL can run."""
    kept: list[str] = []
    for line in script.splitlines():
        stripped = line.strip()
        if stripped.startswith("--") or stripped.upper().startswith("PRAGMA"):
            continue
        kept.append(line)
    parts: list[str] = []
    for chunk in "\n".join(kept).split(";"):
        stmt = chunk.strip()
        if stmt:
            parts.append(stmt)
    return parts


class PgConnection:
    """psycopg connection that accepts sqlite-style ``?`` placeholders."""

    def __init__(self, raw: Any) -> None:
        self._raw = raw

    def execute(self, sql: str, params: Any = ()):  # noqa: ANN201
        adapted = adapt_placeholders(sql, "postgresql")
        return self._raw.execute(adapted, params or ())

    def commit(self) -> None:
        self._raw.commit()

    def rollback(self) -> None:
        self._raw.rollback()

    def close(self) -> None:
        self._raw.close()


def open_postgres(database_url: str | None) -> PgConnection:
    if not database_url or not database_url.strip():
        raise RuntimeError(
            "database_url is required when storage_backend is postgresql"
        )
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError as exc:
        raise RuntimeError(
            "psycopg is required when storage_backend is postgresql"
        ) from exc
    try:
        raw = psycopg.connect(database_url, row_factory=dict_row)
    except Exception as exc:
        raise RuntimeError("postgresql connection failed") from exc
    migrate_postgres(raw)
    return PgConnection(raw)


def migrate_postgres(conn: Any) -> None:
    """Apply package schemas and additive columns. Does not delete data."""
    for package in _SCHEMA_PACKAGES:
        script = (
            resources.files(package).joinpath("schema.sql").read_text(encoding="utf-8")
        )
        for statement in statements_from_script(script):
            conn.execute(statement)
    for table, column, declaration in _PHASE2_COLUMNS:
        _add_column(conn, table, column, declaration)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS employee_native_mapping ("
        "employee_id TEXT PRIMARY KEY, "
        "native_user_id TEXT NOT NULL, "
        "source TEXT, "
        "created_at TEXT NOT NULL, "
        "updated_at TEXT NOT NULL)"
    )
    from agentscope_extensions.experts.db import (
        _ensure_governance_account_storage,
        _ensure_platform_members,
    )

    _ensure_platform_members(conn)
    _ensure_governance_account_storage(conn)
    row = conn.execute("SELECT MAX(version) AS version FROM schema_version").fetchone()
    current = 0 if row is None or row["version"] is None else int(row["version"])
    if current < SCHEMA_VERSION:
        conn.execute(
            "INSERT INTO schema_version(version) VALUES (%s) ON CONFLICT DO NOTHING",
            (SCHEMA_VERSION,),
        )
    conn.commit()


def _add_column(conn: Any, table: str, column: str, declaration: str) -> None:
    found = conn.execute(
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_name = %s AND column_name = %s",
        (table, column),
    ).fetchone()
    if found is None:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {declaration}")
