"""Encrypted, SHA-256 verified backup creation, listing, and integrity verification.

Backups contain the SQLite database **and** the on-disk document stores
(``vault/``, ``avatars/``, ``voices/``) so a restore cannot leave database rows
pointing at missing files. Archives are encrypted with AES-256-GCM by default
because they contain the full tenant ledger and PII ciphertext.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import struct
import tempfile
import threading
import time
import zipfile
from datetime import datetime
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import config
from db.connection import session
from db.schema import SCHEMA_VERSION
from repositories import audit_repo
from services import event_bus
from services.errors import AppError

_SAFE_BACKUP_NAME = re.compile(r"^[A-Za-z0-9_.-]+\.zip$")
_MAGIC = b"KEYRABK1"
_CHUNK = 1024 * 1024
_FILE_DIRS = ("vault", "avatars", "voices")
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


def _load_backup_key(*, create_if_missing: bool = True) -> bytes | None:
    """Return the 32-byte AES key, or ``None`` when encryption is disabled.

    The key is kept outside the archive and never logged. ``KEYRA_BACKUP_KEY``
    (64 hex chars) overrides the key file so the key can live in a secret manager
    and stay separate from the archive it protects.
    """
    if not config.backup_encryption_enabled():
        return None
    raw_env = os.environ.get("KEYRA_BACKUP_KEY", "").strip()
    if raw_env:
        try:
            key = bytes.fromhex(raw_env)
        except ValueError as exc:
            raise AppError(500, "KEYRA_BACKUP_KEY must be 64 hex characters.", "INVALID_BACKUP_KEY") from exc
        if len(key) != 32:
            raise AppError(500, "KEYRA_BACKUP_KEY must be 32 bytes (64 hex chars).", "INVALID_BACKUP_KEY")
        return key

    key_path = config.get_backup_key_path()
    if key_path.is_file():
        try:
            key = bytes.fromhex(key_path.read_text(encoding="ascii").strip())
        except (OSError, ValueError) as exc:
            raise AppError(500, "Backup key file is unreadable or corrupt.", "INVALID_BACKUP_KEY") from exc
        if len(key) != 32:
            raise AppError(500, "Backup key file must hold 32 bytes (64 hex chars).", "INVALID_BACKUP_KEY")
        return key

    if not create_if_missing:
        raise AppError(
            422,
            "This backup is encrypted but the key is missing. Provide KEYRA_BACKUP_KEY or restore the key file.",
            "BACKUP_KEY_MISSING",
        )

    key = os.urandom(32)
    fd = os.open(str(key_path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(fd, key.hex().encode("ascii"))
    finally:
        os.close(fd)
    return key


def _encrypt_stream(src: Path, dst: Path, key: bytes) -> None:
    """AES-256-GCM in 1 MB authenticated chunks (encrypt-then-authenticate)."""
    nonce_base = os.urandom(12)
    cipher = AESGCM(key)
    with src.open("rb") as fin, dst.open("wb") as fout:
        fout.write(_MAGIC)
        fout.write(nonce_base)
        counter = 0
        while True:
            chunk = fin.read(_CHUNK)
            if not chunk:
                fout.write(struct.pack(">I", 0))
                break
            aad = _MAGIC + counter.to_bytes(8, "big")
            sealed = cipher.encrypt(nonce_base[:4] + counter.to_bytes(8, "big"), chunk, aad)
            fout.write(struct.pack(">I", len(sealed)))
            fout.write(sealed)
            counter += 1


def _decrypt_stream(src: Path, dst: Path, key: bytes) -> None:
    cipher = AESGCM(key)
    with src.open("rb") as fin:
        if fin.read(len(_MAGIC)) != _MAGIC:
            raise AppError(422, "Not a KEYRA encrypted backup archive.", "CORRUPT_BACKUP")
        nonce_base = fin.read(12)
        if len(nonce_base) != 12:
            raise AppError(422, "Backup archive header is truncated.", "CORRUPT_BACKUP")
        counter = 0
        with dst.open("wb") as fout:
            while True:
                header = fin.read(4)
                if len(header) != 4:
                    raise AppError(422, "Backup archive is truncated.", "CORRUPT_BACKUP")
                length = struct.unpack(">I", header)[0]
                if length == 0:
                    break
                sealed = fin.read(length)
                if len(sealed) != length:
                    raise AppError(422, "Backup archive is truncated.", "CORRUPT_BACKUP")
                aad = _MAGIC + counter.to_bytes(8, "big")
                try:
                    plain = cipher.decrypt(nonce_base[:4] + counter.to_bytes(8, "big"), sealed, aad)
                except Exception as exc:
                    raise AppError(
                        422,
                        "Backup decryption failed - wrong key or tampered archive.",
                        "CORRUPT_BACKUP",
                    ) from exc
                fout.write(plain)
                counter += 1


def _is_encrypted(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            return fh.read(len(_MAGIC)) == _MAGIC
    except OSError:
        return False


def _collect_files(root: Path) -> list[tuple[Path, str]]:
    entries: list[tuple[Path, str]] = []
    for name in _FILE_DIRS:
        base = root / name
        if not base.is_dir():
            continue
        for path in base.rglob("*"):
            if path.is_file() and not path.is_symlink():
                entries.append((path, path.relative_to(root).as_posix()))
    return entries


def create_backup(actor: dict, ip: str = "") -> dict:
    bdir = _backups_dir()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    filename = f"keyra_v3_backup_{stamp}.zip"
    target_zip = (bdir / filename).resolve()
    key = _load_backup_key()

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        tmp_db = tmp / "keyra_v3.db"
        src = sqlite3.connect(str(config.get_db_path()), timeout=15.0)
        dst = sqlite3.connect(str(tmp_db))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

        db_bytes = tmp_db.read_bytes()
        digest = _sha256_bytes(db_bytes)
        files_manifest: list[dict] = []
        plain_zip = tmp / "payload.zip"
        with zipfile.ZipFile(plain_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("keyra_v3.db", db_bytes)
            for path, arcname in _collect_files(config.get_data_root()):
                info = zipfile.ZipInfo(arcname, date_time=datetime.now().timetuple()[:6])
                info.compress_type = zipfile.ZIP_STORED
                info.external_attr = 0o600 << 16
                hasher = hashlib.sha256()
                size = 0
                with path.open("rb") as fin, zf.open(info, "w") as fout:
                    while True:
                        block = fin.read(_CHUNK)
                        if not block:
                            break
                        hasher.update(block)
                        fout.write(block)
                        size += len(block)
                files_manifest.append({"path": arcname, "sha256": hasher.hexdigest(), "size_bytes": size})

        manifest = {
            "filename": filename,
            "format": 2,
            "encrypted": key is not None,
            "schema_version": SCHEMA_VERSION,
            "sha256": digest,
            "size_bytes": len(db_bytes),
            "created_at": time.time(),
            "file_count": len(files_manifest),
            "files": files_manifest,
        }
        with zipfile.ZipFile(plain_zip, "a", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("manifest.json", json.dumps(manifest, indent=2))

        if key is not None:
            _encrypt_stream(plain_zip, target_zip, key)
        else:
            shutil.move(str(plain_zip), str(target_zip))

    with session(write=True) as con:
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="backup_created",
            resource_type="backup",
            resource_id=filename,
            detail_redacted=f"sha256={digest[:16]} encrypted={key is not None} files={len(files_manifest)}",
            ip=ip,
        )
    event_bus.publish("security_event", {"kind": "backup_created", "filename": filename})
    public = {key_name: value for key_name, value in manifest.items() if key_name != "files"}
    return {**public, "zip_size_bytes": target_zip.stat().st_size}


def list_backups() -> list[dict]:
    bdir = _backups_dir()
    items: list[dict] = []
    for p in sorted(bdir.glob("*.zip"), key=lambda x: x.stat().st_mtime, reverse=True):
        stat = p.stat()
        items.append({"filename": p.name, "zip_size_bytes": stat.st_size, "created_at": stat.st_mtime})
    return items


def _archive_path(filename: str) -> Path:
    if not _SAFE_BACKUP_NAME.fullmatch(filename or ""):
        raise AppError(422, "Invalid backup filename.", "INVALID_FILENAME")
    bdir = _backups_dir()
    candidate = (bdir / filename).resolve()
    if candidate.parent != bdir or not candidate.is_file():
        raise AppError(404, "Backup file not found.", "NOT_FOUND")
    return candidate


def materialize_archive(filename: str, dest_dir: Path) -> Path:
    """Decrypt (if needed) a backup into ``dest_dir/payload.zip`` and return it."""
    archive = _archive_path(filename)
    out = Path(dest_dir) / "payload.zip"
    if _is_encrypted(archive):
        key = _load_backup_key(create_if_missing=False)
        if key is None:
            raise AppError(422, "Backup is encrypted but backup encryption is disabled.", "ENCRYPTION_DISABLED")
        _decrypt_stream(archive, out, key)
    else:
        shutil.copyfile(archive, out)
    return out


def verify_backup(filename: str, *, deep: bool = True) -> dict:
    candidate = _archive_path(filename)
    encrypted = _is_encrypted(candidate)

    try:
        with tempfile.TemporaryDirectory() as tmp_dir:
            zip_path = materialize_archive(filename, Path(tmp_dir))
            with zipfile.ZipFile(zip_path, "r") as zf:
                manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
                db_bytes = zf.read("keyra_v3.db")
                bad_files: list[dict] = []
                checked = 0
                if deep:
                    for entry in manifest.get("files") or []:
                        arcname = str(entry.get("path") or "")
                        if not arcname or arcname.startswith("/") or ".." in Path(arcname).parts:
                            bad_files.append({"path": arcname, "reason": "unsafe_path"})
                            continue
                        try:
                            blob = zf.read(arcname)
                        except KeyError:
                            bad_files.append({"path": arcname, "reason": "missing"})
                            continue
                        checked += 1
                        if _sha256_bytes(blob) != str(entry.get("sha256", "")):
                            bad_files.append({"path": arcname, "reason": "hash_mismatch"})
    except AppError as exc:
        return {"filename": filename, "valid": False, "encrypted": encrypted, "error": exc.message}
    except Exception:
        return {"filename": filename, "valid": False, "encrypted": encrypted, "error": "Corrupt backup archive or missing manifest."}

    actual = _sha256_bytes(db_bytes)
    expected = str(manifest.get("sha256", ""))
    db_ok = bool(expected and actual == expected)
    return {
        "filename": filename,
        "valid": db_ok and not bad_files,
        "encrypted": encrypted,
        "expected_sha256": expected,
        "actual_sha256": actual,
        "schema_version": manifest.get("schema_version"),
        "file_count": int(manifest.get("file_count") or 0),
        "files_verified": checked,
        "bad_files": bad_files,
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
