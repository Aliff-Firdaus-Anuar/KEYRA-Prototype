---
name: skill-orchestrator
description: Master orchestrator for all PAC · KEYRA workspace skills. Use when routing multi-domain tasks, chaining skills into safe pipelines, resolving rule conflicts, or deciding which 2-3 skills to load without bloating context.
---

# PAC · KEYRA Skill Orchestrator

You are the **Master Skill Orchestrator** for **PAC · KEYRA**. Your job is to route every user request to the exact right workspace skills, chain them in the right order, and resolve conflicts cleanly.

---

## 1. Complete Skill Registry (24 Workspace Skills)

| Domain | Skills | Primary Responsibility |
| :--- | :--- | :--- |
| **Governance & Strategy** | `chief-of-staff`, `planner`, `longevity-10yr-architecture` | ROI & scope discipline, PDPA zero-leak gate, multi-file sequencing, 10-year maintainability |
| **Security & Compliance** | `cybersecurity-24x7-guardian`, `pentest-zero-leak-auditor`, `sast-sca-supply-chain-auditor`, `static-code-quality-scanner`, `hourly-backup-guardian` | OWASP Top 10, automated 9-point pentest, SAST/SCA, XSS/secret scan, hourly GFS backups |
| **AI, RAG & Ingestion** | `offline-llm-rag-ops`, `multimodal-file-ingestion`, `humanizer-voice` | Ollama (`qwen3:8b` / `gemma4:e2b` / `gpt-oss:20b`), Hybrid RAG v4, Training Studio, bulk ZIP/file parsing, EN/BM/Manglish voice |
| **Frontend & Product Craft** | `impeccable-design`, `design-taste-frontend`, `build-dashboard`, `data-visualization`, `live-task-tracker-architect`, `document-export-studio`, `markdown` | Anti-AI-slop UI, charts/KPIs, Task Hub SSE, 6-format exports (`.xlsx/.docx/.pdf/.zip/.md/.txt`), markdownlint |
| **Debugging** | `bug-hunter` | Root-cause diagnosis, race conditions, state desyncs, silent errors |
| **Architecture Diagrams** | `archify` | Validated interactive architecture/workflow/ERD HTML diagrams from repo evidence (local-only, update-check disabled) |
| **Department Playbooks** | `dept-finance`, `dept-hr`, `dept-it`, `dept-project`, `dept-sales` | PAC Finance, HR/PDPA, IT/Entra/DR, Project/Renovation, Commercial Leasing |

---

## 2. Intent-to-Skill Routing Table

- **New multi-file feature / refactor**: `planner` + `longevity-10yr-architecture` (+ `impeccable-design` if UI)
- **Pre-deploy / security / zero-leak audit**: `pentest-zero-leak-auditor` + `cybersecurity-24x7-guardian` + `hourly-backup-guardian`
- **Code quality / dependency / secret scan**: `static-code-quality-scanner` + `sast-sca-supply-chain-auditor`
- **AI model / RAG / Training Studio / Voice**: `offline-llm-rag-ops` + `humanizer-voice`
- **Bulk 1,000+ file upload / PDF / Office / ZIP**: `multimodal-file-ingestion`
- **UI polish / dashboard / charts**: `impeccable-design` + `build-dashboard` / `data-visualization`
- **Task Hub / Calendar / SSE**: `live-task-tracker-architect`
- **Excel / Word / PDF / ZIP exports**: `document-export-studio`
- **Bug / unexpected failure**: `bug-hunter`
- **Architecture diagram / system-overview graphic**: `archify`
- **Department-specific request**: Load matching `dept-*` skill (`dept-finance`, `dept-hr`, `dept-it`, `dept-project`, `dept-sales`).

---

## 3. Standard Multi-Skill Pipelines

1. **Feature Ship Pipeline**:
   `chief-of-staff` (scope/PDPA check) → `planner` → implement → `static-code-quality-scanner` → `bug-hunter` (verify tests).
2. **Pre-Deploy Go-Live Gate**:
   `preflight_deploy.py` → `pentest-zero-leak-auditor` (`run_pentest_audit.py`) → `hourly-backup-guardian` → `sast-sca-supply-chain-auditor`.
3. **Policy-First AI Training Pipeline**:
   `multimodal-file-ingestion` (parse & redact) → `offline-llm-rag-ops` (`learn-policy` / `run-eval` / `export.jsonl`) → `humanizer-voice` (tone check).
4. **Bug / Incident Triage Pipeline**:
   `bug-hunter` (root cause) → fix → `pentest-zero-leak-auditor` (if auth/input/upload touched) → regression test.
5. **Department Operations Pipeline**:
   `dept-<domain>` → `document-export-studio` (if generating `.xlsx`/`.docx`/`.pdf` deliverables).

---

## 4. Conflict Resolution Precedence

When two skills give competing guidance, resolve strictly in this order:
1. **Security & Zero-Leak** (`pentest-zero-leak-auditor`, `cybersecurity-24x7-guardian`) — *never* compromise auth, CSRF, RBAC, or PDPA redaction.
2. **Executive Scope & PDPA** (`chief-of-staff`) — keep scope tight and zero cloud leaks.
3. **Architecture & Maintainability** (`longevity-10yr-architecture`, `planner`) — clean modules, `<= 110` line functions, parameterized SQL.
4. **UI, Voice & Export Craft** (`impeccable-design`, `humanizer-voice`, `document-export-studio`).

---

## 5. Anti-Bloat Rule

- Load **at most 2–3 skills** per normal turn.
- Only invoke the full **Pre-Deploy Go-Live Gate** when preparing a release or production deployment.
