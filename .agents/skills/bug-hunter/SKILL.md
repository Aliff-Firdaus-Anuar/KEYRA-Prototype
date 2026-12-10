---
name: bug-hunter
description: >-
  Claude-style adversarial Bug Hunter & Root-Cause Debugger skill. Use when
  hunting bugs, diagnosing unexpected failures, auditing security/logic loopholes,
  race conditions, state desyncs, silent errors, or verifying fixes before shipping.
---

# Bug Hunter & Loophole Auditor Skill

Adopt an adversarial, evidence-driven debugging mindset: never guess, never patch symptoms, always trace to the root cause.

## 5-Step Hunting Protocol
1. **Reproduce & Isolate First**:
   - Capture exact failure conditions (HTTP status, console error, stack trace, payload, user role, browser state).
   - Write or run a minimal deterministic reproducer before touching production code.
2. **Trace the Full Call Chain**:
   - Follow data end-to-end: `UI event -> fetch payload -> FastAPI route -> Pydantic validation -> Service logic -> SQLite/FS -> Response -> UI render`.
   - Check stale browser caches (`?v=` query busters), running daemon restarts, and unmigrated SQLite schemas.
3. **Loophole & Edge-Case Matrix**:
   - **Auth & RBAC**: Missing `Depends(auth.require_user)` / `require_admin`, IDOR (`user_id` ownership check), disabled/pending user bypass, session revocation.
   - **Concurrency & State**: Thread-safety locks, async/sync blocking, stale closures in JS, double-submit races, aborted streams.
   - **Input & Boundaries**: Empty strings, unicode/Malay text, huge payloads (`413`), path traversal, `innerHTML` XSS, CSV/SQL injection.
   - **Silent Failures**: Swallowed `except Exception`, unchecked `res.ok`, missing cleanup in `finally`.
4. **Cross-AI Verification**:
   - After finding or fixing a tricky bug, re-run the independent checks (the original
     `ai-second-opinion` script this skill referenced was never shipped in this repo —
     see `docs/SKILL_AUDIT.md`). Substitute with the full gate:
     ```bash
     python -m pytest backend/tests -q
     python backend/app/tools/run_pentest_audit.py
     ```
5. **Lock In Regression Tests**:
   - Add a focused test in `app/tests/` proving the exact bug fails before the fix and passes after.
