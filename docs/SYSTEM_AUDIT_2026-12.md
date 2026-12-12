# KEYRA V3 — Deep System Audit (December 2026)

> Evidence-based audit of weaknesses, flaws and holes. Every finding has a
> file reference or command output so it can be verified, not taken on trust.
> Read with [`PRE_DEPLOY_CHECKLIST.md`](PRE_DEPLOY_CHECKLIST.md) and
> [`ADOPTION_PLAN.md`](ADOPTION_PLAN.md).

| Field | Value |
| --- | --- |
| Audit date | 12 December 2026 |
| Build | `3e300d7` |
| Scope | Backend, frontend, AI, security, operations, deployment |
| Method | Preflight, 9-point pentest, manual code audit, dependency review |
| Auditor | OpenCode agent |

---

## 1. What Was Actually Run

```powershell
python backend/app/tools/preflight_deploy.py     # BLOCKED: 4 failures
python app/tools/run_pentest_audit.py            # PASS: 9/9 checks
Select-String -Path backend/app/**/*.py ...      # manual code audit
```

The automated security suite is genuinely clean. The weaknesses below are the
things that suite **does not test**: resilience, backup integrity, dependency
drift, operations, adoption.

---

## 2. Honest Scorecard

| Domain | Score | Summary |
| --- | :---: | --- |
| Application security | 9/10 | Strong. RBAC, CSRF, anti-IDOR, parameterized SQL, headers, rate limits all pass |
| Privacy / PDPA design | 8/10 | PII encrypted, masked, revealed with audit; backups are the weak link |
| Backup & recovery | 3/10 | Database only, unencrypted, never restore-drilled |
| Operability | 4/10 | No logging, no monitoring, no alerts, no multi-worker support |
| Code quality | 7/10 | Clean structure, disciplined layering, almost no frontend tests |
| Supply chain | 4/10 | Backend dependencies unpinned, no lockfile |
| AI quality | 6/10 | Grounded and honest, but no real-world accuracy measurement |
| Real-world fit | 5/10 | No OCR, no accounting/payment/email integration, admin-only uploads |
| Adoption readiness | 4/10 | No pilot plan, no champions, no measured baseline |

**Overall: a strong security core around a system that is not yet operationally
ready.** The gap is not cleverness. It is the unglamorous work.

### Remediation status

| Finding | Status | Change |
| --- | --- | --- |
| P0-2 backup file coverage | Fixed | Backups now include `vault/`, `avatars/`, `voices/` with per-file SHA-256 |
| P0-3 unencrypted backups | Fixed | AES-256-GCM chunked encryption, key file/`KEYRA_BACKUP_KEY` |
| P0-4 external Telegram push | Fixed | Sending requires `KEYRA_ALLOW_EXTERNAL_NOTIFICATIONS=1`; preflight blocks it in production |
| Secrets scattered in code | Fixed | `.env` is loaded by `config.py`; preflight scans tracked files for credentials |
| No application logging | Fixed | JSON-lines request log at `logs/app.jsonl`, PII-masking, preflight check, `ready` reports `logging` |
| P0-1, P0-5 and all P1 items | Open | See the 30/60/90 plan in [`ADOPTION_PLAN.md`](ADOPTION_PLAN.md) |

---

## 3. P0 — Fix Before Any Real Company Use

### P0-1. Deployment is blocked by configuration

`preflight_deploy.py` output:

```text
[FAIL] configuration file         missing D:\KEYRA V3\.env
[FAIL] runtime mode               KEYRA_MODE=demo
[FAIL] demo seeding               KEYRA_AUTO_SEED != 0
[FAIL] bootstrap admin password   still a shipped default
BLOCKED: 4 blocking problem(s), 1 warning(s)
```

Why it matters: a demo-mode host with a shipped password and demo seeding is a
data-corruption and access-control incident waiting to happen on day one.

Fix: create `.env` from `.env.example`, set production mode, rotate the admin
password through `set_password.py`, re-run preflight until exit code `0`.

### P0-2. Backups exclude the files that make the database meaningful

Evidence — `backend/app/services/backup_service.py:75-77`:

```python
with zipfile.ZipFile(target_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
    zf.writestr("keyra_v3.db", db_bytes)
    zf.writestr("manifest.json", json.dumps(manifest, indent=2))
```

And `backend/app/tools/restore_data.py:52` restores only `keyra_v3.db`.

Consequence: restore the database and every document row points to a missing
file in `vault/`. Every avatar is gone. Every chat attachment is gone. The
backup verifies as "valid" because the hash only covers the database.

Fix: extend `create_backup()` to include `vault/`, `avatars/`,
`attachments/`, plus a file manifest with per-file SHA-256. Extend
`restore_data.py` to restore them atomically. Then run a restore drill on a
separate machine.

### P0-3. Backups are unencrypted

