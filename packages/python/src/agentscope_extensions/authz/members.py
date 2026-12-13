"""Platform members, roles, and expert delegations (PRD-02A)."""

from __future__ import annotations

import json
from typing import Any

from agentscope_extensions.auth.principal import Principal, Role
from agentscope_extensions.authz.store import AuthzStore
from agentscope_extensions.experts.models import new_id, utc_now

PLATFORM_ROLES = frozenset({Role.PLATFORM_ADMIN, Role.EXPERT_DEVELOPER, Role.EMPLOYEE})
_ROLE_BY_VALUE = {role.value: role for role in Role}


class MemberError(Exception):
    def __init__(
        self,
        message: str,
        *,
        status_code: int = 400,
        error_code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code


class MemberService:
    def __init__(self, store: AuthzStore) -> None:
        self._store = store
        self._guard = store._guard

    def _now(self) -> str:
        return utc_now().isoformat()

    def lookup(self, external_subject: str) -> dict[str, Any] | None:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM platform_member WHERE external_subject = ?",
                (external_subject,),
            ).fetchone()
        if row is None:
            return None
        return self._view(row)

    def _roles(self, member_id: str) -> list[str]:
        with self._guard.lock:
            rows = self._guard.conn.execute(
                "SELECT role FROM platform_member_role "
                "WHERE member_id = ? AND status = 'active' ORDER BY role",
                (member_id,),
            ).fetchall()
        return [str(row["role"]) for row in rows]

    def _experts(self, member_id: str) -> list[str]:
        with self._guard.lock:
            rows = self._guard.conn.execute(
                "SELECT expert_id FROM expert_delegation "
                "WHERE member_id = ? AND status = 'active' ORDER BY expert_id",
                (member_id,),
            ).fetchall()
        return [str(row["expert_id"]) for row in rows]

    def _view(self, row: Any) -> dict[str, Any]:
        member_id = str(row["member_id"])
        return {
            "member_id": member_id,
            "identity_source": row["identity_source"],
            "external_subject": row["external_subject"],
            "display_name": row["display_name"],
            "dept_id": row["dept_id"],
            "status": row["status"],
            "version": int(row["version"]),
            "mapping_status": row["mapping_status"],
            "identity_checked_at": row["identity_checked_at"],
            "platform_roles": self._roles(member_id),
            "expert_ids": self._experts(member_id),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def active_admin_count(self, *, excluding: str | None = None) -> int:
        sql = (
            "SELECT COUNT(DISTINCT m.member_id) AS n FROM platform_member m "
            "JOIN platform_member_role r ON r.member_id = m.member_id "
            "WHERE m.status = 'active' AND r.status = 'active' "
            "AND r.role = 'platform_admin'"
        )
        params: tuple[Any, ...] = ()
        if excluding:
            sql += " AND m.member_id != ?"
            params = (excluding,)
        with self._guard.lock:
            row = self._guard.conn.execute(sql, params).fetchone()
        return int(row["n"])

    def has_delegation(self, external_subject: str, expert_id: str) -> bool:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT 1 FROM platform_member m "
                "JOIN expert_delegation d ON d.member_id = m.member_id "
                "WHERE m.external_subject = ? AND m.status = 'active' "
                "AND d.expert_id = ? AND d.status = 'active'",
                (external_subject, expert_id),
            ).fetchone()
        return row is not None

    def apply_gate(self, principal: Principal) -> Principal:
        view = self.lookup(principal.subject)
        kept = [role for role in principal.roles if role not in PLATFORM_ROLES]
        claims = dict(principal.raw_claims)
        if view is None:
            claims.update(
                {
                    "member_status": "absent",
                    "platform_roles": [],
                    "mapping_status": "unmapped",
                    "member_version": None,
                }
            )
            return principal.model_copy(update={"roles": kept, "raw_claims": claims})
        roles = list(kept)
        if view["status"] == "active":
            for name in view["platform_roles"]:
                role = _ROLE_BY_VALUE.get(name)
                if role in PLATFORM_ROLES and role not in roles:
                    roles.append(role)
        claims.update(
            {
                "member_status": view["status"],
                "platform_roles": view["platform_roles"],
                "mapping_status": view["mapping_status"],
                "member_version": view["version"],
            }
        )
        return principal.model_copy(update={"roles": roles, "raw_claims": claims})

    def list_members(
        self,
        *,
        q: str | None,
        role: str | None,
        status: str | None,
        mapping_status: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, Any]], int]:
        with self._guard.lock:
            rows = self._guard.conn.execute(
                "SELECT * FROM platform_member ORDER BY external_subject"
            ).fetchall()
        views = [self._view(row) for row in rows]
        needle = (q or "").strip().lower()
        filtered = []
        for view in views:
            if status and view["status"] != status:
                continue
            if mapping_status and view["mapping_status"] != mapping_status:
                continue
            if role and role not in view["platform_roles"]:
                continue
            hay = f"{view['external_subject']} {view['display_name'] or ''}".lower()
            if needle and needle not in hay:
                continue
            filtered.append(view)
        start = (page - 1) * page_size
        return filtered[start : start + page_size], len(filtered)

    def get(self, member_id: str) -> dict[str, Any]:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM platform_member WHERE member_id = ?",
                (member_id,),
            ).fetchone()
        if row is None:
            raise MemberError("member not found", status_code=404)
        return self._view(row)

    def open_member(
        self,
        *,
        actor: Principal,
        external_subject: str,
        roles: list[str],
        expert_ids: list[str],
        reason: str,
    ) -> tuple[dict[str, Any], int]:
        self._validate_roles(roles)
        directory = self._directory_user(external_subject)
        existing = self.lookup(external_subject)
        wanted_roles = sorted(set(roles))
        wanted_experts = sorted(set(expert_ids))
        if existing is not None:
            same = (
                sorted(existing["platform_roles"]) == wanted_roles
                and sorted(existing["expert_ids"]) == wanted_experts
            )
            if same:
                return existing, 200
            raise MemberError(
                "member already exists with a different role or scope",
                status_code=409,
                error_code="MEMBER_CONFLICT",
            )
        now = self._now()
        member_id = new_id("mem")
        mapping = self._mapping_status(external_subject)
        with self._guard.lock:
            conn = self._guard.conn
            conn.execute("BEGIN IMMEDIATE")
            try:
                for expert_id in wanted_experts:
                    self._require_delegable(conn, expert_id)
                conn.execute(
                    "INSERT INTO platform_member("
                    "member_id, identity_source, external_subject, display_name, "
                    "dept_id, status, version, mapping_status, identity_checked_at, "
                    "created_at, updated_at"
                    ") VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        member_id,
                        "directory",
                        external_subject,
                        directory.get("display_name"),
                        directory.get("dept_id"),
                        "active",
                        1,
                        mapping,
                        now,
                        now,
                        now,
                    ),
                )
                self._replace_children(
                    conn,
                    member_id,
                    wanted_roles,
                    wanted_experts,
                    actor.subject,
                    now,
                )
                self._audit(conn, member_id, actor.subject, "opened", reason, now)
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        self._store.enqueue_outbox(
            member_id,
            "member.opened",
            {"external_subject": external_subject, "roles": wanted_roles},
        )
        return self.get(member_id), 201

    def update_member(
        self,
        member_id: str,
        *,
        actor: Principal,
        expected_version: int,
        roles: list[str] | None,
        expert_ids: list[str] | None,
        status: str | None,
        reason: str,
    ) -> dict[str, Any]:
        current = self.get(member_id)
        if int(current["version"]) != expected_version:
            raise MemberError(
                "member version conflict",
                status_code=409,
                error_code="VERSION_CONFLICT",
            )
        next_roles = current["platform_roles"] if roles is None else roles
        next_status = current["status"] if status is None else status
        touch_experts = expert_ids is not None
        next_experts = current["expert_ids"] if expert_ids is None else expert_ids
        self._validate_roles(next_roles)
        if next_status not in ("active", "suspended"):
            raise MemberError("invalid member status", status_code=422)
        now = self._now()
        version = int(current["version"]) + 1
        with self._guard.lock:
            conn = self._guard.conn
            conn.execute("BEGIN IMMEDIATE")
            try:
                if touch_experts:
                    for expert_id in next_experts:
                        self._require_delegable(conn, expert_id)
                if (
                    "platform_admin" in current["platform_roles"]
                    and current["status"] == "active"
                    and (next_status != "active" or "platform_admin" not in next_roles)
                    and self._other_active_admins(conn, member_id) == 0
                ):
                    raise MemberError(
                        "cannot remove the last platform admin",
                        status_code=409,
                        error_code="LAST_ADMIN",
                    )
                changed = conn.execute(
                    "UPDATE platform_member SET status = ?, version = ?, "
                    "updated_at = ? WHERE member_id = ? AND version = ?",
                    (next_status, version, now, member_id, expected_version),
                ).rowcount
                if changed != 1:
                    raise MemberError(
                        "member version conflict",
                        status_code=409,
                        error_code="VERSION_CONFLICT",
                    )
                self._sync_roles(conn, member_id, next_roles, actor.subject, now)
                if touch_experts:
                    self._sync_delegations(
                        conn, member_id, next_experts, actor.subject, now
                    )
                self._audit(conn, member_id, actor.subject, "updated", reason, now)
                conn.execute(
                    "INSERT INTO outbox_event("
                    "event_id, aggregate_id, event_type, payload_json, created_at"
                    ") VALUES (?,?,?,?,?)",
                    (
                        new_id("out"),
                        member_id,
                        "member.updated",
                        json.dumps({"status": next_status, "roles": next_roles}),
                        now,
                    ),
                )
                conn.execute("COMMIT")
            except MemberError:
                conn.execute("ROLLBACK")
                raise
            except Exception:
                conn.execute("ROLLBACK")
                raise
        return self.get(member_id)

    def refresh_identity(self, member_id: str, *, actor: Principal) -> dict[str, Any]:
        current = self.get(member_id)
        subject = str(current["external_subject"])
        directory = self._store.get_employee(subject)
        now = self._now()
        mapping = "unverifiable" if directory is None else self._mapping_status(subject)
        with self._guard.lock:
            self._guard.conn.execute(
                "UPDATE platform_member SET mapping_status = ?, "
                "identity_checked_at = ?, updated_at = ?, "
                "display_name = COALESCE(?, display_name), "
                "dept_id = COALESCE(?, dept_id) WHERE member_id = ?",
                (
                    mapping,
                    now,
                    now,
                    None if directory is None else directory.get("display_name"),
                    None if directory is None else directory.get("dept_id"),
                    member_id,
                ),
            )
            self._guard.conn.commit()
            self._audit(
                self._guard.conn,
                member_id,
                actor.subject,
                "identity_refreshed",
                mapping,
                now,
            )
            self._guard.conn.commit()
        return self.get(member_id)

    def audit(self, member_id: str, *, page: int, page_size: int) -> dict[str, Any]:
        self.get(member_id)
        with self._guard.lock:
            rows = self._guard.conn.execute(
                "SELECT * FROM platform_member_audit WHERE member_id = ? "
                "ORDER BY created_at DESC",
                (member_id,),
            ).fetchall()
        start = (page - 1) * page_size
        items = [
            {
                "id": row["id"],
                "action": row["action"],
                "actor_id": row["actor_id"],
                "reason": row["reason"],
                "created_at": row["created_at"],
            }
            for row in rows[start : start + page_size]
        ]
        return {
            "items": items,
            "total": len(rows),
            "page": page,
            "page_size": page_size,
        }

    def bootstrap_admin(self, external_subject: str) -> None:
        if self.active_admin_count() > 0:
            return
        if self.lookup(external_subject) is not None:
            return
        now = self._now()
        member_id = new_id("mem")
        with self._guard.lock:
            conn = self._guard.conn
            conn.execute(
                "INSERT INTO platform_member("
                "member_id, identity_source, external_subject, display_name, "
                "dept_id, status, version, mapping_status, identity_checked_at, "
                "created_at, updated_at"
                ") VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    member_id,
                    "bootstrap",
                    external_subject,
                    external_subject,
                    None,
                    "active",
                    1,
                    "unmapped",
                    now,
                    now,
                    now,
                ),
            )
            conn.execute(
                "INSERT INTO platform_member_role("
                "id, member_id, role, granted_by, status, created_at, updated_at"
                ") VALUES (?,?,?,?,?,?,?)",
                (
                    new_id("mrole"),
                    member_id,
                    Role.PLATFORM_ADMIN.value,
                    "bootstrap",
                    "active",
                    now,
                    now,
                ),
            )
            self._audit(conn, member_id, "bootstrap", "bootstrapped", None, now)
            conn.commit()

    def _directory_user(self, external_subject: str) -> dict[str, Any]:
        if self._store.directory_row_count() == 0:
            raise MemberError(
                "employee directory is unavailable",
                status_code=503,
                error_code="DIRECTORY_UNAVAILABLE",
            )
        row = self._store.get_employee(external_subject)
        if row is None:
            raise MemberError(
                "directory user not found",
                status_code=422,
                error_code="DIRECTORY_SUBJECT_UNKNOWN",
            )
        status = str(row.get("status") or "").lower()
        if status in {"inactive", "left", "disabled", "terminated"}:
            raise MemberError(
                "directory user is not selectable",
                status_code=422,
                error_code="DIRECTORY_SUBJECT_INACTIVE",
            )
        return row

    def _mapping_status(self, external_subject: str) -> str:
        native = self._store.get_employee_native_mapping(external_subject)
        if not native:
            return "unmapped"
        with self._guard.lock:
            rows = self._guard.conn.execute(
                "SELECT employee_id FROM employee_native_mapping "
                "WHERE native_user_id = ?",
                (native,),
            ).fetchall()
        owners = {str(row["employee_id"]) for row in rows}
        if len(owners) > 1:
            return "conflict"
        return "mapped"

    def _validate_roles(self, roles: list[str]) -> None:
        if not roles:
            raise MemberError("at least one platform role is required", status_code=422)
        for role in roles:
            if _ROLE_BY_VALUE.get(role) not in PLATFORM_ROLES:
                raise MemberError(
                    f"role {role} is not a platform role",
                    status_code=422,
                    error_code="INVALID_PLATFORM_ROLE",
                )

    def _other_active_admins(self, conn: Any, member_id: str) -> int:
        row = conn.execute(
            "SELECT COUNT(DISTINCT m.member_id) AS n FROM platform_member m "
            "JOIN platform_member_role r ON r.member_id = m.member_id "
            "WHERE m.status = 'active' AND r.status = 'active' "
            "AND r.role = 'platform_admin' AND m.member_id != ?",
            (member_id,),
        ).fetchone()
        return int(row["n"])

    def _require_delegable(self, conn: Any, expert_id: str) -> None:
        row = conn.execute(
            "SELECT status, deleted_at FROM experts WHERE expert_id = ?",
            (expert_id,),
        ).fetchone()
        if row is None or row["deleted_at"] or row["status"] == "archived":
            raise MemberError(
                f"expert {expert_id} cannot be delegated",
                status_code=422,
                error_code="EXPERT_NOT_DELEGABLE",
            )

    def _sync_roles(
        self,
        conn: Any,
        member_id: str,
        roles: list[str],
        actor: str,
        now: str,
    ) -> None:
        current = {
            str(row["role"])
            for row in conn.execute(
                "SELECT role FROM platform_member_role "
                "WHERE member_id = ? AND status = 'active'",
                (member_id,),
            ).fetchall()
        }
        wanted = set(roles)
        for role in current - wanted:
            conn.execute(
                "UPDATE platform_member_role SET status = 'revoked', updated_at = ? "
                "WHERE member_id = ? AND role = ? AND status = 'active'",
                (now, member_id, role),
            )
        for role in wanted - current:
            conn.execute(
                "INSERT INTO platform_member_role("
                "id, member_id, role, granted_by, status, created_at, updated_at"
                ") VALUES (?,?,?,?,?,?,?)",
                (new_id("mrole"), member_id, role, actor, "active", now, now),
            )

    def _sync_delegations(
        self,
        conn: Any,
        member_id: str,
        expert_ids: list[str],
        actor: str,
        now: str,
    ) -> None:
        current = {
            str(row["expert_id"])
            for row in conn.execute(
                "SELECT expert_id FROM expert_delegation "
                "WHERE member_id = ? AND status = 'active'",
                (member_id,),
            ).fetchall()
        }
        wanted = set(expert_ids)
        for expert_id in current - wanted:
            conn.execute(
                "UPDATE expert_delegation SET status = 'revoked', revoked_at = ?, "
                "updated_at = ? WHERE member_id = ? AND expert_id = ? "
                "AND status = 'active'",
                (now, now, member_id, expert_id),
            )
        for expert_id in wanted - current:
            conn.execute(
                "INSERT INTO expert_delegation("
                "id, member_id, expert_id, status, granted_by, "
                "valid_from, valid_until, revoked_at, created_at, updated_at"
                ") VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    new_id("del"),
                    member_id,
                    expert_id,
                    "active",
                    actor,
                    None,
                    None,
                    None,
                    now,
                    now,
                ),
            )

    def _replace_children(
        self,
        conn: Any,
        member_id: str,
        roles: list[str],
        expert_ids: list[str],
        actor: str,
        now: str,
    ) -> None:
        for role in roles:
            conn.execute(
                "INSERT INTO platform_member_role("
                "id, member_id, role, granted_by, status, created_at, updated_at"
                ") VALUES (?,?,?,?,?,?,?)",
                (new_id("mrole"), member_id, role, actor, "active", now, now),
            )
        for expert_id in expert_ids:
            conn.execute(
                "INSERT INTO expert_delegation("
                "id, member_id, expert_id, status, granted_by, "
                "valid_from, valid_until, revoked_at, created_at, updated_at"
                ") VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    new_id("del"),
                    member_id,
                    expert_id,
                    "active",
                    actor,
                    None,
                    None,
                    None,
                    now,
                    now,
                ),
            )

    def _audit(
        self,
        conn: Any,
        member_id: str,
        actor: str,
        action: str,
        reason: str | None,
        now: str,
    ) -> None:
        conn.execute(
            "INSERT INTO platform_member_audit("
            "id, member_id, actor_id, action, reason, detail_json, created_at"
            ") VALUES (?,?,?,?,?,?,?)",
            (new_id("maud"), member_id, actor, action, reason, json.dumps({}), now),
        )
