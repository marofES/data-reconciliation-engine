"""SQLite warehouse helpers."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]


def connect(path: Path) -> sqlite3.Connection:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.execute("PRAGMA journal_mode=OFF")
    con.execute("PRAGMA synchronous=OFF")
    return con


def write_df(con: sqlite3.Connection, table: str, df: pd.DataFrame, if_exists: str = "replace") -> None:
    df.to_sql(table, con, if_exists=if_exists, index=False, chunksize=20000)


def read(con: sqlite3.Connection, sql: str, params=()) -> pd.DataFrame:
    return pd.read_sql_query(sql, con, params=params)


def run_sql_file(con: sqlite3.Connection, path: Path) -> None:
    con.executescript(Path(path).read_text(encoding="utf-8"))
    con.commit()
