"""Hourly online SQLite backup, GFS retention, and SHA-256 verification CLI."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import config
from services import backup_service


def run_hourly_backup(*, verify_only: bool = False) -> dict:
    """Create a verified online SQLite backup with GFS retention, or verify the latest snapshot."""
    config.ensure_storage()
    if verify_only:
        backups = backup_service.list_backups()
        if not backups:
            return {"ok": False, "error": "No backup snapshots found."}
        verification = backup_service.verify_backup(backups[0]["filename"])
        return {
            "ok": bool(verification.get("valid")),
            "verify_only": True,
            "verification": verification,
        }

    created = backup_service.create_backup(
        actor={"id": None, "email": "scheduler@keyra.local"},
        ip="127.0.0.1",
    )
    retention = backup_service.apply_gfs_retention(keep_hourly=24, keep_daily=7, keep_weekly=4)
    verification = backup_service.verify_backup(created["filename"])
    return {
        "ok": bool(verification.get("valid")),
        "verify_only": False,
        "created": created,
        "retention": retention,
        "verification": verification,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="KEYRA V3 Hourly Backup & Verification Tool.")
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Verify SHA-256 integrity of the latest backup snapshot without creating a new archive.",
    )
    args = parser.parse_args()
    result = run_hourly_backup(verify_only=args.verify_only)
    print(json.dumps(result, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
