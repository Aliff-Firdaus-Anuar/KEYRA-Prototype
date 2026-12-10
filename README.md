# PAC · KEYRA Prototype

> **Status:** `On-Premise Internal AI Assistant · Ready for Pilot`

**PAC · KEYRA Prototype** is PAC's private, on-premise AI workplace assistant with an embedded **Bilingual EN/BM Agentic Copilot**, **Offline Hybrid RAG v4**, and a complete internal operations & task hub.

All business data, documents, SQLite (`secure_delete=ON`, WAL) storage, FTS5 + local vector search, Ollama inference, and brand assets stay **100% on-premise** (zero external cloud data leakage).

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

### Demo Staff Accounts (`Glenmarie#2026`) — only exist when `KEYRA_AUTO_SEED=1`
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
| **Frontend** | Zero-build static HTML/JS pages | **React + TypeScript + Vite** SPA preserving Glenmarie's *Architectural Luxury* dark design system |
| **Access Control** | Binary (`user` vs `admin`, `general` vs `confidential`) | **6-Role Department RBAC** + Malaysian PDPA PII masking + step-up confirmation for payouts |
| **Scope Cleanup** | Removed ML fine-tuning lab (`unified_training`), dev-role `ai_team`, research `skill_catalogue` | Laser-focused on **Property Management ROI**, SLA compliance, arrears control, and zero-error operations |

---

## System Overview

```mermaid
flowchart TB
    subgraph UI["React + TypeScript SPA (Architectural Luxury UI)"]
        CMD["/dashboard · Command Center"]
        PROP["/properties · Portfolio & Unit 360°"]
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
| **`/properties`** | **Portfolio & Unit 360° Registry** | All internal staff (scoped by role) |
| **`/tenancies`** | **Tenancy, Leasing & Lifecycle Hub** | `pmo_manager`, `leasing_officer`, `finance_officer`, `front_desk` |
| **`/maintenance`** | **Work Orders, Vendors & PM SLA Engine** | `pmo_manager`, `maintenance_tech`, `front_desk` |
| **`/operations`** | **Renovation Permits, Facilities & Parking/Access** | `pmo_manager`, `front_desk`, `maintenance_tech` |
| **`/finance`** | **Invoices, Payments, Arrears & Deposits** | `finance_officer`, `pmo_manager`, `super_admin` |
| **`/approvals`** | **Human-in-the-Loop (HITL) Approval Inbox** | `super_admin`, `pmo_manager`, `finance_officer` |
| **`/copilot`** | **KEYRA Agentic Copilot & Live Voice** (+ global drawer) | All internal staff |
| **`/admin`** | **Users, RBAC, Vault, Backups & Audit Console** | `super_admin` |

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
