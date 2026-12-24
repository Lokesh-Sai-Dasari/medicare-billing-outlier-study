"""Small DuckDB helpers: connect, pass settings as SQL variables, run a file."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import duckdb

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"

SQL_FILES = (
    "01_load_providers.sql",
    "02_load_exclusions.sql",
    "03_labels.sql",
    "04_visit_mix.sql",
    "05_features.sql",
    "06_peer_groups.sql",
    "07_robust_z.sql",
    "08_scores.sql",
)


def connect(path: str | Path = ":memory:", memory_limit: str | None = None):
    con = duckdb.connect(str(path))
    if memory_limit:
        con.execute(f"SET memory_limit = '{memory_limit}'").fetchall()
    return con


def set_variables(con, **variables) -> None:
    """Expose Python values to the SQL files as getvariable('name')."""
    for name, value in variables.items():
        if not name.isidentifier():
            raise ValueError(f"bad variable name: {name}")
        if isinstance(value, date):
            con.execute(
                f"SET VARIABLE {name} = CAST(? AS DATE)", [value.isoformat()]
            ).fetchall()
        elif isinstance(value, Path):
            con.execute(f"SET VARIABLE {name} = ?", [value.as_posix()]).fetchall()
        else:
            con.execute(f"SET VARIABLE {name} = ?", [value]).fetchall()


def run_sql_file(con, name: str) -> None:
    """Run every statement of one file in `sql/`."""
    text = (SQL_DIR / name).read_text(encoding="utf-8")
    con.execute(text).fetchall()


def scalar(con, query: str):
    return con.execute(query).fetchall()[0][0]
