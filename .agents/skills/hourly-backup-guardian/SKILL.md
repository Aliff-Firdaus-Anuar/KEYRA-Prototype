---
name: hourly-backup-guardian
description: >-
  KEYRA Hourly Backup & Disaster Recovery Guardian skill. Use when configuring, triggering,
  verifying, scheduling (every 1 hour), or restoring KEYRA's online SQLite, SOP documents,
  and RAG search index backups with SHA-256 verification and GFS retention.
---

# KEYRA Hourly Backup Guardian Skill

Protects `GlenmarieAIData` (SQLite database, uploaded SOP documents across all access levels, and `search_index/index.json`) with **automatic 1-hour snapshots**, **SHA-256 integrity checks**, and **Grandfather-Father-Son (GFS) retention**.

## 1. Built-In Hourly Scheduler (Active Whenever KEYRA Runs)
- Configured in [settings.json](../../../app/config/settings.json) under `"backup"`:
  - `"auto_every_hours": 1` — triggers automatically every 1 hour.
  - `"keep_hourly": 24` — retains the last 24 hourly recovery points.
  - `"keep_daily": 7` — retains the last 7 daily recovery points.
  - `"keep_weekly": 4` — retains the last 4 weekly recovery points.
- Managed by [backup.py](../../../app/services/backup.py) (`start_scheduler`, `create_backup`, `apply_retention`, `verify_backup`).
- Also controllable live from **Admin Console → Backups & data** (`/admin#data`).

## 2. Run an Instant Verified Backup or Integrity Check
Run anytime (safe while KEYRA is live — uses SQLite's online `src.backup(dst)` API):
```powershell
# Create a new hourly backup + verify every SHA-256 checksum immediately
python app/tools/hourly_backup.py

# Verify the newest existing backup without writing a new one
python app/tools/hourly_backup.py --verify-only
```

## 3. Windows Task Scheduler (Runs Every 1 Hour Even When KEYRA Is Closed)
Register the OS-level hourly backup task:
```powershell
powershell -ExecutionPolicy Bypass -File deploy/install_hourly_backup_task.ps1
```
To remove it later:
```powershell
powershell -ExecutionPolicy Bypass -File deploy/install_hourly_backup_task.ps1 -Uninstall
```

## 4. Bare-Metal Restore Runbook
1. Stop KEYRA (`python app/app.py`).
2. Run `python app/tools/restore_data.py` (verifies SHA-256 checksums, creates a `before-restore` safety backup first, cleans `-wal`/`-shm`, and restores atomically).
3. Restart KEYRA (`START_KEYRA.bat`).
