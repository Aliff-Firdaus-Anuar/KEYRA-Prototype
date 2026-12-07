# KEYRA V3 — Production Deployment & Operations Pack

This directory contains production infrastructure templates and runbooks for hosting **KEYRA V3** (`https://keyra.glenmarieproperties.com`) on Glenmarie hardware.

## Included Files

- **`Caddyfile`** — Recommended HTTPS reverse proxy with automatic TLS, 50 MB upload cap, and unbuffered Server-Sent Events (`flush_interval -1`) for `/api/events/stream`.
- **`nginx-keyra.conf`** — Alternative Nginx TLS vhost config for Ubuntu/Windows Nginx with `proxy_buffering off` on `/api/events/stream`.
- **`run_keyra_production.ps1`** — PowerShell 5.1 production supervisor loop that loads `.env` silently, forces `KEYRA_MODE=production` and `KEYRA_AUTO_SEED=0`, binds Uvicorn to `127.0.0.1:8030`, and writes supervisor logs to `<KEYRA_DATA_DIR>\logs\server.log`.

---

## Windows Task Scheduler Automation (Admin Runbook)

Unsigned standalone `.ps1` Task Scheduler installer scripts are intentionally omitted from Git to avoid corporate EDR/Windows Defender false positives. Run these audited `Register-ScheduledTask` commands directly in an **elevated PowerShell (Run as Administrator)** session:

### 1. Register Auto-Start Production Server (`KEYRA-V3-Server`)

```powershell
$RepoRoot = "D:\KEYRA V3"
$Action = New-ScheduledTaskAction `
  -Execute "powershell.exe" `
  -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$RepoRoot\deploy\run_keyra_production.ps1`"" `
  -WorkingDirectory $RepoRoot
$Trigger = New-ScheduledTaskTrigger -AtStartup
Register-ScheduledTask -TaskName "KEYRA-V3-Server" -Action $Action -Trigger $Trigger -User "SYSTEM" -RunLevel Highest -Force
```

To remove later:
```powershell
Unregister-ScheduledTask -TaskName "KEYRA-V3-Server" -Confirm:$false
```

### 2. Register 1-Hour Online SQLite Backup (`KEYRA-V3-Hourly-Backup`)

```powershell
$RepoRoot = "D:\KEYRA V3"
$PythonExe = (Get-Command python).Source
$Action = New-ScheduledTaskAction `
  -Execute $PythonExe `
  -Argument "`"$RepoRoot\backend\app\tools\hourly_backup.py`"" `
  -WorkingDirectory $RepoRoot
$Trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) -RepetitionInterval (New-TimeSpan -Hours 1)
Register-ScheduledTask -TaskName "KEYRA-V3-Hourly-Backup" -Action $Action -Trigger $Trigger -User "SYSTEM" -RunLevel Highest -Force
```

To remove later:
```powershell
Unregister-ScheduledTask -TaskName "KEYRA-V3-Hourly-Backup" -Confirm:$false
```
