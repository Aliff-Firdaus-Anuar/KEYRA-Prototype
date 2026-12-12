# KEYRA V3 — Production Deployment & Operations Pack

This directory contains production infrastructure templates and runbooks for hosting **KEYRA V3** (`https://keyra.glenmarieproperties.com`) on Glenmarie hardware.

## Included Files

- **`Caddyfile`** — Recommended HTTPS reverse proxy with automatic TLS, 50 MB upload cap, and unbuffered Server-Sent Events (`flush_interval -1`) for `/api/events/stream`.
- **`nginx-keyra.conf`** — Alternative Nginx TLS vhost config for Ubuntu/Windows Nginx with `proxy_buffering off` on `/api/events/stream` and `X-Forwarded-For` overwritten so clients cannot spoof their rate-limit bucket.
- **`run_keyra_production.ps1`** — PowerShell 5.1 production supervisor loop that loads `.env` silently, forces `KEYRA_MODE=production` and `KEYRA_AUTO_SEED=0`, binds Uvicorn to `127.0.0.1:8030`, and writes supervisor logs to `<KEYRA_DATA_DIR>\logs\server.log`.

---

## Preflight Before Exposing the Host

```powershell
cd "D:\KEYRA V3"
python backend/app/tools/preflight_deploy.py
```

Exit `0` = ready, `2` = ready with warnings, `1` = blocked. It checks `.env`/mode/seeding, admin password strength, data-dir location and free space, SQLite integrity + WAL, frontend build freshness, local Ollama models, backup freshness and encryption, tracked-file secret scan, git secret hygiene, and TLS certificate paths — and never prints a secret.

The backend loads `.env` itself at startup, so the same file drives both the
preflight and the server. Keep every secret there: bootstrap password, backup
key, Ollama endpoints, and the external-notification flag.

Then probe the running service:

```powershell
curl.exe -s http://127.0.0.1:8030/api/health/ready     # 200 ready / 503 degraded
```

---

## Staff Password Reset & Lockout Recovery

When someone is locked out (or a super admin forgets the password), reset it from the server console — no database editing, no downtime:

```powershell
cd "D:\KEYRA V3\backend"
python app/tools/set_password.py --list
python app/tools/set_password.py --email pmo@glenmarieproperties.com
```

The password is read from a hidden prompt. The tool clears failed-login counters and lockouts, writes a content-free `operator_password_reset` audit entry, and leaves the current browser session alive so a step-up re-auth can be completed. Add `--revoke-sessions` to sign that user out everywhere.

Shipped demo defaults and anything under 12 characters are refused unless you pass `--allow-weak` — that flag is for throw-away demo machines only. `preflight_deploy.py` blocks those passwords in production.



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

---

## Application Log

The app writes one JSON object per line to
`<KEYRA_DATA_DIR>\logs\app.jsonl`, rotated at 5 MB with 5 files kept.

```powershell
Get-Content "D:\GlenmarieV3Data\logs\app.jsonl" -Tail 40
Get-Content "D:\GlenmarieV3Data\logs\app.jsonl" | Select-String '"level": "error"'
```

- `KEYRA_LOG_LEVEL` (default `INFO`) controls verbosity.
- `KEYRA_LOG_DIR` moves the log; it defaults to `<data root>\logs`.
- `KEYRA_DISABLE_APP_LOG=1` turns it off entirely — do not do that in production.
- Preflight fails if the log cannot be written, and `/api/health/ready` reports
  `"logging": "ok" | "degraded"`.

The log records route templates, status, duration, actor id/role and failure
type. It never records bodies, query strings, prompts, documents or PII. Rotate
your monitoring around these events: `unhandled_exception`,
`readiness_degraded`, and `"status": 429` on `/api/auth/login`.
