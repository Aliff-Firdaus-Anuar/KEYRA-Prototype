# KEYRA V3 — Production Rollout & Management Handoff Guide

## 1. Executive Summary & ROI Gate (Glenmarie Properties)

**KEYRA V3** is an on-premise Property Operating System built for Glenmarie Properties with zero per-token cloud inference spend and strict Malaysian PDPA isolation:

- **RM 0 Cloud AI Rent:** SOP retrieval (`ChromaDB` / `SQLite FTS5` + local `Ollama Qwen2.5 / Gemma4 + bge-m3`) executes on company hardware; sensitive tenant ICs, escrow balances, and lease PDFs never leave your local network.
- **Deterministic Ledgers + HITL Sign-Off:** Every rent figure, arrears aging bucket, deposit balance, and approval state comes directly from parameterized SQLite queries. Destructive operations, financial overrides, and War Room engineering plans require explicit officer approval + step-up re-authentication.
- **6-Role Department Isolation + Audit Trail:** Server-side RBAC boundaries enforce access across `super_admin`, `pmo_manager`, `leasing_officer`, `maintenance_tech`, `finance_officer`, and `front_desk`, backed by PBKDF2-SHA256 sessions, `HttpOnly`/`SameSite` cookies, CSRF tokens, strict CSP (`script-src 'self'`), and redacted immutable audit logs.
- **Disaster Recovery Ready:** Online SQLite backups run every 1 hour with SHA-256 verification and Grandfather-Father-Son (24 hourly / 7 daily / 4 weekly) retention.

---

## 2. Production Mode Architecture (`KEYRA_MODE=production`)

Unlike `KEYRA_MODE=demo`, setting `KEYRA_MODE=production` completely suppresses `seed_demo.py`:
- **Zero synthetic buildings, zero dummy tenants, zero sample SOP templates.**
- **Quick Demo Role Fill drawer hidden** automatically on `/login`.
- **Topbar status badge** switches to `Production Node · RM 0 Cloud`.
- **`Strict-Transport-Security`** header automatically enabled when running in `production` or behind HTTPS.
- **`bootstrap_production.py`** enforces a strong initial Super Admin password (`>= 12` characters and never `Glenmarie#2026`).

---

## 3. IT Go-Live Checklist (Step-by-Step)

### Step 1: Prepare Host & Production Environment
1. Build frontend assets once per release:
   ```powershell
   cd "D:\KEYRA V3\frontend"
   npm run build
   ```
2. Copy `.env.example` to `.env` in `D:\KEYRA V3\.env` (never commit `.env`):
   - Set `KEYRA_MODE=production`
   - Set `KEYRA_DATA_DIR=D:\GlenmarieV3ProdData` (outside the Git repository)
   - Set `KEYRA_ALLOWED_DOMAIN=glenmarieproperties.com`

### Step 2: Initialize Clean Production Database & Super Admin
Run the one-time idempotent bootstrapper with a strong unique password:
```powershell
cd "D:\KEYRA V3\backend"
python app/tools/bootstrap_production.py --email admin@glenmarieproperties.com --name "Glenmarie Super Admin" --password "<Strong-Unique-Password-12+Chars>"
```
This initializes empty default department workspaces (`Finance`, `HR`, `Commercial Sales`, `IT`, `Project`, `Property Operations`) and creates your single active `super_admin` account.

### Step 3: Onboard Real Glenmarie Portfolio & SOPs
1. Sign in as Super Admin at `/login`.
2. Import real Glenmarie units, leases, and opening rent rolls via `/properties` or `/finance` Excel Rent-Roll Importer.
3. Upload official Glenmarie SOP handbooks (`.pdf`, `.docx`, `.xlsx`, `.md`) into `/vault` (automatically converted to clean Markdown and indexed by department & access tier).
4. Optional: Configure Microsoft 365 Entra ID SSO (`docs/MICROSOFT_365_SETUP.md`) and Admin Telegram notifications.

### Step 4: Configure HTTPS Reverse Proxy (`keyra.glenmarieproperties.com`)
- **Option A (Caddy — recommended for automatic TLS):** Use `deploy/Caddyfile` (pre-configured with `flush_interval -1` for live SSE `/api/events/stream`).
- **Option B (Nginx):** Use `deploy/nginx-keyra.conf` with your corporate TLS certificate paths and SSE unbuffered proxy rules.

### Step 5: Register Windows Task Scheduler Automation
Unsigned persistence `.ps1` installer scripts are intentionally omitted so corporate EDR/Windows Defender tools do not flag false positives. Run these audited commands directly in an **elevated PowerShell (Run as Administrator)** session (see also `deploy/README.md`):

```powershell
$RepoRoot = "D:\KEYRA V3"

# 1. Auto-start KEYRA V3 on server boot under KEYRA_MODE=production
$SrvAction = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$RepoRoot\deploy\run_keyra_production.ps1`"" -WorkingDirectory $RepoRoot
Register-ScheduledTask -TaskName "KEYRA-V3-Server" -Action $SrvAction -Trigger (New-ScheduledTaskTrigger -AtStartup) -User "SYSTEM" -RunLevel Highest -Force

# 2. Run OS-level hourly online SQLite backups + SHA-256 verification + GFS pruning
$PyExe = (Get-Command python).Source
$BkpAction = New-ScheduledTaskAction -Execute $PyExe -Argument "`"$RepoRoot\backend\app\tools\hourly_backup.py`"" -WorkingDirectory $RepoRoot
Register-ScheduledTask -TaskName "KEYRA-V3-Hourly-Backup" -Action $BkpAction -Trigger (New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) -RepetitionInterval (New-TimeSpan -Hours 1)) -User "SYSTEM" -RunLevel Highest -Force
```

---

## 4. Backup & Monthly Bare-Metal Restore Drill

Run anytime without stopping the app:
```powershell
cd "D:\KEYRA V3\backend"
python app/tools/hourly_backup.py
python app/tools/hourly_backup.py --verify-only
```

During a monthly DR test (after stopping Uvicorn):
```powershell
cd "D:\KEYRA V3\backend"
python app/tools/restore_data.py --latest
```
`restore_data.py` verifies the archive's SHA-256 checksum first, creates a safety snapshot of the current database, cleans stale `-wal`/`-shm` sidecars, replaces `keyra_v3.db` atomically, and confirms `PRAGMA integrity_check == "ok"`.
