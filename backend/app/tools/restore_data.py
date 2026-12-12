"""Bare-metal disaster recovery restore CLI with decryption, SHA-256 verification and safety snapshot."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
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


def _restore_files(zf: zipfile.ZipFile, manifest: dict) -> tuple[int, list[str]]:
    """Write backed-up documents/avatars/voices back into the data root."""
    root = config.get_data_root().resolve()
    restored = 0
    skipped: list[str] = []
    for entry in manifest.get("files") or []:
        arcname = str(entry.get("path") or "")
        parts = Path(arcname).parts
        if not arcname or arcname.startswith("/") or ".." in parts or parts[0] not in {"vault", "avatars", "voices"}:
            skipped.append(arcname or "<empty>")
            continue
        target = (root / arcname).resolve()
        if root not in target.parents:
            skipped.append(arcname)
            continue
        try:
            blob = zf.read(arcname)
        except KeyError:
            skipped.append(arcname)
            continue
        if hashlib.sha256(blob).hexdigest() != str(entry.get("sha256", "")):
            raise AppError(422, f"File hash mismatch inside backup: {arcname}", "CORRUPT_BACKUP")
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_file = target.with_name(target.name + ".restoretmp")
        tmp_file.write_bytes(blob)
        os.replace(tmp_file, target)
        restored += 1
    return restored, skipped


def restore_backup(filename: str | None = None, *, latest: bool = False) -> dict:
    """Restore the SQLite database and document stores from a verified backup."""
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

    tmp_db = db_path.parent / f".restore_{os.getpid()}.db.tmp"
    files_restored = 0
    files_skipped: list[str] = []
    try:
        with tempfile.TemporaryDirectory() as tmp_dir:
            zip_path = backup_service.materialize_archive(target_name, Path(tmp_dir))
            with zipfile.ZipFile(zip_path, "r") as zf:
                manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
                tmp_db.write_bytes(zf.read("keyra_v3.db"))
                files_restored, files_skipped = _restore_files(zf, manifest)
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
        "encrypted": bool(verification.get("encrypted")),
        "files_restored": files_restored,
        "files_skipped": files_skipped,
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
