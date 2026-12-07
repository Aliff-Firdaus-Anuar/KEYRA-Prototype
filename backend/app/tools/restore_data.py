"""Bare-metal SQLite disaster recovery restore CLI with SHA-256 verification and safety snapshot."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import zipfile
from contextlib import closing
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import config
from services import backup_service
from services.errors import AppError


def _backups_dir() -> Path:
    config.ensure_storage()
    return (config.get_data_root() / "backups").resolve()


def restore_backup(filename: str | None = None, *, latest: bool = False) -> dict:
    """Restore KEYRA SQLite DB atomically from a SHA-256 verified backup archive."""
    config.ensure_storage()
    backups = backup_service.list_backups()
    target_name = (backups[0]["filename"] if backups else "") if (latest and not filename) else (filename or "")
    if not target_name:
        raise AppError(404, "No backup snapshot selected or available to restore.", "NOT_FOUND")

    verification = backup_service.verify_backup(target_name)
    if not verification.get("valid"):
        raise AppError(422, f"Backup integrity verification failed for {target_name}.", "CORRUPT_BACKUP")

    db_path = config.get_db_path()
    safety_snapshot: str | None = None
    if db_path.is_file():
        safety = backup_service.create_backup(
            actor={"id": None, "email": "restore-guard@keyra.local"},
            ip="127.0.0.1",
        )
        safety_snapshot = safety["filename"]

    archive_path = (_backups_dir() / target_name).resolve()
    tmp_db = db_path.parent / f".restore_{os.getpid()}.db.tmp"
    try:
        with zipfile.ZipFile(archive_path, "r") as zf:
            tmp_db.write_bytes(zf.read("keyra_v3.db"))
        for suffix in ("-wal", "-shm"):
            Path(f"{db_path}{suffix}").unlink(missing_ok=True)
        os.replace(tmp_db, db_path)
    finally:
        tmp_db.unlink(missing_ok=True)

    with closing(sqlite3.connect(str(db_path), timeout=15.0)) as con:
        integrity = str(con.execute("PRAGMA integrity_check").fetchone()[0])

    return {
        "ok": integrity.lower() == "ok",
        "restored_from": target_name,
        "safety_backup": safety_snapshot,
        "integrity_check": integrity,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="KEYRA V3 Bare-Metal Disaster Recovery Restore Tool.")
    parser.add_argument("--backup", default=None, help="Backup filename inside GlenmarieV3Data/backups")
    parser.add_argument("--latest", action="store_true", help="Restore the newest backup snapshot")
    args = parser.parse_args()

    result = restore_backup(filename=args.backup, latest=args.latest or not args.backup)
    print(json.dumps(result, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
