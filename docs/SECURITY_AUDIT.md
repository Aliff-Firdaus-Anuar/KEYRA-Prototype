# Security Audit — "9 Vibe-Coder Sins" Checklist

> **Date:** 10/12/2026 · **Scope:** full KEYRA V3 codebase (`backend/app`, `frontend/src`), live server probes on `127.0.0.1:8030`, and the built-in pentest suite (`backend/app/tools/run_pentest_audit.py`, isolated temp DB).
> **Method:** static code review + live unauthenticated/validation probes + automated pentest (9/9 pass) + pytest security tests.
> **Overall:** 8 of 9 sins — not present. 1 real flaw found and fixed in this change (Sin #2/#3 area: bootstrap admin password was silently reset to a known default on every server restart).

| # | Sin (vulnerability) | Verdict |
| :--- | :--- | :--- |
| 1 | OTP disimpan dalam localStorage | ✅ PASS — no OTP feature; nothing sensitive in browser storage |
| 2 | API key ditampal kat frontend (Hardcoded Credentials) | ✅ PASS — no cloud API keys anywhere; **one related flaw fixed** (default admin password reset at boot) |
| 3 | Password plain text dalam database (Plaintext Password Storage) | ✅ PASS — PBKDF2-SHA256, 600k iterations, per-password salt |
| 4 | Firebase rules public (Security Misconfiguration) | ✅ PASS — no Firebase/public DB; every sampled API returns 401 unauthenticated; same-origin only (no CORS) |
| 5 | Validation frontend sahaja (Improper Input Validation) | ✅ PASS — Pydantic v2 on every route + service-layer allowlists; live bad payloads return 422 |
| 6 | Login takde rate limit (Brute Force) | ✅ PASS — 5 failures → 5-minute account lockout (429) + IP sliding-window limiter |
| 7 | `.env` commit ke GitHub (Secrets Exposure) | ✅ PASS — `.env` gitignored, only `.env.example` tracked, no secret patterns in tracked files |
| 8 | Admin page sorok button sahaja (Broken Access Control) | ✅ PASS — server-side `require_roles` on every admin endpoint; hiding buttons is cosmetic only |
| 9 | SQL dicantum dengan input user (SQL Injection) | ✅ PASS — parameterized `?` everywhere; dynamic SQL limited to constant column lists / allowlisted keys |

---

## 1. OTP dalam localStorage — ✅ PASS

- **No OTP/MFA feature exists.** The `otp_hash` / `otp_expires` / `otp_attempts` columns in `backend/app/db/schema.py:56-58` are legacy and referenced by **zero** lines of application code (verified by repo-wide search). Harmless dead schema; candidate for a future migration drop.
- **Browser storage holds preferences only:** `localStorage` is used solely for `keyra_theme`, `keyra_motion`, `keyra_size` (`frontend/src/components/AppShell.tsx:62,72,82`). No tokens, no OTPs, no user data.
- **Sessions are server-side cookies:** login issues `keyra_v3_session` with `HttpOnly; SameSite=strict; Max-Age=28800` (8h) and the DB stores only `SHA-256(token)` (`backend/app/routes/auth.py:55-63`, `security.hash_token`). The readable `keyra_v3_csrf` cookie is the standard double-submit CSRF token, not a credential.

## 2. Hardcoded credentials / API keys — ✅ PASS (1 related flaw FIXED)

- **No third-party API keys exist to steal:** inference is 100% local Ollama (`gemma4:e2b`, `qwen3:8b`, `gpt-oss:20b`, `bge-m3` on `127.0.0.1:11434`) — no OpenAI/Anthropic keys in frontend, backend, or config. Tracked-file scan for `sk-…`, `AKIA…`, `ghp_…`, private-key headers: **0 matches**; pentest static scan agrees.
- **🔧 FIXED — bootstrap admin password silently reset at boot.** `ensure_primary_admin()` (`backend/app/tools/seed_demo.py`) previously compared the stored hash against the configured default (`KEYRA_ADMIN_PASSWORD`, falling back to the well-known `Admin@12345` in `backend/app/config.py:35`) and **overwrote any admin-changed password back to the default on every server restart**. An attacker who knew the default only had to wait for a restart. Fix: the default password is now applied **only when the account is first created**; existing password hashes are never touched at boot, so Admin Console / profile password changes persist.
- **Residual accepted risk:** if `KEYRA_ADMIN_PASSWORD` is unset, a *fresh* install's primary admin starts with the documented default `Admin@12345` until first changed (README already instructs immediate change). Production deployments must set `KEYRA_ADMIN_PASSWORD` via `.env`. Demo staff accounts (`PAC#2026`) are only created when `KEYRA_AUTO_SEED=1` explicitly — never on the clean production boot (`KEYRA_AUTO_SEED=0`).

## 3. Plaintext password storage — ✅ PASS

- Passwords are hashed with **PBKDF2-SHA256, 600,000 iterations, 16-byte random salt per password** (`backend/app/services/security.py:14-21`); verification uses `hmac.compare_digest` (constant-time). Only the `pbkdf2_sha256$iters$salt$hash` string is stored — plaintext never touches the database.
- Session tokens likewise stored as SHA-256 hashes only.

## 4. Public database / open-by-default rules — ✅ PASS

- There is **no Firebase or hosted database**. Data lives in a local SQLite file outside the repo (`D:\GlenmarieV3Data`) behind FastAPI auth.
- **No CORS middleware is configured** — the SPA is served same-origin by FastAPI itself, so no cross-origin browser access exists to misconfigure.
- Live probe (no cookies): `GET /api/properties`, `/api/workspaces`, `/api/analytics/bi-dataset`, `/api/admin/audit`, `/api/admin/users`, `/api/finance/invoices` → **all 401**.
- Deliberate exception: the public tenant portal (`POST /api/portal/*` defect/visitor intake) is unauthenticated **by design** — it is write-only intake for tenants and exposes no internal records.

## 5. Frontend-only validation — ✅ PASS

- Every mutating route declares a **Pydantic v2 model** (field types, lengths, patterns); FastAPI rejects invalid payloads with **422 before any service code runs**. Live probes: `POST /api/properties {}` → 422; `POST /api/workspaces` with a 1-char name → 422; `POST /api/auth/login` with numeric email / boolean password → 422.
- Service layer adds a second wall: department/role/visibility allowlists, `sanitize_cell` on free text, magic-byte + ZIP inspection on uploads (pentest: `.exe` blocked 422, Zip-Slip quarantined).
- Mass-assignment is blocked and tested (`test_signup_domain_and_mass_assignment_blocked`).

## 6. No login rate limit / brute force — ✅ PASS

- **Per-account lockout:** 5 failed logins → account locked for 5 minutes, HTTP 429 `ACCOUNT_LOCKED` — even the correct password is refused during lockout (`backend/app/services/auth_service.py:29-30,133-140`; test `test_login_lockout_after_five_failures`).
- **Per-IP sliding-window rate limiter** middleware (`security_middleware.reset_rate_limits` family) returns `429 RATE_LIMITED` under auth floods (pentest check `rate_limit_sliding_window`).
- Successful login (and admin password reset) clears the failure counter.

## 7. `.env` committed to GitHub — ✅ PASS

- `.gitignore` excludes `.env`, `.env.local`, `*.db`, backups, and the entire `GlenmarieV3Data/` tree; only `.env.example` (placeholders, no secrets) is tracked.
- `git log --all -- .env backend/.env frontend/.env` → **no history**; the file was never committed.
- Secret-pattern scan over all tracked files (OpenAI/AWS/GitHub/token formats + private-key headers): **0 matches**; pentest static scan (XSS sinks + secret patterns): clean.

## 8. Admin page hanya sorok button — ✅ PASS

- Hiding a button is never the control. Every `/api/admin/*` endpoint enforces **`require_roles("super_admin")`** server-side (plus step-up re-auth for role/status/password changes) — `backend/app/routes/admin_users.py:40-108`. Typing `/admin` in the URL earns a non-admin nothing: the API returns 403 and no data.
- The same pattern (`require_user` / `require_roles` / `require_stepup` in `routes/deps.py`) guards all non-public endpoints; live unauthenticated probes return 401 (see Sin #4). RBAC/IDOR negative tests live in `tests/test_rbac_idor.py` and the pentest default-deny check.

## 9. SQL injection — ✅ PASS

- **All values are bound with `?` placeholders** across every repository; user input is never concatenated into SQL text.
- The only dynamically assembled SQL fragments are (a) module-level constant column lists (`_USER_PUBLIC_COLS`, `_TENANT_SAFE_COLS`, …), (b) `WHERE` clause skeletons joined from fixed clause strings while values stay bound, and (c) `UPDATE … SET` column names taken from **server-side allowlists / service-built dicts** (e.g. `tasks_repo.update_task` intersects keys with an explicit allowlist, `backend/app/repositories/tasks_repo.py:97-111`) — never from raw request keys.
- Verified dynamically: pentest `sqli_parameterized` probe ("SQLi probe returned 0 rows with users table intact") and `test_sqli_payload_in_search_is_harmless`.

---

## Automated pentest suite (10/12/2026) — 9/9 PASS

`python backend/app/tools/run_pentest_audit.py` (isolated temp DB, never touches live data):

| Check | Result |
| :--- | :--- |
| OWASP HTTP Security Headers & Anti-Cache | ✅ |
| Unauthenticated Access Blocked (401) | ✅ |
| Strong Password Policy & Mass-Assignment Guard | ✅ |
| Strict CSRF Token Validation | ✅ |
| SQL Injection Payload Neutralization | ✅ |
| Malware Executable & Zip-Slip Defense | ✅ |
| Prompt-Injection & RAG Source Zero-Leak | ✅ |
| Sliding-Window Rate Limiter Enforcement (429) | ✅ |
| Static XSS & Hardcoded Secret Audit | ✅ |

## Production hardening reminders (not defects in code)

1. Set `KEYRA_ADMIN_PASSWORD` in the production `.env` and rotate the bootstrap admin password after first sign-in (now persistent across restarts).
2. Serve over HTTPS in production — the `Secure` cookie flag is set automatically on secure requests (`is_secure_request`); plain-HTTP localhost dev correctly omits it.
3. Keep `KEYRA_AUTO_SEED=0` and `KEYRA_ENABLE_TEST_USER` unset on production hosts so no demo/QA accounts are ever created.
4. Optional hygiene: drop the unused `otp_*` columns in a future additive migration.
