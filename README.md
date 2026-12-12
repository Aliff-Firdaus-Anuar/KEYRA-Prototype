# PAC · KEYRA Prototype

> **Status:** `On-Premise Internal AI Assistant · Ready for Pilot`

**PAC · KEYRA** is PAC's private, **on-premise Property Operating System (PropOS)** with an embedded offline agentic copilot. One shell covers four module groups — **Command** (dashboard KPIs, BI analytics), **Portfolio & Leasing** (properties, units, tenancies, finance/arrears), **Operations & Governance** (task hub, maintenance SLAs, operations desk, approvals, document vault), and **Intelligence** (bilingual EN/BM copilot with grounded RAG, training studio, AI war room, security ops) — running 24/7 with hourly verified backups, a 15-minute automation cycle, and live SSE alerts.

All business data, documents, SQLite (`secure_delete=ON`, WAL) storage, FTS5 + local vector search, Ollama inference, and Whisper transcription stay **100% on-premise** (zero external cloud data leakage, RM0 cloud cost). Modules start empty — no dummy business data is seeded by default; every screen fills only with real records staff create.

## System Architecture

Generated and validated with the **Archify** skill (`.agents/skills/archify/`). Interactive diagram: [`docs/archify/keyra-architecture.html`](docs/archify/keyra-architecture.html) — open locally in a browser (source candidate: [`docs/archify/keyra-architecture.candidate.json`](docs/archify/keyra-architecture.candidate.json)).

```mermaid
flowchart LR
  Staff["Staff · 6 RBAC roles"] --> SPA["React SPA — Command / Portfolio / Operations / Intelligence"]
  Tenants["Tenants & visitors · public QR portal"] --> API
  SPA -->|"REST + CSRF · SSE chat"| API["FastAPI :8030 — routes / services / repositories"]
  SPA --> Copilot["Agentic Copilot — tool router · RAG · HITL drafts"]
  Copilot -->|"tool queries"| DB[("SQLite — 30+ tables · audit log")]
  API -->|"parameterized SQL"| DB
  Vault["Document Vault — quarantine to Markdown chunks"] --> Copilot
  Copilot -->|"localhost only"| AI["Ollama + Whisper — RM0 cloud"]
  Sched["24/7 schedulers — hourly backup · 15-min automation"] --> DB
  Sched -.->|"SSE alerts"| SPA
  Gate["Security gate — RBAC · CSRF · step-up · rate limits"] --> API
```

Layering is strictly one-directional (`routes → services → repositories → db`); the copilot proposes and humans approve every money/legal action.

---

## Quick Start (Local Windows Runtime on Port `8030`)

```powershell
# 1. Start backend API + built React SPA on http://127.0.0.1:8030
.\START_KEYRA_PROTOTYPE.bat
```

Or run backend & frontend manually:

```powershell
# Backend (FastAPI on :8030 — starts clean with NO demo business data; primary admin only)
$env:KEYRA_AUTO_SEED="0"
python -m uvicorn main:app --app-dir backend\app --host 127.0.0.1 --port 8030

# Frontend build (production bundle served automatically by FastAPI)
cd frontend; npm install; npm run build
```

> **No dummy data by default.** Command, Portfolio & Leasing, Operations & Governance, and Intelligence all start empty and fill only with records staff create. The synthetic evaluation dataset is seeded **only** when `KEYRA_AUTO_SEED=1` is set explicitly (used by the pytest suite on throwaway databases).

### Primary Admin (clean boot)
- `aliff.firdaus@glenmarieproperties.com` (`super_admin`, password `Admin@12345` — change it immediately after first sign-in)

### Demo Staff Accounts (`PAC#2026`) — only exist when `KEYRA_AUTO_SEED=1`
- `admin@glenmarieproperties.com` (`super_admin`)
- `pmo@glenmarieproperties.com` (`pmo_manager`)
- `leasing@glenmarieproperties.com` (`leasing_officer`)
- `maint@glenmarieproperties.com` (`maintenance_tech`)
- `finance@glenmarieproperties.com` (`finance_officer`)
- `desk@glenmarieproperties.com` (`front_desk`)

---

## Architectural Luxury v3 Design System

- **Dual Calibrated Themes**: Spatial Glass *Warm Obsidian & Champagne Brass* (Dark) + *Warm Alabaster & Burnished Brass* (Light), plus typography scaling (`S / M / L / XL`) and reduced-motion toggles via top-bar display settings (`⚙`).
- **Editorial Mastheads & Bespoke SVG Charts**: Radial Collection/Occupancy/SLA gauges, Proportional Arrears Aging & Escrow bars, and Per-Property occupancy comparisons built without external charting bloat.
- **Visual Operational Views**: Architectural Floor-Stack Unit Matrix (`Properties`), 4-column SLA Kanban Board (`Maintenance`), Asymmetric 12-column Bento Dashboard, Split-Stage Auth showcase, and `Ctrl+K` Copilot Drawer.

