# Security & PDPA Specification (`docs/SECURITY.md`)

> **Defense-in-Depth Baseline:** Combines KEYRA V2's zero-cloud invariants with the **14 App Security Checks** and **16 AI Guardrails** from the Phase 0 architecture review, tailored for **Malaysian PDPA** compliance.

---

## 01 Authentication & Session Hardening

1. **Password Hashing:** Salted **PBKDF2-SHA256** (`600,000` iterations) with constant-time comparison (`hmac.compare_digest`). No plaintext passwords or recovery keys stored anywhere.
2. **Hardened Sessions:** Random `256-bit` tokens hashed in `sessions` table, delivered via `HttpOnly`, `SameSite=Strict`, `Secure` (over TLS/Caddy) cookies. Immediate session revocation on disable, password reset, or role change.
3. **Brute-Force & Lockout:** Rate limiting and progressive lockout on `/api/auth/login`, `/api/auth/otp`, and `/api/vault/unlock`.
4. **CSRF Protection:** `SameSite=Strict` cookies plus custom anti-CSRF header/token validation on state-changing mutations.
5. **Step-Up Re-Authentication:** Sensitive actions (`super_admin` user role changes, account disables, backup restores, Confidential Vault unlocks, and **Finance payout/deposit-refund/waiver approvals**) require fresh password verification within the last 15 minutes.

---

## 02 Authorization, Anti-IDOR & Server-Side Integrity

1. **No Public Business Routes:** Every route outside `/api/auth/*` and `/health` requires `Depends(require_user)` plus an explicit role/department dependency.
2. **Anti-IDOR Enforcement:** Changing a numeric ID in a URL (e.g., `/api/leases/1041`, `/api/work-orders/55`, `/api/conversations/12`) MUST verify ownership, assignment, or department permission in the repository layer — never trust client IDs alone.
3. **Server-Computed Prices & Totals:** Never accept client-submitted RM unit rents, facility rates, renovation deposits (`RM3,000`), admin fees (`RM200`), penalties (`RM500` / `RM30`), or invoice totals. Compute all amounts server-side from DB tariffs and validate positive quantities (`amount_rm > 0`).
4. **No Mass Assignment & Privilege Escalation:** Signup creates `status='pending'` with lowest non-privileged default; role/status fields are stripped from public registration and profile-edit Pydantic schemas.
5. **Idempotency on Financial Mutations:** Payment recordings, deposit refunds, and approval decisions enforce idempotency keys / DB transaction locks (`BEGIN IMMEDIATE`) to block double-submit or race-condition redemptions.

---

## 03 Input, Upload, SQL & Export Hardening

| Attack Vector | Mandatory Mitigation in KEYRA V3 |
| :--- | :--- |
| **SQL Injection** | `100%` parameterized `?` SQL queries; zero string interpolation or f-strings in SQL |
| **Stored / Reflected XSS** | React JSX auto-escaping; **zero `dangerouslySetInnerHTML`**; strict Content-Security-Policy (CSP) headers |
| **Malicious File Uploads** | Verify file magic bytes (not extension alone); reject executables/macros; stage in temp dir before atomic commit. Profile photos are limited to JPEG/PNG/WebP, 4 MB, 64×64 minimum, 40 MP maximum, then re-encoded to 512×512 WebP so EXIF/GPS metadata and polyglot payloads never reach storage |
| **Upload / Removal Authority** | Every staff file intake — Document Vault single/bulk, policy learning, rent-roll import, Copilot chat attachments, lease extraction, defect photos, voice clips, and profile photos — is restricted server-side to `super_admin`. PMO keeps read-only observability; the public tenant QR defect form remains open to tenants by design |
| **Confidential File Open** | Previewing or downloading any `admin_confidential` document requires a fresh step-up password confirmation (15-minute window) — for the Admin opening it directly and for grant holders alike. Without it the API returns `403 STEPUP_REQUIRED` and the Vault prompts for the password before opening |
| **ZIP Bombs & Zip-Slip** | Enforce max entry count (`2,500` per batch), max uncompressed size (`600 MB`, ops-tunable via `KEYRA_BULK_UNCOMPRESSED_MB`, clamped 50–4096), reject symlinks, absolute paths & `..` traversal, and stream extraction entry-by-entry |
| **Oversized Request Bodies** | `BodySizeLimitMiddleware` rejects bodies by `Content-Length` (and mid-stream for chunked uploads) before Starlette buffers them: 512 MB for `/api/documents/bulk`, 64 MB for single/copilot/policy uploads, 16 MB for JSON APIs. Reverse proxy limits mirror these values |
| **Spreadsheet Formula Injection** | Every exported `.xlsx` / `.csv` cell starting with `=`, `+`, `-`, `@`, `\t`, `\r` is typed/escaped as literal text |
| **Secrets / `.env` Exposure** | `.env` and `GlenmarieV3Data/` excluded from git and AI agent file-read tools; the backend loads `.env` itself (`config.py`) and never logs values; zero API keys in the frontend bundle; preflight scans every tracked file for private keys, AWS keys, API keys, and bot tokens |
| **External Push** | Third-party notification (Telegram) is disabled unless `KEYRA_ALLOW_EXTERNAL_NOTIFICATIONS=1`; preflight blocks that combination in production because it would send company data off-premise |
| **API Surface** | `/docs`, `/redoc`, and `/openapi.json` are disabled when `KEYRA_MODE=production` |
| **Observability Without Leakage** | Structured JSON-lines application log at `<KEYRA_DATA_DIR>/logs/app.jsonl` (5 MB × 5 rotation). Each request records route *template*, status, duration, actor id/role and caller IP — never bodies, query strings, prompts, documents or PII; free-form values are still passed through an email/digit masker. Preflight fails if the log cannot be written |
| **DDoS / Abuse** | Per-IP and per-user rate limits on auth, upload, and LLM streaming endpoints; reverse proxy (Caddy) TLS termination |
| **Spoofed Client IP (rate-limit evasion)** | `X-Forwarded-For` is honoured only when the socket peer is loopback (the local proxy); both shipped proxy configs **overwrite** the header rather than append, so callers cannot choose their own rate-limit bucket |

