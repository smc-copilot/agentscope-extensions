"""SQLite persistence for authorization (Phase 2)."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime

from agentscope_extensions.authz.models import (
    ApprovalRecord,
    AuditEvent,
    Grant,
    GrantStatus,
    Permission,
    SessionBinding,
    SessionBindingStatus,
    SubjectType,
    SubscriptionRequest,
    SubscriptionStatus,
    WorkspaceBinding,
)
from agentscope_extensions.experts.db import ConnectionGuard
from agentscope_extensions.experts.models import new_id, utc_now


def _parse_dt(value: str | None) -> datetime | None:
    if value is None:
        return None
    return datetime.fromisoformat(value)


def _dump_dt(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat()


class AuthzStore:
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

    def upsert_employee(
        self,
        employee_id: str,
        *,
        display_name: str | None = None,
        status: str = "active",
        identity_source: str | None = None,
        dept_id: str | None = None,
    ) -> None:
        now = _dump_dt(utc_now())
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO employee_identity("
                "employee_id, display_name, status, identity_source, dept_id, "
                "created_at, updated_at"
                ") VALUES (?,?,?,?,?,?,?) "
                "ON CONFLICT(employee_id) DO UPDATE SET "
                "display_name=excluded.display_name, "
                "status=excluded.status, "
                "identity_source=excluded.identity_source, "
                "dept_id=excluded.dept_id, "
                "updated_at=excluded.updated_at",
                (
                    employee_id,
                    display_name,
                    status,
                    identity_source,
                    dept_id,
                    now,
                    now,
                ),
            )

    def upsert_department(
        self,
        dept_id: str,
        name: str,
        *,
        parent_dept_id: str | None = None,
        status: str = "active",
    ) -> None:
        now = _dump_dt(utc_now())
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO department(dept_id, name, parent_dept_id, status, "
                "created_at, updated_at) VALUES (?,?,?,?,?,?) "
                "ON CONFLICT(dept_id) DO UPDATE SET "
                "name=excluded.name, "
                "parent_dept_id=excluded.parent_dept_id, "
                "status=excluded.status, "
                "updated_at=excluded.updated_at",
                (dept_id, name, parent_dept_id, status, now, now),
            )

    def bind_role(
        self,
        employee_id: str,
        role_id: str,
        *,
        source: str | None = None,
        valid_until: datetime | None = None,
    ) -> str:
        bind_id = new_id("rb")
        now = _dump_dt(utc_now())
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO role_binding(id, employee_id, role_id, source, "
                "valid_until, created_at, updated_at) VALUES (?,?,?,?,?,?,?) "
                "ON CONFLICT(employee_id, role_id) DO UPDATE SET "
                "source=excluded.source, "
                "valid_until=excluded.valid_until, "
                "updated_at=excluded.updated_at",
                (
                    bind_id,
                    employee_id,
                    role_id,
                    source,
                    _dump_dt(valid_until),
                    now,
                    now,
                ),
            )
        return bind_id

    def list_role_ids_for_employee(self, employee_id: str) -> list[str]:
        now = utc_now()
        with self._guard.lock:
            rows = self._guard.conn.execute(
                "SELECT role_id, valid_until FROM role_binding WHERE employee_id = ?",
                (employee_id,),
            ).fetchall()
        roles: list[str] = []
        for row in rows:
            until = _parse_dt(row["valid_until"])
            if until is not None and until < now:
                continue
            roles.append(row["role_id"])
        return roles

    def create_grant(self, grant: Grant) -> Grant:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO expert_grant("
                "grant_id, subject_type, subject_id, expert_id, permission, "
                "status, valid_from, valid_until, created_by, reason, "
                "created_at, updated_at"
                ") VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    grant.grant_id,
                    grant.subject_type.value,
                    grant.subject_id,
                    grant.expert_id,
                    grant.permission.value,
                    grant.status.value,
                    _dump_dt(grant.valid_from),
                    _dump_dt(grant.valid_until),
                    grant.created_by,
                    grant.reason,
                    _dump_dt(grant.created_at),
                    _dump_dt(grant.updated_at),
                ),
            )
        return grant

    def _row_to_grant(self, row: sqlite3.Row) -> Grant:
        return Grant(
            grant_id=row["grant_id"],
            subject_type=SubjectType(row["subject_type"]),
            subject_id=row["subject_id"],
            expert_id=row["expert_id"],
            permission=Permission(row["permission"]),
            status=GrantStatus(row["status"]),
            valid_from=_parse_dt(row["valid_from"]),
            valid_until=_parse_dt(row["valid_until"]),
            created_by=row["created_by"],
            reason=row["reason"],
            created_at=_parse_dt(row["created_at"]),  # type: ignore[arg-type]
            updated_at=_parse_dt(row["updated_at"]),  # type: ignore[arg-type]
        )

    def get_grant(self, grant_id: str) -> Grant | None:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM expert_grant WHERE grant_id = ?",
                (grant_id,),
            ).fetchone()
        if row is None:
            return None
        return self._row_to_grant(row)

    def list_grants_for_expert(self, expert_id: str) -> list[Grant]:
        with self._guard.lock:
            rows = self._guard.conn.execute(
                "SELECT * FROM expert_grant WHERE expert_id = ? ORDER BY created_at",
                (expert_id,),
            ).fetchall()
        return [self._row_to_grant(r) for r in rows]

    def list_active_grants_for_subject(
        self,
        subject_type: SubjectType,
        subject_id: str,
        *,
        expert_id: str | None = None,
        permission: Permission | None = None,
    ) -> list[Grant]:
        clauses = [
            "subject_type = ?",
            "subject_id = ?",
            "status IN ('active', 'denied')",
        ]
        params: list[object] = [subject_type.value, subject_id]
        if expert_id is not None:
            clauses.append("expert_id = ?")
            params.append(expert_id)
        if permission is not None:
            clauses.append("permission = ?")
            params.append(permission.value)
        sql = f"SELECT * FROM expert_grant WHERE {' AND '.join(clauses)}"
        with self._guard.lock:
            rows = self._guard.conn.execute(sql, params).fetchall()
        return [self._row_to_grant(r) for r in rows]

    def revoke_grant(self, grant_id: str, *, reason: str | None = None) -> bool:
        now = _dump_dt(utc_now())
        with self._tx() as conn:
            cur = conn.execute(
                "UPDATE expert_grant SET status = ?, reason = COALESCE(?, reason), "
                "updated_at = ? WHERE grant_id = ? AND status != ?",
                (
                    GrantStatus.REVOKED.value,
                    reason,
                    now,
                    grant_id,
                    GrantStatus.REVOKED.value,
                ),
            )
            if cur.rowcount == 0:
                row = conn.execute(
                    "SELECT status FROM expert_grant WHERE grant_id = ?",
                    (grant_id,),
                ).fetchone()
                return row is not None and row["status"] == GrantStatus.REVOKED.value
            return True

    def set_revoke_barrier(
        self,
        subject_type: SubjectType,
        subject_id: str,
        expert_id: str,
        permission: Permission,
        *,
        reason: str | None = None,
    ) -> None:
        now = _dump_dt(utc_now())
        barrier_id = new_id("bar")
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO revoke_barrier("
                "id, subject_type, subject_id, expert_id, permission, "
                "revoked_at, reason"
                ") VALUES (?,?,?,?,?,?,?) "
                "ON CONFLICT(subject_type, subject_id, expert_id, permission) "
                "DO UPDATE SET revoked_at=excluded.revoked_at, reason=excluded.reason",
                (
                    barrier_id,
                    subject_type.value,
                    subject_id,
                    expert_id,
                    permission.value,
                    now,
                    reason,
                ),
            )

    def has_revoke_barrier(
        self,
        subject_type: SubjectType,
        subject_id: str,
        expert_id: str,
        permission: Permission,
    ) -> bool:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT 1 FROM revoke_barrier WHERE subject_type = ? AND "
                "subject_id = ? AND expert_id = ? AND permission = ?",
                (
                    subject_type.value,
                    subject_id,
                    expert_id,
                    permission.value,
                ),
            ).fetchone()
        return row is not None

    def _row_to_subscription(self, row: sqlite3.Row) -> SubscriptionRequest:
        return SubscriptionRequest(
            request_id=row["request_id"],
            employee_id=row["employee_id"],
            expert_id=row["expert_id"],
            dept_id=row["dept_id"],
            reason=row["reason"] or "",
            status=SubscriptionStatus(row["status"]),
            created_at=_parse_dt(row["created_at"]),  # type: ignore[arg-type]
            updated_at=_parse_dt(row["updated_at"]),  # type: ignore[arg-type]
        )

    def create_subscription(
        self,
        request: SubscriptionRequest,
    ) -> SubscriptionRequest:
        with self._tx() as conn:
            existing = conn.execute(
                "SELECT * FROM subscription_request WHERE employee_id = ? AND "
                "expert_id = ? AND status = ?",
                (
                    request.employee_id,
                    request.expert_id,
                    SubscriptionStatus.PENDING.value,
                ),
            ).fetchone()
            if existing is not None:
                return self._row_to_subscription(existing)
            conn.execute(
                "INSERT INTO subscription_request("
                "request_id, employee_id, dept_id, expert_id, reason, status, "
                "created_at, updated_at"
                ") VALUES (?,?,?,?,?,?,?,?)",
                (
                    request.request_id,
                    request.employee_id,
                    request.dept_id,
                    request.expert_id,
                    request.reason,
                    request.status.value,
                    _dump_dt(request.created_at),
                    _dump_dt(request.updated_at),
                ),
            )
        return request

    def get_subscription(self, request_id: str) -> SubscriptionRequest | None:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM subscription_request WHERE request_id = ?",
                (request_id,),
            ).fetchone()
        if row is None:
            return None
        return self._row_to_subscription(row)

    def list_subscriptions(
        self,
        *,
        employee_id: str | None = None,
        expert_id: str | None = None,
        status: SubscriptionStatus | None = None,
    ) -> list[SubscriptionRequest]:
        clauses: list[str] = []
        params: list[object] = []
        if employee_id is not None:
            clauses.append("employee_id = ?")
            params.append(employee_id)
        if expert_id is not None:
            clauses.append("expert_id = ?")
            params.append(expert_id)
        if status is not None:
            clauses.append("status = ?")
            params.append(status.value)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._guard.lock:
            rows = self._guard.conn.execute(
                f"SELECT * FROM subscription_request {where} ORDER BY created_at DESC",
                params,
            ).fetchall()
        return [self._row_to_subscription(r) for r in rows]

    def _set_subscription_status(
        self,
        request_id: str,
        status: SubscriptionStatus,
    ) -> SubscriptionRequest | None:
        now = _dump_dt(utc_now())
        with self._tx() as conn:
            cur = conn.execute(
                "UPDATE subscription_request SET status = ?, updated_at = ? "
                "WHERE request_id = ?",
                (status.value, now, request_id),
            )
            if cur.rowcount == 0:
                return None
        return self.get_subscription(request_id)

    def approve_subscription(
        self,
        request_id: str,
        approver_id: str,
        *,
        comment: str = "",
    ) -> tuple[SubscriptionRequest | None, ApprovalRecord | None]:
        sub = self.get_subscription(request_id)
        if sub is None or sub.status != SubscriptionStatus.PENDING:
            return sub, None
        record = ApprovalRecord.new(
            request_id=request_id,
            approver_id=approver_id,
            decision="approved",
            comment=comment,
        )
        now = _dump_dt(utc_now())
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO approval_record("
                "approval_id, request_id, approver_id, decision, comment, created_at"
                ") VALUES (?,?,?,?,?,?)",
                (
                    record.approval_id,
                    record.request_id,
                    record.approver_id,
                    record.decision,
                    record.comment,
                    _dump_dt(record.created_at),
                ),
            )
            conn.execute(
                "UPDATE subscription_request SET status = ?, updated_at = ? "
                "WHERE request_id = ?",
                (SubscriptionStatus.APPROVED.value, now, request_id),
            )
        updated = self.get_subscription(request_id)
        return updated, record

    def reject_subscription(
        self,
        request_id: str,
        approver_id: str,
        *,
        comment: str = "",
    ) -> tuple[SubscriptionRequest | None, ApprovalRecord | None]:
        sub = self.get_subscription(request_id)
        if sub is None or sub.status != SubscriptionStatus.PENDING:
            return sub, None
        record = ApprovalRecord.new(
            request_id=request_id,
            approver_id=approver_id,
            decision="rejected",
            comment=comment,
        )
        now = _dump_dt(utc_now())
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO approval_record("
                "approval_id, request_id, approver_id, decision, comment, created_at"
                ") VALUES (?,?,?,?,?,?)",
                (
                    record.approval_id,
                    record.request_id,
                    record.approver_id,
                    record.decision,
                    record.comment,
                    _dump_dt(record.created_at),
                ),
            )
            conn.execute(
                "UPDATE subscription_request SET status = ?, updated_at = ? "
                "WHERE request_id = ?",
                (SubscriptionStatus.REJECTED.value, now, request_id),
            )
        return self.get_subscription(request_id), record

    def cancel_subscription(self, request_id: str) -> SubscriptionRequest | None:
        sub = self.get_subscription(request_id)
        if sub is None or sub.status != SubscriptionStatus.PENDING:
            return sub
        return self._set_subscription_status(request_id, SubscriptionStatus.CANCELLED)

    def bump_subject_version(self, subject_id: str) -> int:
        now = _dump_dt(utc_now())
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO auth_subject_version(subject_id, version, updated_at) "
                "VALUES (?, 1, ?) "
                "ON CONFLICT(subject_id) DO UPDATE SET "
                "version = version + 1, updated_at = excluded.updated_at",
                (subject_id, now),
            )
            row = conn.execute(
                "SELECT version FROM auth_subject_version WHERE subject_id = ?",
                (subject_id,),
            ).fetchone()
        return int(row["version"])

    def bump_expert_version(self, expert_id: str) -> int:
        now = _dump_dt(utc_now())
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO auth_expert_version(expert_id, version, updated_at) "
                "VALUES (?, 1, ?) "
                "ON CONFLICT(expert_id) DO UPDATE SET "
                "version = version + 1, updated_at = excluded.updated_at",
                (expert_id, now),
            )
            row = conn.execute(
                "SELECT version FROM auth_expert_version WHERE expert_id = ?",
                (expert_id,),
            ).fetchone()
        return int(row["version"])

    def get_versions(self, subject_id: str, expert_id: str) -> tuple[int, int]:
        with self._guard.lock:
            sub_row = self._guard.conn.execute(
                "SELECT version FROM auth_subject_version WHERE subject_id = ?",
                (subject_id,),
            ).fetchone()
            exp_row = self._guard.conn.execute(
                "SELECT version FROM auth_expert_version WHERE expert_id = ?",
                (expert_id,),
            ).fetchone()
        sub_v = int(sub_row["version"]) if sub_row is not None else 0
        exp_v = int(exp_row["version"]) if exp_row is not None else 0
        return sub_v, exp_v

    def create_session_binding(self, binding: SessionBinding) -> SessionBinding:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO session_binding("
                "session_id, employee_id, dept_id, expert_id, agent_id, "
                "workspace_id, auth_version, status, created_at, updated_at"
                ") VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    binding.session_id,
                    binding.employee_id,
                    binding.dept_id,
                    binding.expert_id,
                    binding.agent_id,
                    binding.workspace_id,
                    binding.auth_version,
                    binding.status.value,
                    _dump_dt(binding.created_at),
                    _dump_dt(binding.updated_at),
                ),
            )
        return binding

    def get_session_binding(self, session_id: str) -> SessionBinding | None:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM session_binding WHERE session_id = ?",
                (session_id,),
            ).fetchone()
        if row is None:
            return None
        return SessionBinding(
            session_id=row["session_id"],
            employee_id=row["employee_id"],
            dept_id=row["dept_id"],
            expert_id=row["expert_id"],
            agent_id=row["agent_id"],
            workspace_id=row["workspace_id"],
            auth_version=int(row["auth_version"]),
            status=SessionBindingStatus(row["status"]),
            created_at=_parse_dt(row["created_at"]),  # type: ignore[arg-type]
            updated_at=_parse_dt(row["updated_at"]),  # type: ignore[arg-type]
        )

    def update_session_status(
        self,
        session_id: str,
        status: SessionBindingStatus,
    ) -> SessionBinding | None:
        now = _dump_dt(utc_now())
        with self._tx() as conn:
            cur = conn.execute(
                "UPDATE session_binding SET status = ?, updated_at = ? "
                "WHERE session_id = ?",
                (status.value, now, session_id),
            )
            if cur.rowcount == 0:
                return None
        return self.get_session_binding(session_id)

    def create_workspace_binding(self, binding: WorkspaceBinding) -> WorkspaceBinding:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO workspace_binding("
                "workspace_id, session_id, employee_id, expert_id, runtime_ref, "
                "status, created_at, updated_at"
                ") VALUES (?,?,?,?,?,?,?,?)",
                (
                    binding.workspace_id,
                    binding.session_id,
                    binding.employee_id,
                    binding.expert_id,
                    binding.runtime_ref,
                    binding.status,
                    _dump_dt(binding.created_at),
                    _dump_dt(binding.updated_at),
                ),
            )
        return binding

    def claim_native_session_creation(self, workspace_id: str) -> bool:
        """Durably claim a creation before calling the native service."""
        with self._tx() as conn:
            cur = conn.execute(
                "UPDATE workspace_binding SET status = 'native_create_pending', "
                "updated_at = ? WHERE workspace_id = ? AND status = 'active' "
                "AND (runtime_ref IS NULL OR runtime_ref = '')",
                (_dump_dt(utc_now()), workspace_id),
            )
            return cur.rowcount == 1

    def finish_native_session_creation(
        self,
        workspace_id: str,
        runtime_ref: str,
    ) -> bool:
        """Publish the native ID only while our durable claim remains present."""
        with self._tx() as conn:
            cur = conn.execute(
                "UPDATE workspace_binding SET runtime_ref = ?, status = 'active', "
                "updated_at = ? WHERE workspace_id = ? "
                "AND status = 'native_create_pending' "
                "AND (runtime_ref IS NULL OR runtime_ref = '')",
                (runtime_ref, _dump_dt(utc_now()), workspace_id),
            )
            return cur.rowcount == 1

    def set_workspace_runtime_ref(
        self,
        workspace_id: str,
        runtime_ref: str,
    ) -> WorkspaceBinding | None:
        now = _dump_dt(utc_now())
        with self._tx() as conn:
            cur = conn.execute(
                "UPDATE workspace_binding SET runtime_ref = ?, updated_at = ? "
                "WHERE workspace_id = ?",
                (runtime_ref, now, workspace_id),
            )
            if cur.rowcount == 0:
                return None
        return self.get_workspace_binding(workspace_id)

    def set_workspace_runtime_ref_if_empty(
        self,
        workspace_id: str,
        runtime_ref: str,
    ) -> WorkspaceBinding | None:
        """Set ``runtime_ref`` only when currently null (concurrent create)."""
        now = _dump_dt(utc_now())
        with self._tx() as conn:
            cur = conn.execute(
                "UPDATE workspace_binding SET runtime_ref = ?, updated_at = ? "
                "WHERE workspace_id = ? AND (runtime_ref IS NULL OR runtime_ref = '')",
                (runtime_ref, now, workspace_id),
            )
            if cur.rowcount == 0:
                # Workspace missing, or another writer already set the ref.
                row = conn.execute(
                    "SELECT workspace_id FROM workspace_binding WHERE workspace_id = ?",
                    (workspace_id,),
                ).fetchone()
                if row is None:
                    return None
        return self.get_workspace_binding(workspace_id)

    def get_workspace_binding(self, workspace_id: str) -> WorkspaceBinding | None:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM workspace_binding WHERE workspace_id = ?",
                (workspace_id,),
            ).fetchone()
        if row is None:
            return None
        return WorkspaceBinding(
            workspace_id=row["workspace_id"],
            session_id=row["session_id"],
            employee_id=row["employee_id"],
            expert_id=row["expert_id"],
            runtime_ref=row["runtime_ref"],
            status=row["status"],
            created_at=_parse_dt(row["created_at"]),  # type: ignore[arg-type]
            updated_at=_parse_dt(row["updated_at"]),  # type: ignore[arg-type]
        )

    def append_audit(self, event: AuditEvent) -> AuditEvent:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO authorization_audit("
                "event_id, actor_id, actor_context, subject, expert_id, "
                "action, decision, reason, timestamp, metadata_json"
                ") VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    event.event_id,
                    event.actor_id,
                    event.actor_context,
                    event.subject,
                    event.expert_id,
                    event.action,
                    event.decision,
                    event.reason,
                    _dump_dt(event.timestamp),
                    json.dumps(event.metadata),
                ),
            )
        return event

    def enqueue_outbox(
        self,
        aggregate_id: str,
        event_type: str,
        payload: dict,
    ) -> str:
        event_id = new_id("out")
        now = _dump_dt(utc_now())
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO outbox_event("
                "event_id, aggregate_id, event_type, payload_json, created_at"
                ") VALUES (?,?,?,?,?)",
                (event_id, aggregate_id, event_type, json.dumps(payload), now),
            )
        return event_id

    def list_unpublished_outbox(self, *, limit: int = 100) -> list[dict]:
        with self._guard.lock:
            rows = self._guard.conn.execute(
                "SELECT * FROM outbox_event WHERE published_at IS NULL "
                "ORDER BY created_at LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {
                "event_id": r["event_id"],
                "aggregate_id": r["aggregate_id"],
                "event_type": r["event_type"],
                "payload": json.loads(r["payload_json"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def mark_outbox_published(self, event_id: str) -> bool:
        now = _dump_dt(utc_now())
        with self._tx() as conn:
            cur = conn.execute(
                "UPDATE outbox_event SET published_at = ? WHERE event_id = ? "
                "AND published_at IS NULL",
                (now, event_id),
            )
            return cur.rowcount > 0
