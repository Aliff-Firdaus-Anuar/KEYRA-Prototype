---
name: longevity-10yr-architecture
description: >-
  Use this skill when structuring modules, adding dependencies, designing database schemas,
  refactoring code, or writing documentation so the codebase stays clean, understandable, and
  effortlessly maintainable for 10+ years by future developers with zero tribal knowledge.
---

# 10-Year Zero-Rot Software Architecture & Maintainability Skill

Software rots from dependency churn, hidden magic, tangled layers, and undocumented assumptions. Follow these rules so any engineer 10+ years from now can clone, understand, test, and run KEYRA in under 15 minutes.

## 1. Zero-Rot Technology & Dependency Rules
1. **Zero Frontend Build Toolchain**:
   - Keep `app/static/` in pure, standards-track HTML5, CSS3 custom properties, and vanilla JavaScript (`"use strict"` IIFEs / ES modules). Browsers guarantee decades of backward compatibility; Node/bundler configs break within 24 months.
2. **Stdlib-First Python Backend**:
   - Prefer Python's standard library (`sqlite3`, `urllib.request`, `hashlib`, `hmac`, `secrets`, `zipfile`, `csv`, `json`, `pathlib`) over third-party wrappers whenever practical.
   - Before adding any external PyPI package to `pyproject.toml`, verify it is pure-Python or has stable wheels, minimal transitive dependencies, and cannot be written cleanly in `<50` lines of stdlib code.
3. **Archival Data Formats**:
   - Store relational state in **SQLite 3** (`glenmarie_ai.db`), configuration in human-readable **JSON** (`app/config/settings.json` with `_comment` keys), and backups as standard **ZIP + SHA-256 `manifest.json`**.

## 2. Structural & Module Hygiene ("The 15-Minute Rule")
- **Strict One-Directional Dependency Graph**:
  `Static UI -> app/routes/ -> app/services/ -> app/database.py (app/db/)`
  Lower layers must **never** import from higher layers.
- **File Size Budget (`<= 300` Lines Target)**:
  - When a service or frontend script grows past ~300–400 lines, split it into a focused domain subpackage (like `services/knowledge/`, `services/tasks/`, `services/report_excel/`) with a clean facade so imports stay stable.
- **Plain-English Docstrings at Every File Top**:
  - Start every module with a concise docstring stating *what it owns*, *its security/privacy invariants*, and *what it deliberately does NOT do*.
- **Backward-Compatible Migrations**:
  - Never rename or drop existing SQLite columns without a migration path. Add new columns with safe `DEFAULT` values inside `app/db/schema.py` so a 5-year-old backup restores cleanly on the newest code.

## 3. Bus-Factor & Successor Handover Checklist
Whenever introducing a major subsystem or architectural choice:
1. Record *why* the decision was made (and what alternatives were rejected) in `docs/` or an Architecture Decision Record (`docs/adr/NNN-title.md`).
2. Keep one-click operational scripts working offline on Windows:
   - `START_KEYRA.bat` (starts server)
   - `RUN_TESTS.bat` / `python -m pytest -q` (runs full offline test suite with `FakeOllama` — zero internet or live GPU required)
   - `python app/tools/create_admin.py` & `python app/tools/restore_data.py` (disaster recovery on bare metal).
