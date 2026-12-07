"""SHA-256 verified SQLite backup creation, listing, and integrity verification."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import tempfile
import time
import zipfile
from datetime import datetime
from pathlib import Path

import config
from db.connection import session
from db.schema import SCHEMA_VERSION
from repositories import audit_repo
from services.errors import AppError

_SAFE_BACKUP_NAME = re.compile(r"^[A-Za-z0-9_.-]+\.zip$")


def _backups_dir() -> Path:
    config.ensure_storage()
    return (config.get_data_root() / "backups").resolve()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def create_backup(actor: dict, ip: str = "") -> dict:
    bdir = _backups_dir()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    filename = f"keyra_v3_backup_{stamp}.zip"
    target_zip = (bdir / filename).resolve()

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_db = Path(tmp_dir) / "keyra_v3.db"
        src = sqlite3.connect(str(config.get_db_path()), timeout=15.0)
        dst = sqlite3.connect(str(tmp_db))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

        db_bytes = tmp_db.read_bytes()
        digest = _sha256_bytes(db_bytes)
        manifest = {
            "filename": filename,
            "schema_version": SCHEMA_VERSION,
            "sha256": digest,
            "size_bytes": len(db_bytes),
            "created_at": time.time(),
        }
        with zipfile.ZipFile(target_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("keyra_v3.db", db_bytes)
            zf.writestr("manifest.json", json.dumps(manifest, indent=2))

    with session(write=True) as con:
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="backup_created",
            resource_type="backup",
            resource_id=filename,
            detail_redacted=f"sha256={digest[:16]}",
            ip=ip,
        )
    return {**manifest, "zip_size_bytes": target_zip.stat().st_size}


def list_backups() -> list[dict]:
    bdir = _backups_dir()
    items: list[dict] = []
    for p in sorted(bdir.glob("*.zip"), key=lambda x: x.stat().st_mtime, reverse=True):
        stat = p.stat()
        items.append({"filename": p.name, "zip_size_bytes": stat.st_size, "created_at": stat.st_mtime})
    return items


def verify_backup(filename: str) -> dict:
    if not _SAFE_BACKUP_NAME.fullmatch(filename or ""):
        raise AppError(422, "Invalid backup filename.", "INVALID_FILENAME")
    bdir = _backups_dir()
    candidate = (bdir / filename).resolve()
    if candidate.parent != bdir or not candidate.is_file():
        raise AppError(404, "Backup file not found.", "NOT_FOUND")

    try:
        with zipfile.ZipFile(candidate, "r") as zf:
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            db_bytes = zf.read("keyra_v3.db")
    except Exception:
        return {"filename": filename, "valid": False, "error": "Corrupt backup archive or missing manifest."}

    actual = _sha256_bytes(db_bytes)
    expected = str(manifest.get("sha256", ""))
    return {
        "filename": filename,
        "valid": bool(expected and actual == expected),
        "expected_sha256": expected,
        "actual_sha256": actual,
        "schema_version": manifest.get("schema_version"),
    }
