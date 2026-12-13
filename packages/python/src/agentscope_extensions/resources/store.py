"""SQLite persistence for resource plans and assemblies."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from agentscope_extensions.experts.db import ConnectionGuard
from agentscope_extensions.experts.models import new_id, utc_now
from agentscope_extensions.resources.models import (
    AssemblyItemResultView,
    AssemblyState,
    PlanRevisionView,
    PlanStatus,
    ResourceItemBody,
    ResourceKind,
    ResourcePlanView,
    RuntimeProfileBody,
    SessionAssemblyView,
    ValidationSnapshot,
    compute_plan_digest,
    new_item_id,
    new_plan_id,
)


def _now() -> str:
    return utc_now().isoformat()


class ResourceStore:
    def __init__(self, guard: ConnectionGuard) -> None:
        self._guard = guard
        with self._guard.lock:
            self._guard.conn.execute(
                "CREATE TABLE IF NOT EXISTS plan_validation ("
                "plan_id TEXT PRIMARY KEY, "
                "plan_digest TEXT NOT NULL, "
                "valid INTEGER NOT NULL, "
                "created_at TEXT NOT NULL)"
            )
            self._guard.conn.commit()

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

    def get_plan_by_revision(
        self,
        expert_id: str,
        revision: int,
    ) -> dict[str, Any] | None:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM resource_plan WHERE expert_id = ? AND revision = ?",
                (expert_id, revision),
            ).fetchone()
        return dict(row) if row else None

    def get_plan(self, plan_id: str) -> dict[str, Any] | None:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM resource_plan WHERE plan_id = ?",
                (plan_id,),
            ).fetchone()
        return dict(row) if row else None

    def get_active_plan(self, expert_id: str) -> dict[str, Any] | None:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM resource_plan WHERE expert_id = ? AND status = ? "
                "ORDER BY revision DESC LIMIT 1",
                (expert_id, PlanStatus.ACTIVE.value),
            ).fetchone()
        return dict(row) if row else None

    def get_draft_plan(self, expert_id: str) -> dict[str, Any] | None:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM resource_plan WHERE expert_id = ? AND status = ? "
                "ORDER BY revision DESC LIMIT 1",
                (expert_id, PlanStatus.DRAFT.value),
            ).fetchone()
        return dict(row) if row else None

    def list_items(self, plan_id: str) -> list[ResourceItemBody]:
        with self._guard.lock:
            rows = self._guard.conn.execute(
                "SELECT * FROM resource_item WHERE plan_id = ? "
                "ORDER BY sort_order, resource_ref",
                (plan_id,),
            ).fetchall()
        out: list[ResourceItemBody] = []
        for row in rows:
            depends = json.loads(row["depends_on"] or "[]")
            config = json.loads(row["config_json"] or "{}")
            out.append(
                ResourceItemBody(
                    item_id=row["item_id"],
                    kind=ResourceKind(row["kind"]),
                    resource_ref=row["resource_ref"],
                    source=row["source"] or "",
                    version=row["version"] or "",
                    digest=row["digest"] or "",
                    required=bool(row["required"]),
                    depends_on=list(depends),
                    config=dict(config),
                    sort_order=int(row["sort_order"] or 0),
                ),
            )
        return out

    def get_runtime_profile(self, profile_id: str | None) -> RuntimeProfileBody | None:
        if not profile_id:
            return None
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM runtime_profile WHERE profile_id = ?",
                (profile_id,),
            ).fetchone()
        if not row:
            return None
        return RuntimeProfileBody(
            image_digest=row["image_digest"] or "",
            dependency_lock_ref=row["dependency_lock_ref"] or "",
            mount_policy_ref=row["mount_policy_ref"] or "",
            egress_policy_ref=row["egress_policy_ref"] or "",
        )

    def get_resources_view(self, expert_id: str) -> ResourcePlanView:
        active = self.get_active_plan(expert_id)
        draft = self.get_draft_plan(expert_id)
        source = draft or active
        active_items = self.list_items(active["plan_id"]) if active else []
        draft_items = self.list_items(draft["plan_id"]) if draft else []
        items = draft_items if draft else active_items
        runtime: RuntimeProfileBody | None = None
        validation: ValidationSnapshot | None = None
        if source:
            runtime = self.get_runtime_profile(source.get("runtime_profile_id"))
        if draft:
            snapshot = self.get_validation(draft["plan_id"])
            if snapshot is not None:
                validation = ValidationSnapshot(
                    plan_digest=snapshot["plan_digest"],
                    valid=bool(snapshot["valid"]),
                )
        return ResourcePlanView(
            expert_id=expert_id,
            active_revision=int(active["revision"]) if active else None,
            active_plan_id=active["plan_id"] if active else None,
            draft_revision=int(draft["revision"]) if draft else None,
            draft_plan_id=draft["plan_id"] if draft else None,
            plan_digest=source.get("plan_digest") if source else None,
            items=items,
            active_items=active_items,
            draft_items=draft_items,
            validation=validation,
            runtime_profile=runtime,
        )

    def list_revisions(self, expert_id: str) -> list[PlanRevisionView]:
        with self._guard.lock:
            rows = self._guard.conn.execute(
                "SELECT plan_id, revision, status, plan_digest FROM resource_plan "
                "WHERE expert_id = ? ORDER BY revision DESC",
                (expert_id,),
            ).fetchall()
        return [
            PlanRevisionView(
                plan_id=row["plan_id"],
                revision=int(row["revision"]),
                status=row["status"],
                plan_digest=row["plan_digest"] or "",
            )
            for row in rows
        ]

    def next_revision(self, expert_id: str) -> int:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT MAX(revision) AS mx FROM resource_plan WHERE expert_id = ?",
                (expert_id,),
            ).fetchone()
        mx = row["mx"] if row and row["mx"] is not None else 0
        return int(mx) + 1

    def upsert_draft(
        self,
        expert_id: str,
        *,
        base_revision: int,
        draft_revision: int | None,
        items: list[ResourceItemBody],
        runtime_profile: RuntimeProfileBody | None,
        owner_id: str,
    ) -> ResourcePlanView:
        active = self.get_active_plan(expert_id)
        current_active_rev = int(active["revision"]) if active else 0
        existing_draft = self.get_draft_plan(expert_id)
        if existing_draft is not None:
            current_draft_rev = int(existing_draft["revision"])
            if draft_revision != current_draft_rev:
                raise PlanConflictError(
                    f"draft revision stale (draft={current_draft_rev})",
                )
        elif base_revision != current_active_rev:
            raise PlanConflictError(
                f"base_revision {base_revision} stale (active={current_active_rev})",
            )

        digest = compute_plan_digest(items)
        plan_id = existing_draft["plan_id"] if existing_draft else new_plan_id()
        revision = (
            int(existing_draft["revision"])
            if existing_draft
            else self.next_revision(expert_id)
        )
        profile_id = (
            existing_draft.get("runtime_profile_id") if existing_draft else None
        )
        now = _now()

        with self._tx() as conn:
            if runtime_profile:
                profile_id = profile_id or new_id("rprof")
                conn.execute(
                    "INSERT INTO runtime_profile("
                    "profile_id, expert_id, image_digest, dependency_lock_ref, "
                    "mount_policy_ref, egress_policy_ref, created_at"
                    ") VALUES (?,?,?,?,?,?,?) "
                    "ON CONFLICT(profile_id) DO UPDATE SET "
                    "image_digest=excluded.image_digest, "
                    "dependency_lock_ref=excluded.dependency_lock_ref, "
                    "mount_policy_ref=excluded.mount_policy_ref, "
                    "egress_policy_ref=excluded.egress_policy_ref",
                    (
                        profile_id,
                        expert_id,
                        runtime_profile.image_digest,
                        runtime_profile.dependency_lock_ref,
                        runtime_profile.mount_policy_ref,
                        runtime_profile.egress_policy_ref,
                        now,
                    ),
                )
            if existing_draft:
                conn.execute(
                    "UPDATE resource_plan SET plan_digest=?, updated_at=?, "
                    "updated_by=?, runtime_profile_id=? WHERE plan_id=?",
                    (digest, now, owner_id, profile_id, plan_id),
                )
                conn.execute("DELETE FROM resource_item WHERE plan_id = ?", (plan_id,))
            else:
                conn.execute(
                    "INSERT INTO resource_plan("
                    "plan_id, expert_id, revision, status, plan_digest, owner_id, "
                    "created_at, updated_at, updated_by, runtime_profile_id"
                    ") VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (
                        plan_id,
                        expert_id,
                        revision,
                        PlanStatus.DRAFT.value,
                        digest,
                        owner_id,
                        now,
                        now,
                        owner_id,
                        profile_id,
                    ),
                )
            for index, item in enumerate(items):
                item_id = item.item_id or new_item_id()
                conn.execute(
                    "INSERT INTO resource_item("
                    "item_id, plan_id, kind, resource_ref, source, version, digest, "
                    "required, depends_on, config_json, sort_order"
                    ") VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        item_id,
                        plan_id,
                        item.kind.value,
                        item.resource_ref,
                        item.source,
                        item.version,
                        item.digest,
                        1 if item.required else 0,
                        json.dumps(item.depends_on),
                        json.dumps(item.config),
                        item.sort_order if item.sort_order else index,
                    ),
                )
            conn.execute("DELETE FROM plan_validation WHERE plan_id = ?", (plan_id,))
        return self.get_resources_view(expert_id)

    def activate_draft(
        self,
        expert_id: str,
        *,
        expected_digest: str,
        actor_id: str,
    ) -> ResourcePlanView:
        draft = self.get_draft_plan(expert_id)
        if draft is None:
            raise PlanNotFoundError("no draft plan to activate")
        if draft.get("plan_digest") != expected_digest:
            raise PlanConflictError("plan digest mismatch; re-validate before activate")
        snapshot = self.get_validation(draft["plan_id"])
        if snapshot is None or not snapshot["valid"]:
            raise PlanConflictError("draft has no current validation snapshot")
        if snapshot["plan_digest"] != expected_digest:
            raise PlanConflictError("validation snapshot is stale")

        now = _now()
        with self._tx() as conn:
            conn.execute(
                "UPDATE resource_plan SET status=? WHERE expert_id=? AND status=?",
                (PlanStatus.SUPERSEDED.value, expert_id, PlanStatus.ACTIVE.value),
            )
            conn.execute(
                "UPDATE resource_plan SET status=?, updated_at=?, updated_by=? "
                "WHERE plan_id=?",
                (PlanStatus.ACTIVE.value, now, actor_id, draft["plan_id"]),
            )
        return self.get_resources_view(expert_id)

    def save_validation(self, plan_id: str, plan_digest: str, *, valid: bool) -> None:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO plan_validation(plan_id, plan_digest, valid, created_at) "
                "VALUES (?,?,?,?) "
                "ON CONFLICT(plan_id) DO UPDATE SET "
                "plan_digest=excluded.plan_digest, valid=excluded.valid, "
                "created_at=excluded.created_at",
                (plan_id, plan_digest, 1 if valid else 0, _now()),
            )

    def get_validation(self, plan_id: str) -> dict[str, Any] | None:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM plan_validation WHERE plan_id = ?",
                (plan_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "plan_id": row["plan_id"],
            "plan_digest": row["plan_digest"],
            "valid": bool(row["valid"]),
        }

    def has_any_plan(self, expert_id: str) -> bool:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT 1 FROM resource_plan WHERE expert_id = ? LIMIT 1",
                (expert_id,),
            ).fetchone()
        return row is not None

    def get_asset_by_digest(self, digest: str) -> dict[str, Any] | None:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM asset_blob WHERE digest = ?",
                (digest,),
            ).fetchone()
        return dict(row) if row else None

    def insert_asset_blob(
        self,
        *,
        path: str,
        digest: str,
        version: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> str:
        blob_id = new_id("blob")
        now = _now()
        with self._tx() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO asset_blob("
                "blob_id, path, digest, version, metadata_json, created_at"
                ") VALUES (?,?,?,?,?,?)",
                (
                    blob_id,
                    path,
                    digest,
                    version,
                    json.dumps(metadata or {}),
                    now,
                ),
            )
        return blob_id

    def get_assembly_by_session(self, session_id: str) -> dict[str, Any] | None:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM session_assembly WHERE session_id = ?",
                (session_id,),
            ).fetchone()
        return dict(row) if row else None

    def get_assembly(self, assembly_id: str) -> dict[str, Any] | None:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM session_assembly WHERE assembly_id = ?",
                (assembly_id,),
            ).fetchone()
        return dict(row) if row else None

    def list_assemblies(
        self,
        expert_id: str,
        *,
        limit: int = 50,
    ) -> list[SessionAssemblyView]:
        with self._guard.lock:
            rows = self._guard.conn.execute(
                "SELECT * FROM session_assembly WHERE expert_id = ? "
                "ORDER BY created_at DESC LIMIT ?",
                (expert_id, limit),
            ).fetchall()
        return [self._assembly_row_to_view(dict(r)) for r in rows]

    def _assembly_row_to_view(self, row: dict[str, Any]) -> SessionAssemblyView:
        items = self.list_assembly_results(row["assembly_id"])
        return SessionAssemblyView(
            assembly_id=row["assembly_id"],
            session_id=row["session_id"],
            workspace_id=row["workspace_id"] or "",
            expert_id=row["expert_id"],
            agent_id=row["agent_id"],
            employee_id=row["employee_id"],
            revision=int(row["revision"] or 0),
            plan_digest=row["plan_digest"] or "",
            state=AssemblyState(row["state"]),
            attempt=int(row["attempt"] or 1),
            items=items,
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def list_assembly_results(self, assembly_id: str) -> list[AssemblyItemResultView]:
        with self._guard.lock:
            rows = self._guard.conn.execute(
                "SELECT * FROM assembly_item_result WHERE assembly_id = ?",
                (assembly_id,),
            ).fetchall()
        return [
            AssemblyItemResultView(
                item_id=r["item_id"],
                resolved_ref=r["resolved_ref"] or "",
                observed_digest=r["observed_digest"] or "",
                state=r["state"],
                reason_code=r["reason_code"] or "",
            )
            for r in rows
        ]

    def create_assembly_preparing(
        self,
        *,
        session_id: str,
        workspace_id: str,
        expert_id: str,
        agent_id: str,
        employee_id: str,
        plan_id: str,
        revision: int,
        plan_digest: str,
        assembly_token: str,
    ) -> dict[str, Any]:
        assembly_id = new_id("asm")
        now = _now()
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO session_assembly("
                "assembly_id, session_id, workspace_id, expert_id, agent_id, "
                "employee_id, client_id, plan_id, revision, plan_digest, state, "
                "attempt, trace_id, assembly_token, created_at, updated_at"
                ") VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    assembly_id,
                    session_id,
                    workspace_id,
                    expert_id,
                    agent_id,
                    employee_id,
                    "",
                    plan_id,
                    revision,
                    plan_digest,
                    AssemblyState.PREPARING.value,
                    1,
                    "",
                    assembly_token,
                    now,
                    now,
                ),
            )
        row = self.get_assembly(assembly_id)
        assert row is not None
        return row

    def bump_attempt(self, assembly_id: str) -> None:
        now = _now()
        with self._tx() as conn:
            conn.execute(
                "UPDATE session_assembly SET attempt = attempt + 1, "
                "state = ?, updated_at = ? WHERE assembly_id = ?",
                (AssemblyState.PREPARING.value, now, assembly_id),
            )

    def list_grants(self, assembly_id: str) -> list[dict[str, Any]]:
        with self._guard.lock:
            rows = self._guard.conn.execute(
                "SELECT resource_ref, permission, employee_id FROM resource_grant "
                "WHERE assembly_id = ?",
                (assembly_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def update_assembly_state(
        self,
        assembly_id: str,
        state: AssemblyState,
    ) -> None:
        now = _now()
        with self._tx() as conn:
            conn.execute(
                "UPDATE session_assembly SET state=?, updated_at=? WHERE assembly_id=?",
                (state.value, now, assembly_id),
            )

    def upsert_item_result(
        self,
        assembly_id: str,
        *,
        item_id: str,
        resolved_ref: str,
        observed_digest: str,
        state: str,
        reason_code: str = "",
        started_at: str | None = None,
        finished_at: str | None = None,
    ) -> None:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO assembly_item_result("
                "assembly_id, item_id, resolved_ref, observed_digest, state, "
                "reason_code, started_at, finished_at"
                ") VALUES (?,?,?,?,?,?,?,?) "
                "ON CONFLICT(assembly_id, item_id) DO UPDATE SET "
                "resolved_ref=excluded.resolved_ref, "
                "observed_digest=excluded.observed_digest, "
                "state=excluded.state, "
                "reason_code=excluded.reason_code, "
                "started_at=excluded.started_at, "
                "finished_at=excluded.finished_at",
                (
                    assembly_id,
                    item_id,
                    resolved_ref,
                    observed_digest,
                    state,
                    reason_code,
                    started_at,
                    finished_at,
                ),
            )

    def replace_grants(
        self,
        assembly_id: str,
        grants: list[tuple[str, str, str]],
    ) -> None:
        """Replace grants as (resource_ref, permission, employee_id)."""
        now = _now()
        with self._tx() as conn:
            conn.execute(
                "DELETE FROM resource_grant WHERE assembly_id = ?",
                (assembly_id,),
            )
            for resource_ref, permission, employee_id in grants:
                conn.execute(
                    "INSERT INTO resource_grant("
                    "grant_id, assembly_id, resource_ref, permission, "
                    "employee_id, created_at"
                    ") VALUES (?,?,?,?,?,?)",
                    (
                        new_id("rgnt"),
                        assembly_id,
                        resource_ref,
                        permission,
                        employee_id,
                        now,
                    ),
                )

    def has_grant(
        self,
        assembly_id: str,
        resource_ref: str,
        permission: str,
        employee_id: str,
    ) -> bool:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT 1 FROM resource_grant WHERE assembly_id=? AND resource_ref=? "
                "AND permission=? AND employee_id=?",
                (assembly_id, resource_ref, permission, employee_id),
            ).fetchone()
        return row is not None

    def log_event(
        self,
        *,
        actor_type: str,
        subject_ref: str,
        action: str,
        decision: str = "",
        request_id: str = "",
        trace_id: str = "",
        auth_version: str = "",
        payload: dict[str, Any] | None = None,
    ) -> None:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO resource_event("
                "event_id, request_id, task_id, trace_id, actor_type, subject_ref, "
                "action, decision, auth_version, payload_json, timestamp"
                ") VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    new_id("revt"),
                    request_id,
                    "",
                    trace_id,
                    actor_type,
                    subject_ref,
                    action,
                    decision,
                    auth_version,
                    json.dumps(payload or {}),
                    _now(),
                ),
            )


class PlanConflictError(Exception):
    pass


class PlanNotFoundError(Exception):
    pass