---

## 04 Malaysian PDPA & Data Privacy Rules

1. **PII Classification & Masking:** Owner and tenant `NRIC` (`xxxxxx-xx-5678`), `SSM` registration, and `bank_account` (`****1234`) are stored encrypted at rest (`*_enc`) alongside masked display columns (`*_masked`).
2. **Role-Gated Reveal + Audit:** Only `super_admin`, `pmo_manager`, `leasing_officer`, and `finance_officer` can trigger `POST /api/pii/reveal`, which logs an entry in `audit_log` with reason and actor ID.
3. **Zero PII in LLM Prompts & Logs:** Masked values only (never full NRIC or bank numbers) are passed into Ollama prompts. Application logs never record user questions, document passages, or transcripts (`log_content = false`).
4. **Forensic Erasure & Backups:** SQLite runs with `PRAGMA secure_delete = ON`. Every backup bundles the database **and** `vault/`, `avatars/` and `voices/`, carries a per-file SHA-256 manifest, and is encrypted with AES-256-GCM (key in `.backup.key` or `KEYRA_BACKUP_KEY`) before it leaves the host.

### Operating the log

- **Where:** `<KEYRA_DATA_DIR>\logs\app.jsonl`, one JSON object per line, rotated at 5 MB and 5 files kept. `KEYRA_LOG_LEVEL` sets verbosity; `KEYRA_LOG_DIR` moves it.
- **What to watch:** `unhandled_exception`, `readiness_degraded`, repeated `status: 429` on `/api/auth/login`, and `status: 500` on any route.
- **What it cannot do:** it is not an alerting system. Someone must own it and check it — weekly at minimum, daily during the first month after go-live. `docs/PRE_DEPLOY_CHECKLIST.md` tracks that owner.
- **What it never contains:** request or response bodies, query strings, user prompts, retrieved passages, transcripts, emails, NRIC, SSM or bank numbers.

---

## 05 16 AI Security Guardrails

1. **Input Layer:** Prompt-injection pattern screening, jailbreak detection, automated PII redaction (`NRIC`, email, phone, bank acct) before model context, and property-ops topic/scope boundary enforcement.
2. **Execution & Tool Layer:** Least-privilege tool allowlists per user role; strict Pydantic argument validation; read-only DB connection for AI SQL tools; mandatory **Human Approval Gate** (`approval_requests`) for money, waivers, terminations, and confidential shares.
3. **Output & Leak Layer:** Grounding check against retrieved `[1]` passages; abstention gate (`Not in approved docs`); DLP output scan blocking accidental system-prompt or internal path/secret leaks; strict JSON schema validation for Interactive AI Cards.
4. **Governance & Audit Layer:** Policy-as-code approval rules (`approval_rules` table), immutable `agent_runs` trace logging (intent, tools called, latency, HITL status — no PII), periodic red-team testing via Golden Evals.
