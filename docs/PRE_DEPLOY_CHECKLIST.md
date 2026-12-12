# KEYRA V3 Pre-Deploy Checklist

> Use this checklist on the real server, not on a developer laptop. A single
> **P0 FAIL** means **no-go**. Record the evidence (command output, screenshot,
> ticket) against every row and attach it to the release ticket.

| Field | Value |
| --- | --- |
| Release commit | `________________` |
| Environment | `staging / production` |
| Data directory | `________________` |
| Checklist owner | `________________` |
| Date | `________________` |
| Go / No-Go | `GO / NO-GO` |

---

## 1. Rules

- Test against a **copy** of production data, never the live database.
- Never paste `.env`, passwords, tokens or tenant PII into a ticket.
- Every P0 row needs evidence, not a verbal "done".
- If a row is not applicable, mark `N/A` and write why.
- Do not deploy with demo data, demo accounts or demo passwords.

---

## 2. Release Identity

```powershell
cd "D:\KEYRA V3"
git rev-parse HEAD
git status --short
git log --oneline -1
```

Pass condition:

- The commit hash matches the approved release.
- `git status --short` is empty.
- `.env` is **not** tracked by Git.

---

## 3. P0 Gate — Must Be Green Before Go-Live

| # | Gate | Evidence | Pass condition | Status |
| --- | --- | --- | --- | --- |
| P0-01 | Production configuration | Preflight output | `KEYRA_MODE=production`, `KEYRA_AUTO_SEED=0`, data dir outside repo | ☐ |
| P0-02 | Admin password | Preflight output | 14+ characters, not a shipped default | ☐ |
| P0-03 | Database integrity | `/api/health/ready` | `200`, `db=ok`, `data_dir=ok` | ☐ |
| P0-04 | Frontend bundle | Preflight output | `frontend/dist` newer than all `frontend/src` files | ☐ |
| P0-05 | Automated tests | `pytest` output | 0 failures, 0 errors | ☐ |
| P0-06 | Type check + build | `tsc`, `npm run build` | Both pass | ☐ |
| P0-07 | Security audit | Pentest output | Overall pass, no critical finding | ☐ |
| P0-08 | AI models | Preflight output | Chat, vision and embedding models pulled locally | ☐ |
| P0-09 | Backup + restore | Backup output + restore log | New verified backup, restore drill passed | ☐ |
| P0-10 | File backup coverage | Backup output | `vault/`, `avatars/`, `voices/` included and encrypted | ☐ |
| P0-11 | TLS reverse proxy | Browser + curl | HTTPS works, HTTP redirects, SSE works | ☐ |
| P0-12 | Network exposure | Port scan | Only 80/443 exposed, 8030 bound to loopback | ☐ |
| P0-13 | RBAC + step-up | QA evidence | Role matrix and step-up checks pass | ☐ |
| P0-14 | Demo data removed | Admin console | No demo tenants, users, SOPs or passwords | ☐ |
| P0-15 | Scheduled tasks | Task Scheduler | Server auto-start and hourly backup registered | ☐ |
| P0-16 | Reboot test | Reboot log | App, Ollama and scheduler return after reboot | ☐ |
| P0-17 | Monitoring + alerts | Screenshot + `logs\app.jsonl` | Uptime check, disk/backup alert, and an app-log owner | ☐ |
| P0-18 | Rollback plan | Runbook | Previous release + DB restore tested on staging | ☐ |

---

## 4. Detailed Checks

### 4.1 Configuration and Secrets

Run:

```powershell
cd "D:\KEYRA V3"
python backend/app/tools/preflight_deploy.py
python backend/app/tools/preflight_deploy.py --json
```

Required:

- `.env` exists at the repo root and is git-ignored. The backend loads it
  automatically at startup (`config.py`), so every secret stays in one file and
  never appears in source code or the browser bundle.
- `KEYRA_MODE=production`.
- `KEYRA_AUTO_SEED=0`.
- `KEYRA_DATA_DIR` is absolute and outside `D:\KEYRA V3`.
- `KEYRA_BOOTSTRAP_ADMIN_PASSWORD` is unique, 14+ characters, and stored in a
  password manager.
- `KEYRA_ALLOWED_DOMAIN=glenmarieproperties.com`.
- `KEYRA_BACKUP_SCHEDULER=1`.
- `KEYRA_STRICT_STARTUP=1` after the host has passed its first clean boot.
- No shipped password remains: `Admin@12345`, `PAC#2026`, `Test@12345`.

