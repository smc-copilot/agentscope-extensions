"""SQLite persistence for runtime invocations."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from agentscope_extensions.experts.db import ConnectionGuard
from agentscope_extensions.experts.models import utc_now
from agentscope_extensions.runtime.models import InvocationRecord, InvocationStatus


def _parse_dt(value: str) -> object:
    from datetime import datetime

    return datetime.fromisoformat(value)


def _dump_dt(value: object) -> str:
    from datetime import datetime

    assert isinstance(value, datetime)
    return value.isoformat()


class InvocationStore:
    def __init__(self, guard: ConnectionGuard) -> None:
        self._guard = guard

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        with self._guard.lock:
            conn = self._guard.conn
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def get_by_request_id(self, request_id: str) -> InvocationRecord | None:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM invocation WHERE request_id = ?",
                (request_id,),
            ).fetchone()
        return self._row_to_record(row) if row else None

    def get(self, invocation_id: str) -> InvocationRecord | None:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM invocation WHERE invocation_id = ?",
                (invocation_id,),
            ).fetchone()
        return self._row_to_record(row) if row else None

    def insert(self, record: InvocationRecord) -> InvocationRecord:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO invocation("
                "invocation_id, request_id, session_id, native_session_id, "
                "expert_id, agent_id, employee_id, native_user_id, message_id, "
                "status, result_summary, auth_version, error_code, "
                "input_digest, app_id, created_at, updated_at"
                ") VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    record.invocation_id,
                    record.request_id,
                    record.session_id,
                    record.native_session_id,
                    record.expert_id,
                    record.agent_id,
                    record.employee_id,
                    record.native_user_id,
                    record.message_id,
                    record.status.value,
                    record.result_summary,
                    record.auth_version,
                    record.error_code,
                    record.input_digest,
                    record.app_id,
                    _dump_dt(record.created_at),
                    _dump_dt(record.updated_at),
                ),
            )
        return record

    def update(self, record: InvocationRecord) -> InvocationRecord:
        record.updated_at = utc_now()  # type: ignore[assignment]
        with self._tx() as conn:
            conn.execute(
                "UPDATE invocation SET "
                "session_id = ?, native_session_id = ?, message_id = ?, "
                "status = ?, result_summary = ?, auth_version = ?, "
                "error_code = ?, updated_at = ? "
                "WHERE invocation_id = ? AND status NOT IN "
                "('COMPLETED', 'FAILED', 'REVOKED')",
                (
                    record.session_id,
                    record.native_session_id,
                    record.message_id,
                    record.status.value,
                    record.result_summary,
                    record.auth_version,
                    record.error_code,
                    _dump_dt(record.updated_at),
                    record.invocation_id,
                ),
            )
            row = conn.execute(
                "SELECT * FROM invocation WHERE invocation_id = ?",
                (record.invocation_id,),
            ).fetchone()
        return self._row_to_record(row) if row else record

    def _row_to_record(self, row: sqlite3.Row) -> InvocationRecord:
        return InvocationRecord(
            invocation_id=row["invocation_id"],
            request_id=row["request_id"],
            session_id=row["session_id"],
            native_session_id=row["native_session_id"],
            expert_id=row["expert_id"],
            agent_id=row["agent_id"],
            employee_id=row["employee_id"],
            native_user_id=row["native_user_id"],
            message_id=row["message_id"],
            status=InvocationStatus(row["status"]),
            result_summary=row["result_summary"],
            auth_version=int(row["auth_version"]),
            error_code=row["error_code"],
            input_digest=row["input_digest"],
            app_id=row["app_id"],
            created_at=_parse_dt(row["created_at"]),  # type: ignore[arg-type]
            updated_at=_parse_dt(row["updated_at"]),  # type: ignore[arg-type]
        )
