"""SHA-256 verified SQLite backup creation, listing, and integrity verification."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import tempfile
import threading
import time
import zipfile
from datetime import datetime
from pathlib import Path

import config
from db.connection import session
from db.schema import SCHEMA_VERSION
from repositories import audit_repo
from services import event_bus
from services.errors import AppError

_SAFE_BACKUP_NAME = re.compile(r"^[A-Za-z0-9_.-]+\.zip$")
_SCHED_LOCK = threading.Lock()
_SCHED_STOP = threading.Event()
_SCHED_THREAD: threading.Thread | None = None
_SCHED_STATE: dict = {
    "enabled": False,
    "interval_seconds": 3600,
    "keep_hourly": 24,
    "keep_daily": 7,
    "keep_weekly": 4,
    "started_at": None,
    "last_run_at": None,
    "next_run_at": None,
    "last_backup_filename": None,
    "last_error": None,
}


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
    event_bus.publish("security_event", {"kind": "backup_created", "filename": filename})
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


def apply_gfs_retention(keep_hourly: int = 24, keep_daily: int = 7, keep_weekly: int = 4) -> dict:
    """Apply Grandfather-Father-Son retention on backups/ inside KEYRA data root."""
    bdir = _backups_dir()
    files = sorted(bdir.glob("*.zip"), key=lambda x: x.stat().st_mtime, reverse=True)
    keep: set[Path] = set(files[: max(0, keep_hourly)])
    seen_days: set[str] = set()
    seen_weeks: set[str] = set()

    for p in files[max(0, keep_hourly) :]:
        dt = datetime.fromtimestamp(p.stat().st_mtime)
        day_key = dt.strftime("%Y-%m-%d")
        week_key = dt.strftime("%G-W%V")
        if len(seen_days) < keep_daily and day_key not in seen_days:
            seen_days.add(day_key)
            keep.add(p)
        elif len(seen_weeks) < keep_weekly and week_key not in seen_weeks:
            seen_weeks.add(week_key)
            keep.add(p)

    removed = 0
    for p in files:
        if p not in keep and p.resolve().parent == bdir:
            p.unlink(missing_ok=True)
            removed += 1
    return {"kept": len(keep), "removed": removed}


def _scheduler_loop(interval_seconds: int) -> None:
    while not _SCHED_STOP.wait(interval_seconds):
        try:
            res = create_backup(actor={"id": None, "email": "system@keyra.local"}, ip="127.0.0.1")
            apply_gfs_retention(
                keep_hourly=int(_SCHED_STATE["keep_hourly"]),
                keep_daily=int(_SCHED_STATE["keep_daily"]),
                keep_weekly=int(_SCHED_STATE["keep_weekly"]),
            )
            with _SCHED_LOCK:
                now = time.time()
                _SCHED_STATE["last_run_at"] = now
                _SCHED_STATE["next_run_at"] = now + interval_seconds
                _SCHED_STATE["last_backup_filename"] = res.get("filename")
                _SCHED_STATE["last_error"] = None
        except Exception as exc:
            with _SCHED_LOCK:
                _SCHED_STATE["last_error"] = str(exc)[:200]
                _SCHED_STATE["next_run_at"] = time.time() + interval_seconds


def start_hourly_scheduler(interval_seconds: int = 3600) -> dict:
    """Start non-blocking hourly online backup + GFS retention thread."""
    global _SCHED_THREAD
    if os.environ.get("KEYRA_BACKUP_SCHEDULER", "1") != "1" or os.environ.get("PYTEST_CURRENT_TEST"):
        with _SCHED_LOCK:
            _SCHED_STATE["enabled"] = False
        return dict(_SCHED_STATE)

    with _SCHED_LOCK:
        if _SCHED_THREAD is not None and _SCHED_THREAD.is_alive():
            return dict(_SCHED_STATE)
        _SCHED_STOP.clear()
        now = time.time()
        _SCHED_STATE["enabled"] = True
        _SCHED_STATE["interval_seconds"] = max(60, int(interval_seconds))
        _SCHED_STATE["started_at"] = now
        _SCHED_STATE["next_run_at"] = now + _SCHED_STATE["interval_seconds"]
        _SCHED_THREAD = threading.Thread(
            target=_scheduler_loop,
            args=(_SCHED_STATE["interval_seconds"],),
            name="keyra-hourly-backup",
            daemon=True,
        )
        _SCHED_THREAD.start()
        return dict(_SCHED_STATE)


def stop_hourly_scheduler() -> None:
    global _SCHED_THREAD
    _SCHED_STOP.set()
    with _SCHED_LOCK:
        _SCHED_STATE["enabled"] = False
        _SCHED_THREAD = None


def get_scheduler_status() -> dict:
    with _SCHED_LOCK:
        st = dict(_SCHED_STATE)
    backups = list_backups()
    st["total_snapshots"] = len(backups)
    st["latest_snapshot"] = backups[0] if backups else None
    return st
