# CLAUDE.md — KEYRA V3 Engineering & AI Agent Contract

> **Mandatory reading before writing or modifying any code in `d:\KEYRA V3`.**  
> KEYRA V3 is **Glenmarie Property Group's** on-premise Property Operating System (PropOS) with an embedded Level 2/3 Agentic Copilot.

---

## 1. Confirmed Tech Stack & Runtime Boundaries
- **Backend:** Python 3.14 + FastAPI + Pydantic v2 + Uvicorn
- **Database:** SQLite (`PRAGMA secure_delete = ON`, parameterized SQL only) with clean repository abstraction for PostgreSQL migration
- **Frontend:** React + TypeScript (Vite) + Tailwind CSS v4 (mapped strictly to CSS custom properties in `docs/DESIGN_SYSTEM.md`) + TanStack Query + React Router + Lucide React
- **Local AI (100% On-Premise, RM 0 cloud cost):** Ollama (`gemma4:e2b`, `qwen3:8b`, `bge-m3`, optional local reranker) + `faster-whisper` (offline voice/media)
- **Target Users (V1):** Internal Staff & Management (`super_admin`, `pmo_manager`, `leasing_officer`, `maintenance_tech`, `finance_officer`, `front_desk`)
- **Languages:** English & Bahasa Melayu (bilingual UI support, SOP RAG, and draft notices); currency in **MYR (`RM`)**.

---

## 2. Strict Backend Layering (One-Directional)
Lower layers must **never** import from higher layers:

```text
routes (HTTP/SSE, Pydantic validation, Auth & RBAC guards — ZERO SQL)
  └──► services (Business rules, SLA timers, HITL approval logic, AI routing — ZERO HTTP/Request objects)
         └──► repositories (Typed domain queries, RBAC/department scoping, audit logging)
                └──► db (SQLite/PostgreSQL connection pool, additive schema migrations)
```

---

## 3. Non-Negotiable Security & Privacy Invariants
1. **Zero Data Leakage:** All LLM inference, embeddings, VLM defect/avatar checks, and Whisper transcription run locally. Never call external LLM APIs.
2. **Protect Secrets & Company Data:** Never read, print, log, or commit `.env`, API tokens, or files inside `GlenmarieV3Data/`. All mutable data lives outside the repo.
3. **Parameterized SQL Only:** Never interpolate variables into SQL strings (`?` placeholders only).
4. **Server-Side RBAC & Anti-IDOR:** Every non-public endpoint must enforce authentication + role/department checks on every record ID. Never trust client-submitted RM prices, deposit balances, fees, or approval statuses.
5. **Content-Free Logs & PDPA Masking:** Never log user prompts, document passages, NRICs, bank account numbers, or raw transcripts. Mask PII (`NRIC`, `SSM`, `bank_account`) in UI tables and before sending context to any LLM prompt.
6. **Safe Uploads & Exports:** Validate magic bytes, inspect ZIPs for traversal/bombs, escape all rendered text (zero `dangerouslySetInnerHTML`), and prefix/type Excel cells as text so formulas never execute.
7. **Human-in-the-Loop (HITL) Financial Gate:** AI runs at **Level 2 (Draft → Human Approves)** or **Level 3 (Deterministic Rules Auto-Act)** only. Never let an AI tool execute deposit refunds, fee waivers, vendor payouts > RM500, lease terminations, or hard deletes autonomously.

---

## 4. UI Craft & Anti-AI-Slop Rules
- Follow [`docs/DESIGN_SYSTEM.md`](docs/DESIGN_SYSTEM.md) strictly: Warm Obsidian (`#0b0c0f`) + Champagne Brass (`#d4a24c`) + Architectural Sky (`#63aee8`).
- **Forbidden:** Purple/violet SaaS gradients, nested card-in-card-in-card clutter (>2 elevation layers), fake metrics, or non-tabular numbers for RM/SLA values.
- **Required:** Interactive AI action cards (Unit 360°, SLA Countdown, Draft Notice, Approval Gate) instead of walls of plain text.

---

## 5. Development Workflow & Dependency Discipline
- **Atomic Vertical Slices:** Work one scoped feature slice at a time (`plan → implement backend + tests → implement frontend → verify`). Never ask for or build the whole app in one unverified shot.
- **No Unapproved Dependencies:** Do not add npm or pip packages unless explicitly justified against [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).
- **Mandatory Verification Before Done:** Run `pytest`, `tsc --noEmit`, frontend build/tests, and security/eval checks before marking any slice complete (see [`docs/TESTING.md`](docs/TESTING.md)).

---

## 6. Specification Index (`docs/`)

| Document | Purpose |
| :--- | :--- |
| [`docs/PRD.md`](docs/PRD.md) | Business goals, 6 roles, 7 PropOS modules, acceptance criteria, non-goals, KPIs |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | System diagram, tech stack, folder structure, Production RAG v3, V2 reuse matrix |
| [`docs/DATABASE.md`](docs/DATABASE.md) | Full ER model, 30+ domain tables, 6-role RBAC matrix, storage & backup rules |
| [`docs/DESIGN_SYSTEM.md`](docs/DESIGN_SYSTEM.md) | Architectural Luxury v3 tokens, typography, motion, charts, interactive AI cards |
| [`docs/SECURITY.md`](docs/SECURITY.md) | Auth/sessions, anti-IDOR, 14 attack defenses, PDPA PII masking, 16 AI guardrails |
| [`docs/AGENTS.md`](docs/AGENTS.md) | Level 2/3 autonomy policy, tool risk registry, RM thresholds, prompt & dev rules |
| [`docs/TESTING.md`](docs/TESTING.md) | Unit/API/RBAC tests, Playwright E2E, bilingual Golden Eval suite, CI gates |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | Phased vertical-slice execution plan (Phases 0–5) with Definition of Done |
