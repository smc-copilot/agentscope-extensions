"""SQLite repository for experts and taxonomies."""

from __future__ import annotations

import sqlite3
from datetime import datetime

from agentscope_extensions.experts.models import (
    Category,
    Expert,
    ExpertStatus,
    Folder,
    Tag,
    utc_now,
)


def _parse_dt(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _dump_dt(value: datetime) -> str:
    return value.isoformat()


class ExpertStore:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    # --- categories ---
    def create_category(self, category: Category) -> Category:
        self._conn.execute(
            "INSERT INTO categories(id, name, created_at, updated_at) VALUES (?,?,?,?)",
            (
                category.id,
                category.name,
                _dump_dt(category.created_at),
                _dump_dt(category.updated_at),
            ),
        )
        self._conn.commit()
        return category

    def list_categories(self) -> list[Category]:
        rows = self._conn.execute(
            "SELECT * FROM categories ORDER BY name",
        ).fetchall()
        return [
            Category(
                id=r["id"],
                name=r["name"],
                created_at=_parse_dt(r["created_at"]),
                updated_at=_parse_dt(r["updated_at"]),
            )
            for r in rows
        ]

    def delete_category(self, category_id: str) -> bool:
        cur = self._conn.execute(
            "DELETE FROM categories WHERE id = ?",
            (category_id,),
        )
        self._conn.commit()
        return cur.rowcount > 0

    # --- folders ---
    def create_folder(self, folder: Folder) -> Folder:
        self._conn.execute(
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
        self._conn.commit()
        return folder

    def list_folders(self) -> list[Folder]:
        rows = self._conn.execute(
            "SELECT * FROM folders ORDER BY name",
        ).fetchall()
        return [
            Folder(
                id=r["id"],
                name=r["name"],
                category_id=r["category_id"],
                created_at=_parse_dt(r["created_at"]),
                updated_at=_parse_dt(r["updated_at"]),
            )
            for r in rows
        ]

    def delete_folder(self, folder_id: str) -> bool:
        cur = self._conn.execute(
            "DELETE FROM folders WHERE id = ?",
            (folder_id,),
        )
        self._conn.commit()
        return cur.rowcount > 0

    # --- tags ---
    def create_tag(self, tag: Tag) -> Tag:
        self._conn.execute(
            "INSERT INTO tags(id, name, created_at, updated_at) VALUES (?,?,?,?)",
            (tag.id, tag.name, _dump_dt(tag.created_at), _dump_dt(tag.updated_at)),
        )
        self._conn.commit()
        return tag

    def list_tags(self) -> list[Tag]:
        rows = self._conn.execute("SELECT * FROM tags ORDER BY name").fetchall()
        return [
            Tag(
                id=r["id"],
                name=r["name"],
                created_at=_parse_dt(r["created_at"]),
                updated_at=_parse_dt(r["updated_at"]),
            )
            for r in rows
        ]

    def delete_tag(self, tag_id: str) -> bool:
        cur = self._conn.execute("DELETE FROM tags WHERE id = ?", (tag_id,))
        self._conn.commit()
        return cur.rowcount > 0

    # --- experts ---
    def _tag_ids_for(self, expert_id: str) -> list[str]:
        rows = self._conn.execute(
            "SELECT tag_id FROM expert_tags WHERE expert_id = ? ORDER BY tag_id",
            (expert_id,),
        ).fetchall()
        return [r["tag_id"] for r in rows]

    def _row_to_expert(self, row: sqlite3.Row) -> Expert:
        return Expert(
            expert_id=row["expert_id"],
            agent_id=row["agent_id"],
            name=row["name"],
            description=row["description"],
            owner_id=row["owner_id"],
            status=ExpertStatus(row["status"]),
            category_id=row["category_id"],
            folder_id=row["folder_id"],
            tag_ids=self._tag_ids_for(row["expert_id"]),
            created_at=_parse_dt(row["created_at"]),
            updated_at=_parse_dt(row["updated_at"]),
        )

    def create_expert(self, expert: Expert) -> Expert:
        self._conn.execute(
            "INSERT INTO experts("
            "expert_id, agent_id, name, description, owner_id, status, "
            "category_id, folder_id, created_at, updated_at"
            ") VALUES (?,?,?,?,?,?,?,?,?,?)",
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
            ),
        )
        self._set_tags(expert.expert_id, expert.tag_ids)
        self._conn.commit()
        return expert

    def _set_tags(self, expert_id: str, tag_ids: list[str]) -> None:
        self._conn.execute(
            "DELETE FROM expert_tags WHERE expert_id = ?",
            (expert_id,),
        )
        for tag_id in tag_ids:
            self._conn.execute(
                "INSERT INTO expert_tags(expert_id, tag_id) VALUES (?,?)",
                (expert_id, tag_id),
            )

    def get_expert(self, expert_id: str) -> Expert | None:
        row = self._conn.execute(
            "SELECT * FROM experts WHERE expert_id = ?",
            (expert_id,),
        ).fetchone()
        return None if row is None else self._row_to_expert(row)

    def list_experts(
        self,
        *,
        q: str | None = None,
        category_id: str | None = None,
        folder_id: str | None = None,
        tag_id: str | None = None,
        status: ExpertStatus | None = None,
    ) -> list[Expert]:
        clauses: list[str] = []
        params: list[object] = []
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
        rows = self._conn.execute(sql, params).fetchall()
        experts = [self._row_to_expert(r) for r in rows]
        if tag_id:
            experts = [e for e in experts if tag_id in e.tag_ids]
        return experts

    def update_expert(self, expert: Expert) -> Expert:
        expert.updated_at = utc_now()
        self._conn.execute(
            "UPDATE experts SET agent_id=?, name=?, description=?, owner_id=?, "
            "status=?, category_id=?, folder_id=?, updated_at=? WHERE expert_id=?",
            (
                expert.agent_id,
                expert.name,
                expert.description,
                expert.owner_id,
                expert.status.value,
                expert.category_id,
                expert.folder_id,
                _dump_dt(expert.updated_at),
                expert.expert_id,
            ),
        )
        self._set_tags(expert.expert_id, expert.tag_ids)
        self._conn.commit()
        return expert

    def delete_expert(self, expert_id: str) -> bool:
        cur = self._conn.execute(
            "DELETE FROM experts WHERE expert_id = ?",
            (expert_id,),
        )
        self._conn.commit()
        return cur.rowcount > 0
