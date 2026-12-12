"""SQLite connection helpers and schema migration."""

from __future__ import annotations

import sqlite3
import threading
from importlib import resources
from pathlib import Path

SCHEMA_VERSION = 2


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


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
    if row is None:
        conn.execute(
            "INSERT INTO schema_version(version) VALUES (?)",
            (SCHEMA_VERSION,),
        )
        current = SCHEMA_VERSION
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
    conn.commit()


class ConnectionGuard:
    """Serialize access to a shared SQLite connection across requests."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.lock = threading.RLock()
