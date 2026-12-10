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
1. Install Python dependencies from the pinned manifest (includes the PDF/DOCX/PPTX/image parsers the Vault ingestion pipeline imports at startup):
   ```powershell
   cd "D:\KEYRA V3\backend"
   python -m pip install -r requirements.txt
   ```
2. Build frontend assets once per release:
   ```powershell
   cd "D:\KEYRA V3\frontend"
   npm run build
   ```
3. Copy `.env.example` to `.env` in `D:\KEYRA V3\.env` (never commit `.env`):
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
4. Optional: Configure Admin Telegram notifications. Authentication is local password-based only — there is no Microsoft 365/Outlook sync.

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

## 3.1 Automated Go-Live Preflight (run this last, on the real server)

Before you point DNS at the host, run the single-command preflight. It validates the actual machine, not the repository:

```powershell
cd "D:\KEYRA V3"
python backend/app/tools/preflight_deploy.py
# machine-readable variant for scripted release gates:
python backend/app/tools/preflight_deploy.py --json
```

| Exit | Meaning |
| :---: | :--- |
| `0` | Every check passed — safe to expose behind Caddy/Nginx. |
| `2` | No blockers, but review each `[warn]` row (e.g. stale frontend bundle, no restore point yet). |
| `1` | Blocking problem. Fix every `[FAIL]` row and re-run; do not go live. |

What it verifies, without ever printing secrets:
- `.env` present, `KEYRA_MODE=production`, `KEYRA_AUTO_SEED=0`, and a non-default bootstrap admin password.
- `KEYRA_DATA_DIR` is absolute, writable, **outside the Git repository**, with at least 20 GB free.
- `PRAGMA integrity_check == "ok"` and `journal_mode == wal` on the live `keyra_v3.db`.
- `frontend/dist/index.html` exists **and is newer than every `frontend/src` file** (catches the classic "shipped yesterday's UI" bug).
- Local Ollama is reachable and both `KEYRA_CHAT_MODEL` and `KEYRA_EMBED_MODEL` are pulled.
- Hourly backup scheduler enabled and the newest backup archive is under 26 hours old.
- `.env` is not tracked by git, and TLS certificate paths exist if the Nginx vhost is in use.

Then optionally raise the bar for the service itself: set `KEYRA_STRICT_STARTUP=1` in `.env` so Uvicorn **refuses to boot** if the data directory is unwritable, the database is corrupt, or Ollama is unreachable. Leave it `0` on developer laptops.

---

## 3.2 Post-Cutover Smoke Test (2 minutes)

```powershell
# 1. Liveness
curl.exe -s http://127.0.0.1:8030/api/health
# 2. Readiness (db + storage; ollama: online|offline)
curl.exe -s http://127.0.0.1:8030/api/health/ready
# 3. Through the proxy over TLS
curl.exe -s https://keyra.glenmarieproperties.com/api/health/ready
```

`/api/health/ready` returns **HTTP 200** with `{"status":"ready","db":"ok","data_dir":"ok"}` when healthy, and **HTTP 503** with `{"status":"degraded"}` when the data directory is unwritable or the database fails `integrity_check`. Wire it into your uptime monitor; it is content-free and requires no authentication.

---

## 3.3 Policy Corpus Readiness (do this before you promise anyone an answer)

Measured on the reference host with `bge-m3` on CPU: **281 chunks ≈ 41 seconds**, i.e. roughly **7 chunks/second**. A 2,000-file policy pack of ~30–50 KB documents is 60,000–100,000 chunks, so plan **3–5 hours of background embedding**. That is fine overnight, but it is not a "click and wait" operation.

Three numbers decide whether the corpus is trustworthy:

| Number | Where it comes from | What to do |
| :--- | :--- | :--- |
| `failed_files` | `/api/documents/ingestion-jobs/{id}` | Almost always image-only/scanned PDFs (no text layer). Export digital copies or plan a local OCR pass. |
| `summary.unembedded_chunks` | Same endpoint | Chunks stored without vectors (Ollama was down or a batch failed). Retrieval still works via FTS5 keywords, but hybrid quality drops — re-run `/api/training/reindex` once Ollama is healthy. |
| Mastery % | Training Studio → Policy Learning Studio | Ask the self-test to retrieve each distilled clause. Below ~80% means the policy text is too sparse or fragmented to cite reliably. |

**No OCR exists in the codebase.** A scanned PDF is rejected with `EMPTY_DOCUMENT` and counted as failed — never silently indexed — so an empty knowledge area is visible in the job report rather than hidden behind a confident wrong answer.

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
