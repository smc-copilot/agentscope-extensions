"""SQLite repository for experts and taxonomies (transactional)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime

from agentscope_extensions.experts.db import ConnectionGuard
from agentscope_extensions.experts.models import (
    Category,
    Expert,
    ExpertStatus,
    Folder,
    Tag,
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

    def delete_tag(self, tag_id: str) -> bool:
        with self._tx() as conn:
            cur = conn.execute("DELETE FROM tags WHERE id = ?", (tag_id,))
            return cur.rowcount > 0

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
                "category_id, folder_id, created_at, updated_at, deleted_at"
                ") VALUES (?,?,?,?,?,?,?,?,?,?,?)",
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
                ),
            )
            self._set_tags(conn, expert.expert_id, expert.tag_ids)
        return expert

    def get_expert(
        self,
        expert_id: str,
        *,
        include_deleted: bool = False,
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
        if expert.deleted_at is not None and not include_deleted:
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
        include_archived: bool = False,
        include_deleted: bool = False,
    ) -> list[Expert]:
        clauses: list[str] = []
        params: list[object] = []
        if not include_deleted:
            clauses.append("deleted_at IS NULL")
        if not include_archived:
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
                "status=?, category_id=?, folder_id=?, updated_at=?, deleted_at=? "
                "WHERE expert_id=?",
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
                    expert.expert_id,
                ),
            )
            self._set_tags(conn, expert.expert_id, expert.tag_ids)
        return expert

    def soft_delete_expert(self, expert_id: str) -> Expert | None:
        expert = self.get_expert(expert_id, include_deleted=True)
        if expert is None or expert.deleted_at is not None:
            return None
        now = utc_now()
        expert.status = ExpertStatus.ARCHIVED
        expert.deleted_at = now
        expert.updated_at = now
        return self.update_expert(expert)