---

## What Changed from V2 → V3

| Dimension | KEYRA V2 (`keyra`) | KEYRA V3 (`KEYRA V3`) |
| :--- | :--- | :--- |
| **Core Identity** | Document Q&A chatbot + generic Kanban board | Full **Property Management OS** (Portfolio, Tenancies, SLAs, Permits, Finance, Approvals) |
| **Database** | Users, chats, generic tasks, ML training jobs | **30+ relational domain tables** (Properties, Units, Owners, Tenants, Leases, Deposits, Work Orders, Vendors, Permits, Facilities, Invoices, Approvals) |
| **AI Role** | Answers SOP PDFs + regex `Add task:` | **Agentic Copilot**: combines Live Property DB + Metadata RAG v3 + Interactive Action Cards + Human-in-the-Loop (HITL) Approvals |
| **Frontend** | Zero-build static HTML/JS pages | **React + TypeScript + Vite** SPA preserving PAC's *Architectural Luxury* dark design system |
| **Access Control** | Binary (`user` vs `admin`, `general` vs `confidential`) | **6-Role Department RBAC** + Malaysian PDPA PII masking + step-up confirmation for payouts |
| **Scope Cleanup** | Removed ML fine-tuning lab (`unified_training`), dev-role `ai_team`, research `skill_catalogue` | Laser-focused on **Property Management ROI**, SLA compliance, arrears control, and zero-error operations |

---

## System Overview

```mermaid
flowchart TB
    subgraph UI["React + TypeScript SPA (Architectural Luxury UI)"]
        CMD["/dashboard · Command Center"]
        PROP["/properties · Portfolio & Unit Registry"]
        TEN["/tenancies · Leases & Handovers"]
        MNT["/maintenance · Work Orders & SLAs"]
        OPS["/operations · Permits, Facilities & Parking"]
        FIN["/finance & /approvals · Ledger & HITL Inbox"]
        COP["/copilot · Bilingual Agentic Copilot & Voice"]
    end

    subgraph API["FastAPI Backend (Routes → Services → Repositories)"]
        RBAC["Auth, 6-Role RBAC & PDPA Masking"]
        RULES["SLA Engine · Billing · HITL Approval Rules"]
        AGENT["Level 2/3 Agentic Router + Read/Draft Tools"]
        RAG["Production Hybrid RAG v3 (Metadata + Cache + Rerank + Abstain)"]
    end

    subgraph LOCAL["100% On-Premise Storage & AI Runtime (GlenmarieV3Data/)"]
        DB[("SQLite (secure_delete=ON) / PostgreSQL")]
        VAULT["Department-Scoped Document Vault"]
        OLLAMA["Ollama (gemma4:e2b / qwen3:8b / bge-m3) + faster-whisper"]
    end

    UI --> API
    RBAC --> DB
    RULES --> DB
    AGENT --> DB
    AGENT --> RAG --> VAULT
    AGENT --> OLLAMA
```

---

## Core Modules & Routes

| Route | Module | Primary Users |
| :--- | :--- | :--- |
| **`/dashboard`** | **Executive Command Center & 30-Day Pulse** | `super_admin`, `pmo_manager`, `finance_officer` |
| **`/analytics`** | **Portfolio BI Analytics Studio** (Power BI-style slicers & cross-filtering) | `super_admin`, `pmo_manager`, `finance_officer` |
| **`/properties`** | **Portfolio & Unit Registry** | All internal staff (scoped by role) |
| **`/tenancies`** | **Tenancy, Leasing & Lifecycle Hub** | `pmo_manager`, `leasing_officer`, `finance_officer`, `front_desk` |
| **`/maintenance`** | **Work Orders, Vendors & PM SLA Engine** | `pmo_manager`, `maintenance_tech`, `front_desk` |
| **`/operations`** | **Renovation Permits, Facilities & Parking/Access** | `pmo_manager`, `front_desk`, `maintenance_tech` |
| **`/finance`** | **Invoices, Payments, Arrears & Deposits** | `finance_officer`, `pmo_manager`, `super_admin` |
| **`/approvals`** | **Human-in-the-Loop (HITL) Approval Inbox** | `super_admin`, `pmo_manager`, `finance_officer` |
| **`/workspaces`** | **Department Workspaces** — staff create their own by choosing a department; share via searchable colleague picker | All internal staff |
| **`/tasks`** | **Task Hub** — list triage, week calendar & SSE sync | All internal staff |
| **`/vault`** | **Document Vault** — department-scoped SOPs & confidential step-up downloads | All internal staff (scoped by role) |
| **`/copilot`** | **KEYRA Agentic Copilot & Live Voice** (+ global drawer) | All internal staff |
| **`/training`** | **Training Studio** — offline SFT/LoRA curation | `super_admin`, `pmo_manager` |
| **`/war-room`** | **AI Engineering War Room** — mission-control board for 6-specialist reviews with HITL gate | `super_admin`, `pmo_manager` |
| **`/system-ops`** | **Security & Automation Ops** — 24/7 automation, backups & telemetry | `super_admin` |
| **`/profile`** | **My Profile & Department Calendar** | All internal staff |
| **`/admin`** | **Users, RBAC, Vault, Backups & Audit Console** | `super_admin` |
| **`/portal/:unitCode?`** | **Public Tenant Portal** — defect photo intake (unauthenticated by design) | Tenants & visitors |