Preflight exit codes:

- `0` — ready.
- `2` — ready with warnings; review every warning.
- `1` — blocked; fix every FAIL and re-run.

### 4.2 Demo Cleanup and Real Data

- Sign in as Admin and confirm there are no demo tenants, leases, invoices,
  work orders or SOPs.
- Confirm no `_DUMMY` documents exist in the Vault.
- Confirm the QA account (`test@`) is absent or disabled in production.
- Confirm `sample_data/` is absent from the repository.
- Import the real rent roll and reconcile against the source file:
  property count, unit count, monthly rent roll, deposit held, arrears.
- Upload real SOPs and confirm the ingestion job reports `failed_files=0`
  (or explain each failure).
- Confirm every staff account has the correct role and department.

### 4.3 Quality Gates

```powershell
cd "D:\KEYRA V3\backend"
$env:KEYRA_DISABLE_OLLAMA="1"
$env:KEYRA_DISABLE_WHISPER="1"
python -m pytest -q

cd "D:\KEYRA V3\frontend"
npx tsc --noEmit
npm run build
```

Expected:

- `pytest` reports 0 failed.
- `tsc` reports no errors.
- `npm run build` succeeds and updates `dist/`.

### 4.4 Security Gate

```powershell
cd "D:\KEYRA V3\backend"
python app/tools/run_pentest_audit.py
python app/tools/run_pentest_audit.py --json
```

Also verify manually:

- Unauthenticated API calls return `401`.
- A non-admin cannot upload, delete, import, or open confidential files.
- A user cannot read another user's Copilot conversation by changing the ID.
- A maintenance user cannot read finance invoices or reveal tenant PII.
- CSRF is enforced on mutations.
- Rate limiting rejects repeated failed logins and uploads.
- Prompt injection is blocked and audited.
- `admin_confidential` files require a fresh password every time.
- Excel exports are formula-safe.
- Logs contain no prompts, document text, NRIC, bank accounts or transcripts.

### 4.5 AI Runtime

```powershell
curl.exe -s http://127.0.0.1:11434/api/tags
```

Required:

- Ollama is installed as a service or scheduled task and starts at boot.
- `KEYRA_CHAT_MODEL`, `KEYRA_VISION_MODEL` and `KEYRA_EMBED_MODEL` are pulled.
- `KEYRA_STRICT_STARTUP=1` fails closed if Ollama or the database is broken.
- Copilot still answers in Offline Mode when Ollama is stopped.
- No external LLM endpoint is configured or reachable.
- The embedding backlog is planned: large corpora can take hours.

### 4.6 Backup and Disaster Recovery

```powershell
cd "D:\KEYRA V3\backend"
python app/tools/hourly_backup.py
python app/tools/hourly_backup.py --verify-only
python app/tools/restore_data.py --latest
```

Required:

- A new backup archive is created and SHA-256 verification passes.
- The archive is copied off the server (NAS, Veeam, or off-host share).
- A restore drill has been performed on a separate machine.
- RPO and RTO are agreed with management.

Archives are now **AES-256-GCM encrypted** and include the database plus
`vault/`, `avatars/` and `voices/`, with a per-file SHA-256 manifest. Keep the
key separate from the archive:

- Auto-generated at `<KEYRA_DATA_DIR>/.backup.key` on first backup, or
- Supplied as `KEYRA_BACKUP_KEY` (64 hex chars) from a password manager.

Record the key location in the DR runbook. A restore without the key is
impossible, and that is the point.

Also store a copy of `<KEYRA_DATA_DIR>/.pii.key` in the DR safe. It is
deliberately **not** inside the archive: without it, every restored NRIC and
bank-account column stays encrypted and unreadable.

Restore verifies every file hash before writing and refuses a tampered archive.

### 4.7 TLS and Reverse Proxy

- DNS points to the server.
- Caddy or Nginx terminates TLS with a valid certificate.
- HTTP redirects to HTTPS.
- `/api/events/stream` is unbuffered and stays open.
- The bulk upload path allows 512 MB; normal requests stay at the smaller cap.
- `X-Forwarded-For` is overwritten by the proxy, never trusted from the client.
- Uvicorn binds `127.0.0.1:8030`; port 8030 is blocked from the LAN.
- HSTS, CSP, `X-Content-Type-Options` and frame protections are present.
- Cookies are `HttpOnly`, `SameSite=Lax` or stricter, and `Secure` over HTTPS.

### 4.8 Identity and Access

