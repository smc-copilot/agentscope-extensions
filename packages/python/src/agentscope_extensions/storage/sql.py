"""SQL dialect helpers."""

from __future__ import annotations

from typing import Literal

SqlDialect = Literal["sqlite", "postgresql"]


def adapt_placeholders(sql: str, dialect: SqlDialect) -> str:
    """Rewrite ``?`` placeholders for the target dialect.

    Statements in this package use SQLite ``?`` placeholders. PostgreSQL
    (psycopg) expects ``%s``. String literals in our statements do not
    contain question marks.
    """
    if dialect == "sqlite":
        return sql
    return sql.replace("?", "%s")
