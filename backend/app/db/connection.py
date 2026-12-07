"""SQLite connection manager with forensic delete and strict foreign keys."""
from __future__ import annotations

import sqlite3
from contextlib import closing, contextmanager
from typing import Iterator

import config


def connect() -> sqlite3.Connection:
    config.ensure_storage()
    con = sqlite3.connect(str(config.get_db_path()), timeout=30.0, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout = 30000;")
    con.execute("PRAGMA journal_mode = WAL;")
    con.execute("PRAGMA foreign_keys = ON;")
    con.execute("PRAGMA secure_delete = ON;")
    return con


@contextmanager
def session(write: bool = False) -> Iterator[sqlite3.Connection]:
    with closing(connect()) as con:
        con.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            yield con
        except Exception:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
        else:
            if con.in_transaction:
                con.execute("COMMIT")
