"""Read-only SQL tools for the Chinook database, named like LangChain's SQLDatabaseToolkit so the
skills from deepagents/examples/text-to-sql-agent (which name sql_db_schema and sql_db_query) work unchanged."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from langchain_core.tools import tool

DB = Path(__file__).resolve().parent / "chinook.db"
MAX_ROWS = 50


def connect(db: Path = DB) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{db}?mode=ro", uri=True)


def run_sql(sql: str, db: Path = DB) -> list[tuple]:
    with connect(db) as con:
        return con.execute(sql).fetchall()


@tool
def sql_db_list_tables() -> str:
    """List the tables in the database."""
    rows = run_sql("select name from sqlite_master where type='table' order by name")
    return ", ".join(r[0] for r in rows)


@tool
def sql_db_schema(table_names: str) -> str:
    """Schema and 3 sample rows for a comma-separated list of tables."""
    out = []
    with connect() as con:
        for t in [x.strip() for x in table_names.split(",") if x.strip()]:
            row = con.execute("select sql from sqlite_master where type='table' and name=?", (t,)).fetchone()
            if not row:
                out.append(f"Error: no table {t}")
                continue
            sample = con.execute(f'select * from "{t}" limit 3').fetchall()
            out.append(row[0] + "\n/* 3 rows:\n" + "\n".join(map(str, sample)) + "\n*/")
    return "\n\n".join(out)


@tool
def sql_db_query(query: str) -> str:
    """Run one read-only SQL query and return up to 50 rows. On error, rewrite and try again."""
    try:
        rows = run_sql(query)
    except sqlite3.Error as e:
        return f"Error: {e}"
    if not rows:
        return "(no rows)"
    more = f"\n... {len(rows) - MAX_ROWS} more rows" if len(rows) > MAX_ROWS else ""
    return "\n".join(map(str, rows[:MAX_ROWS])) + more


SQL_TOOLS = [sql_db_list_tables, sql_db_schema, sql_db_query]