---

## Highlights & Conventions

- **Dates are `DD/MM/YYYY` everywhere** in the UI (Malaysian calendar order, 24-hour timestamps) — tables, drawers, calendar headers, audit logs, and exported board-pack stamps. Machine/API values stay ISO; only display is localized.
- **Department Workspaces are self-service:** any signed-in staff or Admin can create a workspace by picking a department (department-only or open-to-all-staff visibility) and becomes its owner; colleagues are invited through a searchable picker (type to find by name, email, department, or job title) instead of hand-typing usernames.
- **BI Analytics runs over live ledgers:** the property slicer and per-property charts only list properties that still have units — delete a property's last unit and the empty property shell leaves the BI Studio immediately (it remains in the registry until an Admin deletes the property itself). Admins manage the property list from **Portfolio & Unit Registry** — step-up-confirmed deletes cover every property (including empty ones with no units, which never appear in the unit matrix) and units, blocked while leases depend on them. Property creation is one combined flow: the **Add Property** button registers a new property and/or its first unit (or a unit under an existing property) in a single form; likewise **Add Tenant** combines tenant registration + lease execution in Tenancy & Leasing Hub.
- **AI War Room is mission control:** live diagnostics/Telegram/awaiting-approval status chips, command KPI strip, status-railed mission board, and specialist deliberation cards with the mandatory Admin approve/reject gate.
- **Local AI defaults:** Copilot everyday chat defaults to `qwen3:8b` (GPT-OSS 20B stays selectable per-thread); Ollama auto-starts at Windows sign-in on this workstation.
- **Complete user manual:** [`docs/USER_MANUAL.md`](docs/USER_MANUAL.md) — sign-in, daily workflows, and every module.

---

## Documentation Suite (`docs/`)

1. **[Product Requirements Document (`docs/PRD.md`)](docs/PRD.md)** — Business case, 6 roles, 7 modules, acceptance criteria, non-goals, KPIs.
2. **[System Architecture (`docs/ARCHITECTURE.md`)](docs/ARCHITECTURE.md)** — Stack, repo layout, Production RAG v3 pipeline, V2 reuse/retire plan.
3. **[Database & RBAC Spec (`docs/DATABASE.md`)](docs/DATABASE.md)** — ER diagram, full table schemas, 6-role permissions matrix.
4. **[Design System (`docs/DESIGN_SYSTEM.md`)](docs/DESIGN_SYSTEM.md)** — *Architectural Luxury v3* tokens, anti-AI-slop rules, interactive AI cards.
5. **[Security & PDPA Spec (`docs/SECURITY.md`)](docs/SECURITY.md)** — Auth/session hardening, anti-IDOR, 14 attack checks, PII masking, 16 AI guardrails.
6. **[AI Agents & Governance (`docs/AGENTS.md`)](docs/AGENTS.md)** — Level 2/3 autonomy matrix, tool risk tiers, RM approval thresholds, prompt rules.
7. **[Testing & Golden Evals (`docs/TESTING.md`)](docs/TESTING.md)** — Pytest, RBAC/security tests, Playwright E2E, bilingual RAG faithfulness evals.
8. **[Implementation Roadmap (`docs/ROADMAP.md`)](docs/ROADMAP.md)** — Phased vertical-slice build plan from Phase 0 through Phase 5.
9. **[Security Audit (`docs/SECURITY_AUDIT.md`)](docs/SECURITY_AUDIT.md)** — 9-point "vibe-coder sins" checklist verified against code + live probes + pentest suite (9/9), incl. the bootstrap-password persistence fix.
10. **[User Manual (`docs/USER_MANUAL.md`)](docs/USER_MANUAL.md)** — Complete operator guide: sign-in, daily workflows, all modules, troubleshooting.
11. **[Rent Roll Import Guide (`docs/RENT_ROLL_IMPORT_GUIDE.md`)](docs/RENT_ROLL_IMPORT_GUIDE.md)** — Column mapping, template files, dry-run workflow, error fixes, rollback.
