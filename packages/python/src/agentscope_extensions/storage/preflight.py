"""Read-only storage checks. Never mutates schema or rows."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any


@dataclass
class PreflightReport:
    expert_count: int
    grant_count: int
    conflicts: list[dict[str, Any]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.conflicts


def preflight(conn: Any) -> PreflightReport:
    """Count experts and grants and list binding conflicts.

    ``conn`` must already be migrated. This function only runs SELECT.
    """
    experts = conn.execute("SELECT COUNT(*) AS n FROM experts").fetchone()
    grants = conn.execute("SELECT COUNT(*) AS n FROM expert_grant").fetchone()
    rows = conn.execute(
        "SELECT agent_id, expert_ids_json FROM expert_binding_conflicts"
    ).fetchall()
    conflicts = [
        {
            "agent_id": row["agent_id"],
            "expert_ids": json.loads(row["expert_ids_json"]),
        }
        for row in rows
    ]
    return PreflightReport(
        expert_count=int(experts["n"]),
        grant_count=int(grants["n"]),
        conflicts=conflicts,
    )
