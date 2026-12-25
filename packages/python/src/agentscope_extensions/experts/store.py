"""SQLite repository for experts and taxonomies (transactional)."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from agentscope_extensions.experts.db import (
    ACTIVE_BINDING_PREDICATE,
    ConnectionGuard,
)
from agentscope_extensions.experts.models import (
    Category,
    Expert,
    ExpertStatus,
    Folder,
    Tag,
    new_id,
    utc_now,
)


def _parse_dt(value: str | None) -> datetime | None:
    if value is None:
        return None
    return datetime.fromisoformat(value)


def _dump_dt(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat()


class ExpertStore:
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

    # --- categories ---
    def create_category(self, category: Category) -> Category:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO categories(id, name, created_at, updated_at) "
                "VALUES (?,?,?,?)",
                (
                    category.id,
                    category.name,
                    _dump_dt(category.created_at),
                    _dump_dt(category.updated_at),
                ),
            )
        return category

    def get_category(self, category_id: str) -> Category | None:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM categories WHERE id = ?",
                (category_id,),
            ).fetchone()
        if row is None:
            return None
        return Category(
            id=row["id"],
            name=row["name"],
            created_at=_parse_dt(row["created_at"]),  # type: ignore[arg-type]
            updated_at=_parse_dt(row["updated_at"]),  # type: ignore[arg-type]
        )

    def list_categories(self) -> list[Category]:
        with self._guard.lock:
            rows = self._guard.conn.execute(
                "SELECT * FROM categories ORDER BY name",
            ).fetchall()
        return [
            Category(
                id=r["id"],
                name=r["name"],
                created_at=_parse_dt(r["created_at"]),  # type: ignore[arg-type]
                updated_at=_parse_dt(r["updated_at"]),  # type: ignore[arg-type]
            )
            for r in rows
        ]

    def count_experts_referencing_category(self, category_id: str) -> int:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT COUNT(*) AS c FROM experts WHERE category_id = ?",
                (category_id,),
            ).fetchone()
        return int(row["c"]) if row is not None else 0

    def delete_category(self, category_id: str) -> bool:
        with self._tx() as conn:
            cur = conn.execute(
                "DELETE FROM categories WHERE id = ?",
                (category_id,),
            )
            return cur.rowcount > 0

    # --- folders ---
    def create_folder(self, folder: Folder) -> Folder:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO folders(id, name, category_id, created_at, updated_at) "
                "VALUES (?,?,?,?,?)",
                (
                    folder.id,
                    folder.name,
                    folder.category_id,
                    _dump_dt(folder.created_at),
                    _dump_dt(folder.updated_at),
                ),
            )
        return folder

    def get_folder(self, folder_id: str) -> Folder | None:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM folders WHERE id = ?",
                (folder_id,),
            ).fetchone()
        if row is None:
            return None
        return Folder(
            id=row["id"],
            name=row["name"],
            category_id=row["category_id"],
            created_at=_parse_dt(row["created_at"]),  # type: ignore[arg-type]
            updated_at=_parse_dt(row["updated_at"]),  # type: ignore[arg-type]
        )

    def list_folders(self) -> list[Folder]:
        with self._guard.lock:
            rows = self._guard.conn.execute(
                "SELECT * FROM folders ORDER BY name",
            ).fetchall()
        return [
            Folder(
                id=r["id"],
                name=r["name"],
                category_id=r["category_id"],
                created_at=_parse_dt(r["created_at"]),  # type: ignore[arg-type]
                updated_at=_parse_dt(r["updated_at"]),  # type: ignore[arg-type]
            )
            for r in rows
        ]

    def count_experts_referencing_folder(self, folder_id: str) -> int:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT COUNT(*) AS c FROM experts WHERE folder_id = ?",
                (folder_id,),
            ).fetchone()
        return int(row["c"]) if row is not None else 0

    def delete_folder(self, folder_id: str) -> bool:
        with self._tx() as conn:
            cur = conn.execute(
                "DELETE FROM folders WHERE id = ?",
                (folder_id,),
            )
            return cur.rowcount > 0

    # --- tags ---
    def create_tag(self, tag: Tag) -> Tag:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO tags(id, name, created_at, updated_at) VALUES (?,?,?,?)",
                (
                    tag.id,
                    tag.name,
                    _dump_dt(tag.created_at),
                    _dump_dt(tag.updated_at),
                ),
            )
        return tag

    def get_tag(self, tag_id: str) -> Tag | None:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT * FROM tags WHERE id = ?",
                (tag_id,),
            ).fetchone()
        if row is None:
            return None
        return Tag(
            id=row["id"],
            name=row["name"],
            created_at=_parse_dt(row["created_at"]),  # type: ignore[arg-type]
            updated_at=_parse_dt(row["updated_at"]),  # type: ignore[arg-type]
        )

    def list_tags(self) -> list[Tag]:
        with self._guard.lock:
            rows = self._guard.conn.execute(
                "SELECT * FROM tags ORDER BY name",
            ).fetchall()
        return [
            Tag(
                id=r["id"],
                name=r["name"],
                created_at=_parse_dt(r["created_at"]),  # type: ignore[arg-type]
                updated_at=_parse_dt(r["updated_at"]),  # type: ignore[arg-type]
            )
            for r in rows
        ]

    def count_experts_referencing_tag(self, tag_id: str) -> int:
        with self._guard.lock:
            row = self._guard.conn.execute(
                "SELECT COUNT(*) AS c FROM expert_tags WHERE tag_id = ?",
                (tag_id,),
            ).fetchone()
        return int(row["c"]) if row is not None else 0

    def delete_tag(self, tag_id: str) -> bool:
        with self._tx() as conn:
            cur = conn.execute("DELETE FROM tags WHERE id = ?", (tag_id,))
            return cur.rowcount > 0

    def tag_ids_exist(self, tag_ids: list[str]) -> set[str]:
        if not tag_ids:
            return set()
        placeholders = ",".join("?" for _ in tag_ids)
        with self._guard.lock:
            rows = self._guard.conn.execute(
                f"SELECT id FROM tags WHERE id IN ({placeholders})",
                tag_ids,
            ).fetchall()
        return {r["id"] for r in rows}

    # --- orphan agents ---
    def record_orphan_agent(
        self,
        *,
        agent_id: str,
        owner_id: str,
        error: str,
    ) -> str:
        orphan_id = new_id("orphan")
        now = utc_now()
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO orphan_agents(id, agent_id, owner_id, error, created_at) "
                "VALUES (?,?,?,?,?)",
                (orphan_id, agent_id, owner_id, error, _dump_dt(now)),
            )
        return orphan_id

    # --- experts ---
    def _tag_ids_for(self, conn: sqlite3.Connection, expert_id: str) -> list[str]:
        rows = conn.execute(
            "SELECT tag_id FROM expert_tags WHERE expert_id = ? ORDER BY tag_id",
            (expert_id,),
        ).fetchall()
        return [r["tag_id"] for r in rows]

    def _row_to_expert(self, conn: sqlite3.Connection, row: sqlite3.Row) -> Expert:
        return Expert(
            expert_id=row["expert_id"],
            agent_id=row["agent_id"],
            name=row["name"],
            description=row["description"],
            owner_id=row["owner_id"],
            status=ExpertStatus(row["status"]),
            category_id=row["category_id"],
            folder_id=row["folder_id"],
            tag_ids=self._tag_ids_for(conn, row["expert_id"]),
            created_at=_parse_dt(row["created_at"]),  # type: ignore[arg-type]
            updated_at=_parse_dt(row["updated_at"]),  # type: ignore[arg-type]
            # sqlite3.Row.__contains__ checks values, not column names.
            deleted_at=_parse_dt(row["deleted_at"]),
            native_owner_id=row["native_owner_id"],
        )

    def _set_tags(
        self,
        conn: sqlite3.Connection,
        expert_id: str,
        tag_ids: list[str],
    ) -> None:
        conn.execute(
            "DELETE FROM expert_tags WHERE expert_id = ?",
            (expert_id,),
        )
        for tag_id in tag_ids:
            conn.execute(
                "INSERT INTO expert_tags(expert_id, tag_id) VALUES (?,?)",
                (expert_id, tag_id),
            )

    def create_expert(self, expert: Expert) -> Expert:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO experts("
                "expert_id, agent_id, name, description, owner_id, status, "
                "category_id, folder_id, created_at, updated_at, deleted_at, "
                "native_owner_id"
                ") VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    expert.expert_id,
                    expert.agent_id,
                    expert.name,
                    expert.description,
                    expert.owner_id,
                    expert.status.value,
                    expert.category_id,
                    expert.folder_id,
                    _dump_dt(expert.created_at),
                    _dump_dt(expert.updated_at),
                    _dump_dt(expert.deleted_at),
                    expert.native_owner_id,
                ),
            )
            self._set_tags(conn, expert.expert_id, expert.tag_ids)
        return expert

    def get_expert(
        self,
        expert_id: str,
        *,
        include_archived: bool = False,
    ) -> Expert | None:
        with self._guard.lock:
            conn = self._guard.conn
            row = conn.execute(
                "SELECT * FROM experts WHERE expert_id = ?",
                (expert_id,),
            ).fetchone()
            if row is None:
                return None
            expert = self._row_to_expert(conn, row)
        if expert.deleted_at is not None and not include_archived:
            return None
        if (
            expert.status is ExpertStatus.ARCHIVED
            and expert.deleted_at is None
            and not include_archived
        ):
            return None
        return expert

    def list_experts(
        self,
        *,
        q: str | None = None,
        category_id: str | None = None,
        folder_id: str | None = None,
        tag_id: str | None = None,
        status: ExpertStatus | None = None,
        owner_id: str | None = None,
        include_archived: bool = False,
    ) -> list[Expert]:
        clauses: list[str] = []
        params: list[object] = []
        if owner_id is not None:
            clauses.append("owner_id = ?")
            params.append(owner_id)
        if not include_archived:
            clauses.append("deleted_at IS NULL")
            clauses.append("status != ?")
            params.append(ExpertStatus.ARCHIVED.value)
        if q:
            clauses.append("(name LIKE ? OR description LIKE ?)")
            params.extend([f"%{q}%", f"%{q}%"])
        if category_id:
            clauses.append("category_id = ?")
            params.append(category_id)
        if folder_id:
            clauses.append("folder_id = ?")
            params.append(folder_id)
        if status:
            clauses.append("status = ?")
            params.append(status.value)
        sql = "SELECT * FROM experts"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY updated_at DESC"
        with self._guard.lock:
            conn = self._guard.conn
            rows = conn.execute(sql, params).fetchall()
            experts = [self._row_to_expert(conn, r) for r in rows]
        if tag_id:
            experts = [e for e in experts if tag_id in e.tag_ids]
        return experts

    def update_expert(self, expert: Expert) -> Expert:
        expert.updated_at = utc_now()
        with self._tx() as conn:
            conn.execute(
                "UPDATE experts SET agent_id=?, name=?, description=?, owner_id=?, "
                "status=?, category_id=?, folder_id=?, updated_at=?, deleted_at=?, "
                "native_owner_id=? WHERE expert_id=?",
                (
                    expert.agent_id,
                    expert.name,
                    expert.description,
                    expert.owner_id,
                    expert.status.value,
                    expert.category_id,
                    expert.folder_id,
                    _dump_dt(expert.updated_at),
                    _dump_dt(expert.deleted_at),
                    expert.native_owner_id,
                    expert.expert_id,
                ),
            )
            self._set_tags(conn, expert.expert_id, expert.tag_ids)
        return expert

    # --- bindings ---
    def active_binding_for_agent(self, agent_id: str) -> Expert | None:
        """The single non-archived governance relation for ``agent_id``, if any."""
        with self._guard.lock:
            conn = self._guard.conn
            row = conn.execute(
                "SELECT * FROM experts WHERE agent_id = ? "
                f"AND {ACTIVE_BINDING_PREDICATE} "
                "ORDER BY created_at ASC LIMIT 1",
                (agent_id,),
            ).fetchone()
            if row is None:
                return None
            return self._row_to_expert(conn, row)

    def archived_bindings_for_agent(self, agent_id: str) -> list[Expert]:
        with self._guard.lock:
            conn = self._guard.conn
            rows = conn.execute(
                "SELECT * FROM experts WHERE agent_id = ? "
                f"AND NOT ({ACTIVE_BINDING_PREDICATE}) "
                "ORDER BY updated_at DESC",
                (agent_id,),
            ).fetchall()
            return [self._row_to_expert(conn, r) for r in rows]

    def active_binding_agent_ids(self) -> set[str]:
        """Agent ids with an active relation, without disclosing whose it is."""
        with self._guard.lock:
            rows = self._guard.conn.execute(
                "SELECT DISTINCT agent_id FROM experts "
                f"WHERE {ACTIVE_BINDING_PREDICATE}"
            ).fetchall()
        return {r["agent_id"] for r in rows}

    def conflicted_agent_ids(self) -> set[str]:
        with self._guard.lock:
            rows = self._guard.conn.execute(
                "SELECT agent_id FROM expert_binding_conflicts",
            ).fetchall()
        return {r["agent_id"] for r in rows}

    def workbench_draft_expert_ids(self) -> set[str]:
        with self._guard.lock:
            try:
                rows = self._guard.conn.execute(
                    "SELECT expert_id FROM expert_draft"
                ).fetchall()
            except Exception:  # noqa: BLE001
                return set()
        return {r["expert_id"] for r in rows}

    # --- audit ---
    def record_audit(
        self,
        *,
        actor_id: str,
        action: str,
        result: str,
        expert_id: str | None = None,
        agent_id: str | None = None,
        detail: dict[str, Any] | None = None,
    ) -> str:
        audit_id = new_id("aud")
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO expert_audit("
                "id, actor_id, action, expert_id, agent_id, result, "
                "detail_json, created_at) VALUES (?,?,?,?,?,?,?,?)",
                (
                    audit_id,
                    actor_id,
                    action,
                    expert_id,
                    agent_id,
                    result,
                    json.dumps(detail or {}),
                    _dump_dt(utc_now()),
                ),
            )
        return audit_id

    def soft_delete_expert(self, expert_id: str) -> Expert | None:
        """Archive expert. Idempotent: already-archived returns the same row."""
        expert = self.get_expert(expert_id, include_archived=True)
        if expert is None:
            return None
        if expert.deleted_at is not None or expert.status is ExpertStatus.ARCHIVED:
            return expert
        now = utc_now()
        expert.status = ExpertStatus.ARCHIVED
        expert.deleted_at = now
        expert.updated_at = now
        return self.update_expert(expert)
