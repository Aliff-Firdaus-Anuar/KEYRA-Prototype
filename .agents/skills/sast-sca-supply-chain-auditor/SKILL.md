---
name: sast-sca-supply-chain-auditor
description: >-
  Free local replacement for Endor Labs Agent Kit. Use this skill when running SAST
  (route authentication, SQL injection, path traversal), SCA (dependency supply-chain
  and pyproject auditing), or GitHub Actions CI/CD workflow security audits.
---

# SAST, Dependency Supply-Chain (SCA) & CI/CD Security Auditor Skill (Free Endor Labs Replacement)

Synthesizes open-source Trail of Bits (`agentic-actions-auditor`) and OWASP SAST/SCA checks into a zero-cost local auditor.

## 1. Run the Bundled SAST + SCA + CI/CD Auditor
```powershell
python .agents/skills/sast-sca-supply-chain-auditor/scripts/audit_security.py
```

## 2. Three Security Pillars Verified
1. **SAST (Route Auth & SQL Parameterization)**:
   - Verifies that every FastAPI route in `app/routes/*.py` either requires authentication (`require_user`, `require_admin`, `ready_admin`, `reauth_admin`) or is on the explicit public allowlist (`/api/auth/login`, `/api/auth/register`, `/api/auth/forgot-password`, `/api/auth/reset-password`, `/api/auth/me`, `/api/auth/logout`, `/api/health`, `/health`, `/v1/models`, `/admin`).
   - Scans `app/db/*.py` and `app/services/*.py` for unsafe f-string SQL interpolation (`SELECT ... {user_input}`).
2. **SCA (Software Composition & Supply-Chain Hygiene)**:
   - Audits `pyproject.toml` and runtime packages to ensure minimal attack surface and checks for known risky or deprecated packages.
3. **CI/CD Workflow Security (`.github/workflows/*.yml`)**:
   - Checks GitHub Actions workflows for untrusted expression injection (`${{ github.event.issue.title }}` inside `run:` blocks) and dangerous `pull_request_target` triggers.