- Decide and document the sign-in model. The current supported path is local
  password authentication; Microsoft 365 SSO is optional and must be tested
  separately if enabled.
- At least two Super Admin accounts exist; neither is shared.
- Admin accounts use a password manager and are not used for daily staff work.
- Step-up re-authentication is tested for confidential files, property/unit
  deletion, admin appointment and password reset.
- Disabling an account revokes its sessions.
- The public tenant portal remains unauthenticated by design and is rate-limited.

### 4.9 Scheduled Tasks and Reboot

Register the tasks from `deploy/README.md` in an elevated PowerShell.

```powershell
Get-ScheduledTask -TaskName "KEYRA-V3-Server"
Get-ScheduledTask -TaskName "KEYRA-V3-Hourly-Backup"
```

Required:

- Both tasks exist and are enabled.
- Reboot the host; confirm the app, Ollama and backup task return without a
  human login.
- Confirm the first post-reboot backup is under 26 hours old.
- Confirm log files rotate and do not fill the disk.

### 4.10 Monitoring and Alerts

- `/api/health` and `/api/health/ready` are monitored every minute.
  `ready` now also reports `logging`, so a broken log is a visible failure.
- Disk free space is monitored; upload paths refuse writes under the configured
  floor.
- A failed backup or stale backup raises an alert.
- Ollama down raises an alert or is visible in Security & AI Ops.
- One named owner receives the alerts, with a backup owner.

#### Application log

KEYRA writes one JSON object per line to
`<KEYRA_DATA_DIR>\logs\app.jsonl` (5 MB, 5 files kept). Inspect it with:

```powershell
cd "D:\GlenmarieV3Data\logs"
Get-Content app.jsonl -Tail 40
# Failures only
Get-Content app.jsonl | Select-String '"level": "error"'
# Rate-limit pressure on sign-in
Get-Content app.jsonl | Select-String '"route": "/api/auth/login", "status": 429'
# Degraded readiness
Get-Content app.jsonl | Select-String 'readiness_degraded'
```

Required:

- The log file grows while staff use the system.
- `app_start` appears after every restart, with the correct `mode`.
- No request body, query string, prompt, document text or PII appears in it.
- A named person checks it weekly, and daily for the first month.

### 4.11 Rollback

Before cutover, record:

- Previous release commit.
- Latest verified database backup.
- Latest verified file backup.
- Exact restore commands.
- Who can approve a rollback.
- Maintenance window and communication template.

Rollback test:

1. Stop the app.
2. Restore the previous database and files.
3. Start the previous release.
4. Sign in, open Unit 360 and the Vault, and confirm data is intact.

---

## 5. P1 — Fix Shortly After Go-Live

| Area | Gap | Action |
| --- | --- | --- |
| OCR | Scanned PDFs fail with `EMPTY_DOCUMENT` | Add local OCR or require digital copies |
| SSO | Local passwords only | Decide if Entra ID is required; test before enabling |
| Scale | Demo data is small | Load 1,000+ units and 2,000+ documents in staging |
| Integrations | No accounting, payment, email or WhatsApp integration | Plan API or file-based integration |
| Delegation | Uploads are Super Admin only | Add a document-controller role or approval workflow |
| Mobile | Responsive web only | Test on the staff device mix; plan a PWA if needed |
| Training | Staff may not adopt | Run role-based training and publish quick cards |
| PDPA | Policy exists, but review is needed | Get legal/DPO sign-off on retention and masking |

---

## 6. Known Decisions to Record

| Decision | Options | Chosen | Owner |
| --- | --- | --- | --- |
| Sign-in | Local password / Entra SSO | `________` | `________` |
| File backup | Extend backup service / VSS / robocopy | `________` | `________` |
| OCR | Add OCR / digital-only policy | `________` | `________` |
| Upload delegation | Admin-only / document controller | `________` | `________` |
| Hosting | On-prem / private cloud | `________` | `________` |
| RPO / RTO | `________` / `________` | `________` | `________` |

---

## 7. Go / No-Go Sign-Off

| Role | Name | Decision | Date |
| --- | --- | --- | --- |
| Product owner | `________` | `GO / NO-GO` | `________` |
| IT / infrastructure | `________` | `GO / NO-GO` | `________` |
| Security / PDPA | `________` | `GO / NO-GO` | `________` |
| Operations lead | `________` | `GO / NO-GO` | `________` |

Go-live is approved only when every P0 row is `PASS` or a written, signed
exception exists.
