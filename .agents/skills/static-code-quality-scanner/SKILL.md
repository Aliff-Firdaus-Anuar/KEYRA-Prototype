---
name: static-code-quality-scanner
description: >-
  Free local replacement for SonarQube. Use this skill whenever auditing code quality,
  detecting bugs, cognitive complexity, architecture violations, innerHTML XSS sinks,
  or leaked secrets across Python and JavaScript files.
---

# Static Code Quality & Secret Scanner Skill (Free SonarQube Replacement)

Provides zero-cost, 100% offline AST static analysis, architecture boundary enforcement, and secret detection for KEYRA.

## 1. Run the Bundled AST & Quality Scanner
Always run the bundled scanner script before committing major refactors or new features:
```powershell
python .agents/skills/static-code-quality-scanner/scripts/scan_quality.py
```

## 2. What the Scanner Enforces
1. **Zero Hardcoded Secrets**:
   - Flags AWS keys, GitHub PATs (`ghp_...`), private key blocks (`BEGIN PRIVATE KEY`), and hardcoded bearer tokens.
2. **One-Directional Layered Architecture (`routes/ -> services/ -> db/`)**:
   - Flags any file in `app/routes/*.py` that imports `sqlite3` or calls `database.connect()` / `.execute()` directly.
3. **Dangerous Execution & DOM XSS Sinks**:
   - Python: flags `eval()`, `exec()`, `pickle.loads()`, `yaml.load()` without `SafeLoader`, and `subprocess` calls with `shell=True`.
   - JavaScript: flags unguarded `.innerHTML =` assignments that do not use static templates, `renderMarkdown()`, or `I.<icon>`.
4. **Complexity & Maintainability Budgets**:
   - Flags Python functions longer than `85` lines or with deep nesting (`> 5` levels) and modules exceeding size guidelines so code stays maintainable for 10+ years.