The archive is a plain ZIP containing the full tenant database — names, NRIC
ciphertext, bank accounts, arrears, deposits. If it is copied to a NAS or
off-host share, anyone with read access to that share has the whole company.

Fix: encrypt with `cryptography` (already a dependency) using a key held
outside the data directory, and record the key ID in the manifest.

### P0-4. Telegram integration breaks the zero-cloud invariant

Evidence — `backend/app/services/telegram_service.py:32-36`:

```python
url = f"https://api.telegram.org/bot{cfg['bot_token']}/sendMessage"
...
r = httpx.post(url, json={"chat_id": chat_id, "text": payload_text}, timeout=4.0)
```

This is an external cloud call. It is disabled unless `KEYRA_TELEGRAM_BOT_TOKEN`
is set, but the code path exists and the redaction is regex-only: NRICs and long
digits are masked, but tenant names, unit numbers, addresses, and amounts are
not. Enabling it would send company data to Telegram's servers, which directly
contradicts the PRD and `CLAUDE.md` “never call external APIs”.

Fix: remove the module, or gate it behind an explicit
`KEYRA_ALLOW_EXTERNAL_NOTIFICATIONS=1` flag that the preflight refuses in
production. Prefer a local notification path.

### P0-5. No unattended startup on Windows

`deploy/install_keyra_service_task.ps1` and the backup task installer were
quarantined by Windows Defender. Without registered scheduled tasks, the system
runs only while a human is logged in. A power cut on Saturday means the system
is down until Monday.

Fix: register tasks with inline `Register-ScheduledTask` commands (already
drafted in `deploy/README.md`), add Defender exclusions for the deploy folder
with IT approval, and run the reboot test in the checklist.

---

## 4. P1 — Fix Within 30 Days of Go-Live

### P1-1. No logging, monitoring or alerting

A search for `logging.`, `basicConfig`, `RotatingFileHandler` across
`backend/app` returns **zero matches**. There are no application logs, no
structured events, no error tracker, and no alert channel that reaches a human.

Practical effect: when the Copilot silently falls back to keyword mode, when an
ingestion job fails at 02:00, or when the disk fills, nobody knows until a user
complains.

Fix: add structured JSON logging with rotation, log the `request_id`, route
5xx and failed jobs to a local alert file plus one named owner, and monitor
`/api/health/ready` every minute.

**Status (2026-12-12): partly fixed.** `services/app_logging.py` now writes
JSON lines to `<data root>/logs/app.jsonl` (5 MB × 5, PII-masked, route
templates only), preflight fails when the log is unwritable, and
`/api/health/ready` reports `logging`. Still open: a request id, a machine
alert channel, and the named owner for the checklist.

**Operability score moves 4/10 → 6/10.**

### P1-2. Single-process assumptions are baked in

- `services/security_middleware.py:10` — rate limits live in a process-local dict.
- `services/event_bus.py:9` — SSE subscribers live in a process-local set.
- `services/identity_service.py:16` and `portal_service.py:17` — same pattern.
- `automation_service` and `backup_service` schedulers start inside the app.

Consequence: the system **cannot** run `uvicorn --workers 4`. Two workers means
two schedulers (duplicate work orders, duplicate backups), split SSE, and rate
limits that reset on restart.

Fix: for now, document and enforce `--workers 1`. When scale demands more,
move rate limits and the event bus to SQLite/Redis-like shared storage and run
schedulers as a separate singleton process.

### P1-3. SQLite is the ceiling, and the Postgres path does not exist

`CLAUDE.md` and `docs/ARCHITECTURE.md` describe a “clean repository abstraction
for PostgreSQL migration”. Searching `backend/app` for
`KEYRA_DB_ENGINE|psycopg|postgres` returns **no matches**. `.env.example`
documents `KEYRA_DB_ENGINE=postgresql`, but no code reads it.

Reality: WAL mode with `BEGIN IMMEDIATE` serialises writes. That is fine for
one building and roughly 10–30 concurrent users. It will not hold a 2,000-unit
portfolio with heavy reporting.

Fix: be honest in the docs — remove the Postgres claim or implement it. Set a
scale ceiling now: “SQLite is supported to ~2,000 units and 30 concurrent
users; beyond that, migrate.”

### P1-4. Scanned documents cannot be ingested

No OCR. Image-only PDFs return `EMPTY_DOCUMENT`. Most Malaysian leases,
insurance certificates, and signed SOPs arrive as scans.

Fix: add a local OCR path (`tesseract` or `PaddleOCR`, on-premise), or state
plainly in the rollout that documents must be digital text.

### P1-5. Dependencies drift

`backend/requirements.txt` uses open lower bounds (`fastapi>=0.115.0`,
`pydantic>=2.9.0`, …) with no lockfile. The frontend has
`package-lock.json`, but the backend does not. Two installs a month apart can
produce different code.

