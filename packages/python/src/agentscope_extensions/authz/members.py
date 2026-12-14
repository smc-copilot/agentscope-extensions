"""Platform members, roles, and expert delegations (PRD-02A)."""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
from datetime import timedelta
from typing import Any

from agentscope_extensions.auth.passwords import hash_password, verify_password
from agentscope_extensions.auth.principal import Principal, Role
from agentscope_extensions.authz.store import AuthzStore
from agentscope_extensions.config import Settings
from agentscope_extensions.experts.models import new_id, utc_now

PLATFORM_ROLES = frozenset({Role.PLATFORM_ADMIN, Role.EXPERT_DEVELOPER, Role.EMPLOYEE})
GOVERNANCE_ROLES = frozenset({Role.PLATFORM_ADMIN, Role.EXPERT_DEVELOPER})
_ROLE_BY_VALUE = {role.value: role for role in Role}
_ACCOUNT_STATUSES = frozenset({"pending_password", "active", "suspended"})
_EFFECTIVE_ADMIN = frozenset({"active", "pending_password"})


def _field(row: Any, name: str, default: Any = None) -> Any:
    keys = row.keys() if hasattr(row, "keys") else ()
    if name not in keys:
        return default
    return row[name]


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
    def __init__(self, store: AuthzStore, *, settings: Settings | None = None) -> None:
        self._store = store
        self._guard = store._guard
        if settings is None:
            self._identity_mode = "forward_subject"
            self._session_ttl = 12 * 60 * 60
        else:
            self._identity_mode = settings.agentscope_identity_mode
            self._session_ttl = settings.governance_session_ttl_seconds

    def _now(self) -> str:
        return utc_now().isoformat()

    def lookup(self, subject: str) -> dict[str, Any] | None:
        """Resolve a stored member.

        Governance accounts are addressed by their stable ``member_id``.
        A directory row is addressed by its external subject. A governance
        username is never treated as that subject, so an OIDC user with the
        same login name does not become the management account.
        """
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM platform_member WHERE member_id = ?",
                (subject,),
            ).fetchone()
            if row is None:
                row = self._guard.conn.execute(
                    "SELECT * FROM platform_member WHERE external_subject = ? "
                    "AND identity_source != 'governance'",
                    (subject,),
                ).fetchone()
        if row is None:
            return None
        return self._view(row)

    def find_by_username(self, username: str) -> dict[str, Any] | None:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM platform_member WHERE identity_source = 'governance' "
                "AND username = ?",
                (username,),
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
        credential = self._credential_public(member_id)
        return {
            "member_id": member_id,
            "identity_source": row["identity_source"],
            "external_subject": row["external_subject"],
            "username": _field(row, "username"),
            "display_name": row["display_name"],
            "dept_id": row["dept_id"],
            "status": row["status"],
            "version": int(row["version"]),
            "mapping_status": row["mapping_status"],
            "native_user_id": _field(row, "native_user_id"),
            "session_epoch": int(_field(row, "session_epoch", 0) or 0),
            "identity_checked_at": row["identity_checked_at"],
            "platform_roles": self._roles(member_id),
            "expert_ids": self._experts(member_id),
            "password_configured": credential["password_configured"],
            "password_changed_at": credential["password_changed_at"],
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
        if view["status"] in _EFFECTIVE_ADMIN:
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
                "username": view.get("username"),
                "password_configured": view.get("password_configured", False),
                "password_changed_at": view.get("password_changed_at"),
                "native_user_id": view.get("native_user_id"),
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
        identity_source: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        with self._guard.lock:
            rows = self._guard.conn.execute(
                "SELECT * FROM platform_member "
                "ORDER BY COALESCE(username, external_subject)"
            ).fetchall()
        views = [self._view(row) for row in rows]
        needle = (q or "").strip().lower()
        filtered = []
        for view in views:
            if identity_source and view["identity_source"] != identity_source:
                continue
            if status and view["status"] != status:
                continue
            if mapping_status and view["mapping_status"] != mapping_status:
                continue
            if role and role not in view["platform_roles"]:
                continue
            hay = (
                f"{view['external_subject']} {view['display_name'] or ''} "
                f"{view.get('username') or ''}"
            ).lower()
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
        del actor, external_subject, roles, expert_ids, reason
        raise MemberError(
            "directory provisioning has moved to /api/v1/governance-accounts",
            status_code=410,
            error_code="DIRECTORY_PROVISIONING_RETIRED",
        )

    def create_governance_account(
        self,
        *,
        actor: Principal,
        username: str,
        display_name: str,
        password: str,
        password_confirm: str,
        roles: list[str],
        expert_ids: list[str],
        reason: str,
    ) -> dict[str, Any]:
        username = username.strip()
        display_name = display_name.strip()
        if not username or not display_name:
            raise MemberError(
                "username and display name are required",
                status_code=422,
            )
        self._check_new_password(password, password_confirm)
        if not reason.strip():
            raise MemberError("reason is required", status_code=422)
        wanted_roles = sorted(set(roles or [Role.EXPERT_DEVELOPER.value]))
        self._validate_governance_roles(wanted_roles)
        if self.find_by_username(username) is not None:
            raise MemberError(
                "username already exists",
                status_code=409,
                error_code="USERNAME_CONFLICT",
            )
        accepted, rejected = self._split_delegations(expert_ids)
        member_id = new_id("mem")
        native_user_id, mapping = self._native_assignment(member_id)
        now = self._now()
        hashed = hash_password(password)
        with self._guard.lock:
            conn = self._guard.conn
            conn.execute("BEGIN IMMEDIATE")
            try:
                self._insert_account(
                    conn,
                    member_id=member_id,
                    username=username,
                    display_name=display_name,
                    status="pending_password",
                    mapping=mapping,
                    native_user_id=native_user_id,
                    now=now,
                )
                self._insert_credential(conn, member_id, hashed, now, must_change=1)
                self._replace_children(
                    conn,
                    member_id,
                    wanted_roles,
                    accepted,
                    actor.subject,
                    now,
                )
                self._audit(conn, member_id, actor.subject, "opened", reason, now)
                conn.execute("COMMIT")
            except sqlite3.IntegrityError as exc:
                conn.execute("ROLLBACK")
                raise MemberError(
                    "username already exists",
                    status_code=409,
                    error_code="USERNAME_CONFLICT",
                ) from exc
            except Exception:
                conn.execute("ROLLBACK")
                raise
        self._store.enqueue_outbox(
            member_id,
            "governance_account.opened",
            {"username": username, "roles": wanted_roles},
        )
        view = self.get(member_id)
        view["delegation_errors"] = rejected
        return view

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
        if current["identity_source"] == "governance":
            self._validate_governance_roles(next_roles)
        else:
            self._validate_roles(next_roles)
        if status is not None and status not in ("active", "suspended"):
            raise MemberError("invalid member status", status_code=422)
        if (
            status == "active"
            and current["status"] == "suspended"
            and current["identity_source"] == "governance"
            and self._must_change(member_id)
        ):
            next_status = "pending_password"
        allowed_status = (
            _ACCOUNT_STATUSES
            if current["identity_source"] == "governance"
            else {"active", "suspended"}
        )
        if next_status not in allowed_status:
            raise MemberError("invalid member status", status_code=422)
        revoke_sessions = (
            current["identity_source"] == "governance"
            and next_status == "suspended"
            and current["status"] != "suspended"
        )
        now = self._now()
        version = int(current["version"]) + 1
        with self._guard.lock:
            conn = self._guard.conn
            conn.execute("BEGIN IMMEDIATE")
            try:
                if touch_experts:
                    for expert_id in next_experts:
                        self._require_delegable(conn, expert_id)
                loses_admin = (
                    next_status not in _EFFECTIVE_ADMIN
                    or "platform_admin" not in next_roles
                )
                if (
                    "platform_admin" in current["platform_roles"]
                    and current["status"] in _EFFECTIVE_ADMIN
                    and loses_admin
                    and self._other_active_admins(conn, member_id) == 0
                ):
                    raise MemberError(
                        "cannot remove the last platform admin",
                        status_code=409,
                        error_code="LAST_ADMIN",
                    )
                status_sql = (
                    "UPDATE platform_member SET status = ?, version = ?, "
                    "updated_at = ?, session_epoch = session_epoch + 1 "
                    "WHERE member_id = ? AND version = ?"
                    if revoke_sessions
                    else "UPDATE platform_member SET status = ?, version = ?, "
                    "updated_at = ? WHERE member_id = ? AND version = ?"
                )
                changed = conn.execute(
                    status_sql,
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
                if revoke_sessions:
                    conn.execute(
                        "DELETE FROM governance_session WHERE member_id = ?",
                        (member_id,),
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
        now = self._now()
        if current["identity_source"] == "governance":
            mapping = str(current["mapping_status"])
            directory = None
        else:
            subject = str(current["external_subject"])
            directory = self._store.get_employee(subject)
            mapping = (
                "unverifiable" if directory is None else self._mapping_status(subject)
            )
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

    def bootstrap_admin(self, username: str, *, password: str | None = None) -> None:
        username = username.strip()
        if not username:
            return
        existing = self.find_by_username(username)
        if existing is None:
            existing = self._claim_legacy_bootstrap(username)
        if existing is None:
            if self._any_admin_row() > 0:
                return
            existing = self._insert_bootstrap_admin(username)
        if password and not self._has_credential(existing["member_id"]):
            self._set_initial_credential(existing["member_id"], password)

    def authenticate(self, username: str, password: str) -> tuple[dict[str, Any], str]:
        account = self.find_by_username(username.strip())
        matched = account is not None and self._password_matches(
            account["member_id"], password
        )
        if account is None or not matched:
            raise MemberError(
                "invalid username or password",
                status_code=401,
                error_code="INVALID_CREDENTIALS",
            )
        if account["status"] == "suspended":
            raise MemberError(
                "governance account is suspended",
                status_code=403,
                error_code="ACCOUNT_SUSPENDED",
            )
        if account["status"] not in _EFFECTIVE_ADMIN:
            raise MemberError(
                "invalid username or password",
                status_code=401,
                error_code="INVALID_CREDENTIALS",
            )
        token = self.open_session(account["member_id"], int(account["session_epoch"]))
        return self.get(account["member_id"]), token

    def resolve_session(self, token: str) -> dict[str, Any] | None:
        if not token:
            return None
        digest = hashlib.sha256(token.encode()).hexdigest()
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT s.member_id FROM governance_session s "
                "JOIN platform_member m ON m.member_id = s.member_id "
                "WHERE s.session_hash = ? AND s.epoch = m.session_epoch "
                "AND m.status != 'suspended' AND s.expires_at > ?",
                (digest, self._now()),
            ).fetchone()
        if row is None:
            return None
        return self.get(str(row["member_id"]))

    def open_session(self, member_id: str, epoch: int) -> str:
        token = secrets.token_urlsafe(32)
        with self._guard.lock:
            self._insert_session(self._guard.conn, member_id, epoch, token, self._now())
            self._guard.conn.commit()
        return token

    def revoke_token(self, token: str) -> None:
        if not token:
            return
        digest = hashlib.sha256(token.encode()).hexdigest()
        with self._guard.lock:
            self._guard.conn.execute(
                "DELETE FROM governance_session WHERE session_hash = ?",
                (digest,),
            )
            self._guard.conn.commit()

    def change_password(
        self,
        member_id: str,
        *,
        current_password: str,
        new_password: str,
        new_password_confirm: str,
    ) -> tuple[dict[str, Any], str]:
        current = self.get(member_id)
        if current["identity_source"] != "governance":
            raise MemberError("governance account not found", status_code=404)
        self._check_new_password(new_password, new_password_confirm)
        if not self._password_matches(member_id, current_password):
            raise MemberError(
                "invalid username or password",
                status_code=401,
                error_code="INVALID_CREDENTIALS",
            )
        now = self._now()
        hashed = hash_password(new_password)
        token = secrets.token_urlsafe(32)
        with self._guard.lock:
            conn = self._guard.conn
            conn.execute("BEGIN IMMEDIATE")
            try:
                self._upsert_credential(conn, member_id, hashed, now, must_change=0)
                conn.execute(
                    "UPDATE platform_member SET status = 'active', "
                    "session_epoch = session_epoch + 1, version = version + 1, "
                    "updated_at = ? WHERE member_id = ?",
                    (now, member_id),
                )
                conn.execute(
                    "DELETE FROM governance_session WHERE member_id = ?",
                    (member_id,),
                )
                epoch = int(
                    conn.execute(
                        "SELECT session_epoch FROM platform_member WHERE member_id = ?",
                        (member_id,),
                    ).fetchone()["session_epoch"]
                )
                self._insert_session(conn, member_id, epoch, token, now)
                self._audit(conn, member_id, member_id, "password_changed", None, now)
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        return self.get(member_id), token

    def reset_password(
        self,
        member_id: str,
        *,
        actor: Principal,
        password: str,
        password_confirm: str,
        reason: str,
    ) -> dict[str, Any]:
        current = self.get(member_id)
        if current["identity_source"] != "governance":
            raise MemberError("governance account not found", status_code=404)
        self._check_new_password(password, password_confirm)
        if not reason.strip():
            raise MemberError("reason is required", status_code=422)
        now = self._now()
        hashed = hash_password(password)
        with self._guard.lock:
            conn = self._guard.conn
            conn.execute("BEGIN IMMEDIATE")
            try:
                self._upsert_credential(conn, member_id, hashed, now, must_change=1)
                conn.execute(
                    "UPDATE platform_member SET status = 'pending_password', "
                    "session_epoch = session_epoch + 1, version = version + 1, "
                    "updated_at = ? WHERE member_id = ?",
                    (now, member_id),
                )
                conn.execute(
                    "DELETE FROM governance_session WHERE member_id = ?",
                    (member_id,),
                )
                self._audit(
                    conn, member_id, actor.subject, "password_reset", reason, now
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        view = self.get(member_id)
        view["sessions_revoked"] = True
        return view

    def _check_new_password(self, password: str, confirm: str) -> None:
        if password != confirm:
            raise MemberError(
                "password confirmation does not match",
                status_code=422,
                error_code="PASSWORD_MISMATCH",
            )
        if password == "":
            raise MemberError(
                "password is required",
                status_code=422,
                error_code="PASSWORD_REQUIRED",
            )

    def _split_delegations(
        self, expert_ids: list[str]
    ) -> tuple[list[str], list[dict[str, str]]]:
        accepted: list[str] = []
        rejected: list[dict[str, str]] = []
        with self._guard.lock:
            conn = self._guard.conn
            for expert_id in sorted(set(expert_ids)):
                try:
                    self._require_delegable(conn, expert_id)
                except MemberError as exc:
                    rejected.append(
                        {
                            "expert_id": expert_id,
                            "error_code": exc.error_code or "EXPERT_NOT_DELEGABLE",
                            "message": str(exc),
                        }
                    )
                else:
                    accepted.append(expert_id)
        return accepted, rejected

    def _native_assignment(self, member_id: str) -> tuple[str, str]:
        if self._identity_mode == "gateway_service_account":
            return member_id, "unverifiable"
        return member_id, "mapped"

    def _insert_account(
        self,
        conn: Any,
        *,
        member_id: str,
        username: str,
        display_name: str,
        status: str,
        mapping: str,
        native_user_id: str,
        now: str,
    ) -> None:
        conn.execute(
            "INSERT INTO platform_member("
            "member_id, identity_source, external_subject, display_name, "
            "dept_id, status, version, mapping_status, identity_checked_at, "
            "created_at, updated_at, username, session_epoch, native_user_id"
            ") VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                member_id,
                "governance",
                member_id,
                display_name,
                None,
                status,
                1,
                mapping,
                now,
                now,
                now,
                username,
                0,
                native_user_id,
            ),
        )

    def _insert_credential(
        self,
        conn: Any,
        member_id: str,
        hashed: dict[str, Any],
        now: str,
        *,
        must_change: int,
    ) -> None:
        conn.execute(
            "INSERT INTO governance_credential("
            "member_id, password_hash, salt, scrypt_n, scrypt_r, scrypt_p, "
            "changed_at, must_change"
            ") VALUES (?,?,?,?,?,?,?,?)",
            (
                member_id,
                hashed["password_hash"],
                hashed["salt"],
                hashed["scrypt_n"],
                hashed["scrypt_r"],
                hashed["scrypt_p"],
                now,
                must_change,
            ),
        )

    def _upsert_credential(
        self,
        conn: Any,
        member_id: str,
        hashed: dict[str, Any],
        now: str,
        *,
        must_change: int,
    ) -> None:
        existing = conn.execute(
            "SELECT member_id FROM governance_credential WHERE member_id = ?",
            (member_id,),
        ).fetchone()
        if existing is None:
            self._insert_credential(
                conn, member_id, hashed, now, must_change=must_change
            )
            return
        conn.execute(
            "UPDATE governance_credential SET password_hash = ?, salt = ?, "
            "scrypt_n = ?, scrypt_r = ?, scrypt_p = ?, changed_at = ?, "
            "must_change = ? WHERE member_id = ?",
            (
                hashed["password_hash"],
                hashed["salt"],
                hashed["scrypt_n"],
                hashed["scrypt_r"],
                hashed["scrypt_p"],
                now,
                must_change,
                member_id,
            ),
        )

    def _insert_session(
        self,
        conn: Any,
        member_id: str,
        epoch: int,
        token: str,
        now: str,
    ) -> None:
        expires = (utc_now() + timedelta(seconds=self._session_ttl)).isoformat()
        digest = hashlib.sha256(token.encode()).hexdigest()
        conn.execute(
            "INSERT INTO governance_session("
            "session_hash, member_id, epoch, expires_at, created_at"
            ") VALUES (?,?,?,?,?)",
            (digest, member_id, epoch, expires, now),
        )

    def _credential_row(self, member_id: str) -> Any:
        with self._guard.lock:
            return self._guard.conn.execute(
                "SELECT * FROM governance_credential WHERE member_id = ?",
                (member_id,),
            ).fetchone()

    def _credential_public(self, member_id: str) -> dict[str, Any]:
        row = self._credential_row(member_id)
        if row is None:
            return {"password_configured": False, "password_changed_at": None}
        return {
            "password_configured": True,
            "password_changed_at": row["changed_at"],
        }

    def _has_credential(self, member_id: str) -> bool:
        return self._credential_row(member_id) is not None

    def _must_change(self, member_id: str) -> bool:
        row = self._credential_row(member_id)
        return bool(row and int(row["must_change"]))

    def _password_matches(self, member_id: str, password: str) -> bool:
        row = self._credential_row(member_id)
        if row is None:
            return False
        return verify_password(password, row)

    def _any_admin_row(self) -> int:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT COUNT(DISTINCT m.member_id) AS n FROM platform_member m "
                "JOIN platform_member_role r ON r.member_id = m.member_id "
                "WHERE r.status = 'active' AND r.role = 'platform_admin'"
            ).fetchone()
        return int(row["n"])

    def _insert_bootstrap_admin(self, username: str) -> dict[str, Any]:
        member_id = new_id("mem")
        native_user_id, mapping = self._native_assignment(member_id)
        now = self._now()
        with self._guard.lock:
            conn = self._guard.conn
            self._insert_account(
                conn,
                member_id=member_id,
                username=username,
                display_name=username,
                status="active",
                mapping=mapping,
                native_user_id=native_user_id,
                now=now,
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
        return self.get(member_id)

    def _claim_legacy_bootstrap(self, username: str) -> dict[str, Any] | None:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM platform_member WHERE identity_source = 'bootstrap' "
                "AND (username = ? OR (username IS NULL AND external_subject = ?))",
                (username, username),
            ).fetchone()
            if row is None:
                return None
            member_id = str(row["member_id"])
            native_user_id, mapping = self._native_assignment(member_id)
            now = self._now()
            self._guard.conn.execute(
                "UPDATE platform_member SET identity_source = 'governance', "
                "username = ?, native_user_id = COALESCE(native_user_id, ?), "
                "mapping_status = ?, updated_at = ? WHERE member_id = ?",
                (username, native_user_id, mapping, now, member_id),
            )
            self._guard.conn.commit()
        return self.get(member_id)

    def _set_initial_credential(self, member_id: str, password: str) -> None:
        now = self._now()
        hashed = hash_password(password)
        with self._guard.lock:
            conn = self._guard.conn
            self._upsert_credential(conn, member_id, hashed, now, must_change=1)
            conn.execute(
                "UPDATE platform_member SET status = 'pending_password', "
                "updated_at = ? WHERE member_id = ?",
                (now, member_id),
            )
            conn.commit()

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

    def _validate_governance_roles(self, roles: list[str]) -> None:
        if not roles:
            raise MemberError(
                "at least one governance role is required",
                status_code=422,
            )
        for role in roles:
            if _ROLE_BY_VALUE.get(role) not in GOVERNANCE_ROLES:
                raise MemberError(
                    f"role {role} is not a governance role",
                    status_code=422,
                    error_code="INVALID_PLATFORM_ROLE",
                )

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
            "WHERE m.status IN ('active', 'pending_password') "
            "AND r.status = 'active' "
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
