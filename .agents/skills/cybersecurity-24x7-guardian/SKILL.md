---
name: cybersecurity-24x7-guardian
description: >-
  Use this skill when hardening web security, auditing routes for vulnerabilities, configuring
  24/7 security alerts and anomaly detection, defending against brute-force, XSS, CSRF, SSRF,
  path traversal, ZIP slip, or CSV injection, and enforcing OWASP Top 10 guardrails.
---

# 24/7 Cybersecurity & Web Application Guardian Skill

Use this runbook whenever building or auditing endpoints, file handlers, authentication, or monitoring so the application remains guarded 24 hours a day.

## 1. Active 24/7 Intrusion & Anomaly Detection (`app/services/console.py` & `audit.py`)
Every security-relevant event must be recorded via `audit.record()` and surfaced by the continuous security alert engine (`console.alerts()`):
- **Brute-Force & Credential Stuffing Guard**:
  - `auth.py` enforces per-IP failure tracking (`MAX_FAILURES = 5`, `LOCKOUT_SECONDS = 300`) and signup/recovery rate-limiting (`MAX_SIGNUPS_PER_WINDOW = 5`).
  - `users.authenticate()` and `password_recovery.verify_and_consume()` execute constant-work dummy PBKDF2 verification (`_verify_hash(_dummy_hash(), ...)`) on unknown emails so attackers cannot enumerate valid staff accounts via response timing.
  - Step-up re-authentication (`reauth_admin`) is mandatory before role changes, account disabling, password resets, backups, or report exports, and failed re-auth counts toward lockout.
- **24/7 Automated Security Alerts**:
  - `console.alerts()` scans `audit_log`, backup timestamps, and user states to trigger real-time alerts for:
    1. Repeated failed sign-ins (`>= 3` in 24h)
    2. Confidential documents moved to General access
    3. Pending password-reset requests or unapproved account requests
    4. Sole-administrator bus-factor risk
    5. Missing or stale backups (`> 48h`)

## 2. Web & File Boundary Hardening (OWASP Top 10)
1. **HTTP Security Headers (`app/app.py`)**:
   - Every HTTP response must carry `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `Permissions-Policy: camera=(), microphone=(), geolocation=()`.
   - Session cookies must use `HttpOnly=True`, `SameSite="strict"`, and `Secure=True` on HTTPS.
2. **DOM XSS Prevention (`app/static/`)**:
   - Never inject untrusted strings into `innerHTML`. Use `textContent` for plain data, or pass text through `esc()` before formatting safe markdown tags in `core.js`.
3. **File Upload Quarantine & Path Traversal Defense (`document_service.py`, `backup.py`)**:
   - Reject any filename containing `/`, `\`, `..`, leading `.`, or `\x00`, and verify `path.resolve().parent == folder.resolve()`.
   - Stage uploads in `quarantine/` first, enforce `max_upload_mb` during chunked streaming, and validate ZIP members (`_safe_members`) against ZIP-slip (`..` or absolute paths) and SHA-256 `manifest.json` digests before restore.
4. **CSV / Excel Formula Injection Neutralization (`user_records.py`, `report_excel/`)**:
   - Prefix any cell starting with `=`, `+`, `-`, `@`, `\t`, or `\r` with a leading single quote (`'`) via `safe_cell()`.

## 3. Security Audit Verification Command
Run the complete security, privacy, and access-control test suite after any security change:
```powershell
python -m pytest app/tests/test_auth.py app/tests/test_admin_console.py app/tests/test_document_management.py app/tests/test_phase2b_storage.py app/tests/test_log_privacy.py -q
```
