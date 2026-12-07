---
name: planner
description: >-
  Claude-style Architectural & Implementation Planner skill. Use when scoping
  multi-file features, refactors, migrations, or complex system upgrades so every
  change is sequenced safely with clear acceptance criteria and zero regressions.
---

# Implementation Planner Skill

Turn ambiguous goals into crisp, low-risk execution plans before writing code.

## Planning Framework
1. **Clarify Scope & Invariants**:
   - State the exact user outcome, what is explicitly *out of scope*, and non-negotiable invariants (security, privacy, backward compatibility, zero-downtime DB migration).
2. **Layered File-by-File Blueprint**:
   - Organize changes strictly along architectural layers:
     1. Schema & Config (`app/db/schema.py`, `app/config/settings.json`)
     2. Services (`app/services/...`)
     3. Routes & Auth/RBAC (`app/routes/...`)
     4. Frontend HTML / CSS / JS (`app/static/...` + cache-buster bumps)
     5. Tests (`app/tests/...` + Playwright E2E)
3. **Failure Modes & Rollback Strategy**:
   - List top 3 ways the feature could fail in production (e.g., browser permission denied, Ollama timeout, unauthenticated route, mobile layout overflow) and design graceful handling upfront.
4. **Verification Gate**:
   - Define concrete exit criteria: `node --check`, `scan_quality.py` (0 errors), `audit_security.py` (0 findings), `check_slop.py` (0 errors), `pytest -q` (100% pass), Playwright visual/functional check, and cross-AI second opinion (`second_opinion.py`).