Fix: generate a pinned lockfile (`pip-compile` or `uv lock`), commit it, and
install from it in CI and production.

### P1-6. The frontend has no tests and no linter

14,775 lines of TSX, **zero** test files, no `eslint` config. Backend has 28
test modules; the UI has none. Every refactor is verified by hand.

Fix: add Vitest + React Testing Library for the risky components (auth,
approvals, vault, unit 360), and add ESLint with `react-hooks` rules. Add
Playwright for three end-to-end journeys: login → unit 360, approval decision,
vault upload.

### P1-7. Public portal accepts anonymous file uploads

`backend/app/routes/portal.py:26-51` accepts a photo from anyone who knows a
unit code. The body-size limit is the default 16 MB; rate limiting is per-IP
only; there is no captcha and no quarantine.

Risk: disk fill, malware storage, and a public write path into the system.

Fix: cap portal photo size to 5 MB, store in a quarantine folder, scan magic
bytes, require staff promotion before it becomes a work-order attachment, and
add a simple challenge after N submissions per IP.

### P1-8. Uploads are a single point of failure

Super Admin only, for every upload including avatars (`_UPLOAD_ADMINS` in
`routes/copilot.py:15`, mirrored in `training.py`, `portfolio.py`,
`identity.py`).

This is good governance and bad operations. One person on leave blocks a lease
upload.

Fix: add a `document_controller` permission scope, or an approval workflow where
a PMO upload is queued and an admin confirms within the hour.

### P1-9. Silent AI degradation

`services/rag/ollama_client.py` swallows exceptions at lines 36, 50, 108, 129,
149. When Ollama is down or the model is missing, answers quietly fall back to
keyword retrieval. Users cannot tell the difference, so they lose trust in the
answers without knowing why.

Fix: surface a visible “Offline mode — model unavailable” badge and write a
`degraded` event to the audit log.

### P1-10. No data-retention policy beyond chat

`run_conversation_retention` expires chats. Nothing expires documents, audit
rows, visitor logs, defect photos, or voice clips. PDPA expects a defined
retention schedule.

Fix: define retention per data class, implement a monthly purge job that writes
an audit entry, and get DPO sign-off.

---

## 5. P2 — Improve When Stable

| # | Issue | Evidence | Impact |
| --- | --- | --- | --- |
| P2-1 | No accounting, payment, email or WhatsApp integration | No connector code | Data entry stays manual; value is capped |
| P2-2 | No pagination on document and audit lists | `rag_repo.py:20` (`limit=500`), `audit_repo.py:42` (`limit=100`) | Fine at demo scale, heavy at 2,000 docs |
| P2-3 | Documentation drift (Postgres, OCR “phases”) | `ARCHITECTURE.md` vs code | Misleads new developers and buyers |
| P2-4 | CSP allows inline styles | `main.py:133` | Minor XSS surface, required by React styling |
| P2-5 | No offline/PWA mode for front desk | No service worker | Front desk depends on the network |
| P2-6 | Single host, no HA | One SQLite file, one process | Disk failure = downtime until restore |
| P2-7 | Raw `except Exception: pass` in Telegram and Ollama clients | `telegram_service.py:39`, `ollama_client.py` | Failures vanish |

---

## 6. What Is Genuinely Strong

Do not rebuild these.

- **Auth and session design.** PBKDF2-SHA256 at 600,000 iterations, hashed
  session tokens, `HttpOnly` + `SameSite=strict` cookies, 8-hour TTL, session
  revocation on disable and password reset.
- **Anti-IDOR and RBAC.** Every route declares roles; the pentest confirms
  unauthenticated access returns 401 and non-admin RAG returns no sources.
- **SQL discipline.** One-directional layering, parameterized queries, no
  string interpolation of user input. The few f-strings found inject only
  allowlisted column names.
- **PDPA design.** Fernet-encrypted PII with a key outside the DB, masked
  reads, reveal-with-reason and audit, content-free audit details.
- **Export safety.** Formula prefixes neutralised, ZIP slip and zip bombs
  rejected, magic bytes validated.
- **AI governance.** Level 2/3 only, HITL on money, no AI deletes, citations or
  abstention. This is the correct posture for a property company.
- **Test discipline on the backend.** 28 modules, 126 passing tests, CI on push.

---

## 7. The Pattern Behind the Findings

Almost every weakness is one of three things:

1. **The happy path is excellent; the failure path is missing.** No logs, no
   alerts, no degraded-state banner, no restore drill, no reboot test.
2. **Demo assumptions are still in production code.** Unpinned deps, in-memory
   state, single worker, demo seed flags.
3. **Operational governance is under-designed relative to security.** One
   uploader, no retention policy, no monitoring owner.

None of these require a rewrite. They require a short, disciplined hardening
roadmap — which is exactly what the next document provides.
