# Implementation Roadmap (`docs/ROADMAP.md`)

> **Delivery Strategy:** Build in atomic, verified vertical slices. Every phase ends with passing automated tests, type checks, and a usable end-to-end capability.

---

## Phase 0 — Docs-First Foundation & Governance *(Current)*
- **Deliverables:** `.gitignore`, `.env.example`, `CLAUDE.md`, `README.md`, and complete `docs/` suite (`PRD`, `ARCHITECTURE`, `DATABASE`, `DESIGN_SYSTEM`, `SECURITY`, `AGENTS`, `TESTING`, `ROADMAP`).
- **Definition of Done (DoD):** All specifications reviewed and approved before scaffolding application code.

---

## Phase 1 — Core Platform, 6-Role RBAC, Portfolio & Tenancy Hub
- **Backend Slices:**
  - Project scaffold (`backend/`), `config.py` (`GlenmarieV3Data/` isolation), SQLite `PRAGMA secure_delete = ON` schema & migrations.
  - Auth & 6-role RBAC (`super_admin`, `pmo_manager`, `leasing_officer`, `maintenance_tech`, `finance_officer`, `front_desk`), PBKDF2-SHA256, lockouts, step-up re-auth, `audit_log`.
  - Portfolio & Unit 360° APIs (`properties`, `units`, `owners`) + `.xlsx`/`.csv` rent-roll importer.
  - Tenancy Hub APIs (`tenants` with PDPA NRIC/SSM/bank encryption & masking, `leases`, auto-seeded 6-step `lease_checklists`, `deposit_ledger`, `lease_notices` with 90d renewal / 60d notice / 30d refund triggers).
- **Frontend Slices:**
  - React + TypeScript + Vite scaffold with *Architectural Luxury v3* tokens (`#0b0c0f` / `#d4a24c` / `#63aee8`), role-aware shell, login & admin user approval console.
  - `/properties` grid + **Unit 360° Drawer**.
  - `/tenancies` lease directory, onboarding checklist tracker, notice workflow, and PDPA-masked detail view with audited reveal.
- **DoD:** `pytest` (auth, RBAC negative matrix, anti-IDOR, lease/deposit math) + `tsc --noEmit` + `npm run build` + Playwright smoke for login → Unit 360° → Lease creation.

---

## Phase 2 — Maintenance SLA Engine, Vendors & Operations Desk
- **Backend Slices:**
  - `vendors` directory & approved trade lookup.
  - `work_orders` + Glenmarie SLA engine (`Emergency 4h`, `Urgent 24h`, `Normal 3 working days`), responsibility tagging (`landlord`/`tenant`/`common_area`), comment timeline, recurring `pm_schedules` auto-spawner.
  - Operations Desk APIs: `renovation_permits` (6-step workflow, RM3,000 deposit, RM200 admin fee, RM500 penalties), `facilities` & conflict-free `facility_bookings`, `parking_access_passes` (RM220/RM120/RM80, RM60 RFID, EV logs, RM30 lost penalty).
- **Frontend Slices:**
  - `/maintenance` board & triage table with live SLA countdown badges, vendor picker, and PM schedule calendar/list.
  - `/operations` tabs for Renovation Permits, Facility Calendar/Bookings, and Parking/RFID Registry.
- **DoD:** Server-side double-booking prevention tests, SLA timer & PM respawn unit tests, zero client-side fee tampering tests, Playwright E2E for work orders & facility booking.

---

## Phase 3 — Finance Ledger, HITL Approval Inbox & Command Center
- **Backend Slices:**
  - `invoices` & `payments` append-only ledger, 30/60/90+ day arrears aging engine, late-interest calculation, deposit deduction & refund workflow.
  - `approval_rules` & `approval_requests` HITL queue (vendor spend `> RM500`, deposit refunds, fee waivers, lease terminations/sublets, step-up re-auth for payouts).
  - Executive KPI aggregation service (`/api/dashboard`), formula-safe `.xlsx` & `.pdf` Board Pack exporters, and automated GFS SHA-256 backup/restore service.
- **Frontend Slices:**
  - `/finance` ledger, invoice generator, payment recording modal, arrears aging view.
  - `/approvals` HITL Approval Inbox with pending count badge in nav and step-up confirmation modal.
  - `/dashboard` Executive Command Center (KPI strip, Chart.js/Recharts visuals paired with `.data-table`, 30-day & weekly brief panel).
  - `/admin` system health, backup/restore, and audit log viewer.
- **DoD:** Financial idempotency & negative-amount rejection tests, step-up auth enforcement tests, formula-injection Excel tests, Playwright E2E for invoice → payment → approval payout.

---

## Phase 4 — KEYRA Agentic Copilot v3 & Production RAG
- **Backend Slices:**
  - DB-backed `documents` & `document_chunks` (FTS5 + `bge-m3` vectors), async ingestion + selective OCR, metadata pre-filtering, `rag_cache` invalidation, optional local reranker, and abstention gate.
  - Confidential Policy Vault (30-min unlock, `super_admin` only).
  - **Policy Learning Studio:** one-click official policy ingestion (`learn-policy`) with authoritative ranking, automatic supersede of outdated policy versions + their distilled Q&A, clause/table distillation, and a mastery self-test scorecard.
  - Agentic Copilot router (`app/agents/`): read-only SQL tools (`get_unit_360`, `query_lease_expiries`, `query_sla_status`), Level 2 draft tools (`extract_lease_pdf`, `triage_defect_photo` via VLM, `draft_bilingual_notice` EN/BM), PII redaction guardrails, and `agent_runs` logging.
  - Offline `faster-whisper` Live Voice & attachment intake + upgraded local MCP server (`app/mcp/`).
- **Frontend Slices:**
  - Global Copilot Slide-Over Drawer (`Ctrl+K`) + `/copilot` workspace rendering typed **Interactive AI Cards** (`Unit360Card`, `SlaStatusCard`, `DepositRefundCard`, `ApprovalGateCard`, `DraftNoticeCard`) + `[1]` passage citation viewer + Voice mode.
- **DoD:** Bilingual Golden Eval suite passing (`>= 0.90` faithfulness, `>= 0.95` abstention precision, `100%` RBAC chunk isolation, `0` PII/prompt-injection leaks).

---

## Phase 5 — Optional External Expansions *(Post-V1)*
- **External Calendar Sync:** Removed/deferred — no Microsoft 365/Outlook sync. Tasks export generic local `.ics` files only; any future sync must be designed separately.
- **Admin Digests:** Optional SMTP daily SLA/arrears digests & redacted Telegram alerts.
- **External Intake & Portals:** Sandboxed Tenant/Owner Self-Service Portal and WhatsApp/Telegram intake bot (restricted to public FAQs + draft ticket creation, never direct DB writes).
