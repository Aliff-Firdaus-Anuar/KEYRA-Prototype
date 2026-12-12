"""Additive migration: drop dead columns (otp_*, outlook_sync_state)."""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import config


def migrate() -> int:
    config.ensure_storage()
    db_path = config.get_db_path()

    with sqlite3.connect(str(db_path), timeout=15.0) as con:
        # Check columns exist before dropping
        cols = {r[1] for r in con.execute("PRAGMA table_info(users)").fetchall()}
        to_drop_users = [c for c in ("otp_hash", "otp_expires", "otp_attempts") if c in cols]
        for col in to_drop_users:
            print(f"Dropping users.{col}")
            con.execute(f"ALTER TABLE users DROP COLUMN {col}")

        cols_tasks = {r[1] for r in con.execute("PRAGMA table_info(tasks)").fetchall()}
        if "outlook_sync_state" in cols_tasks:
            print("Dropping tasks.outlook_sync_state")
            con.execute("ALTER TABLE tasks DROP COLUMN outlook_sync_state")

        con.commit()
        print("Migration complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(migrate())
