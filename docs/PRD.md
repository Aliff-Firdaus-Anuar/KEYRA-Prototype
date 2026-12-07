# Product Requirements Document (`docs/PRD.md`)

> **Product:** KEYRA V3 — Glenmarie Property Operating System (PropOS)  
> **Organization:** Glenmarie Property Group (Malaysia · Currency: `RM` / MYR · Languages: `EN` & `BM`)  
> **Deployment:** 100% On-Premise Local Server (`RM 0/month` cloud AI cost)

---

## 01 Overview & Business Value

KEYRA V2 proved that local bilingual AI can answer questions from Glenmarie's SOPs safely. However, property teams still spend hours hunting across spreadsheets, email threads, and PDFs for live unit status, tenancy expiry dates, deposit balances, renovation permits, maintenance SLAs, and rent arrears.

**KEYRA V3 solves this by becoming the company's single operational source of truth.** Instead of a standalone chatbot bolted onto a generic task board, KEYRA V3 unifies **7 Property Management modules** over one relational database and embeds a **Level 2/3 Agentic Copilot** directly into daily staff workflows:

- **Zero Missed Deadlines:** Automated 90-day renewal alerts, 60-day termination tracking, 30-day deposit refund SLAs, and 4h/24h/3-day maintenance SLA timers.
- **Controlled Financial Governance:** Server-verified RM fees, 30/60/90+ day arrears aging, and a Human-in-the-Loop (HITL) Approval Inbox for deposit refunds, fee waivers, and vendor jobs above RM500.
- **Compounding AI Value:** Staff ask compound questions (*"Check Unit B-08-02's arrears, deposit, and draft a Bahasa Melayu notice citing our Tenancy SOP"*) and receive interactive, grounded action cards.

---

## 02 Target Users & 6 RBAC Roles (V1 Internal Staff Portal)

| Role Key | Display Role | Primary Responsibilities |
| :--- | :--- | :--- |
| `super_admin` | **Super Admin / Director** | Full system access, user approval, RBAC, Confidential Vault, step-up payout approvals, backups, audit logs |
| `pmo_manager` | **PMO Manager** | Oversees buildings, leases, maintenance SLAs, renovation permits, vendor approvals, operational reports & KPIs |
| `leasing_officer` | **Leasing Officer** | Manages units, owners, tenants, lease onboarding/renewals/notices, viewing schedules, PDF lease extraction |
| `maintenance_tech` | **Maintenance / Tech** | Executes work orders, uploads defect photos, updates SLA progress, completes Preventive Maintenance (PM) checklists |
| `finance_officer` | **Finance Officer** | Manages rent/service-charge invoices, records payments, tracks arrears aging, computes deposit deductions & refunds |
| `front_desk` | **Front Desk / Admin** | Handles facility bookings, visitor passes, season parking/RFID cards, and intake of tenant maintenance/inquiry tickets |

---

## 03 Core Modules & Acceptance Criteria

### Module 1: Portfolio & Unit 360° Registry (`/properties`)
- **Hierarchy:** `Property / Building` → `Floor / Zone` → `Unit` (Commercial, Retail, Residential, Parking Bay, Common Facility).
- **Live Unit Status:** `Occupied`, `Vacant`, `Expiring ≤90d`, `Renovation`, `Maintenance`.
- **Unit 360° Drawer:** Clicking any unit opens a unified timeline showing current owner, active tenant & lease, security/utility/renovation deposits held, assigned parking/RFID passes, open work orders, permits, and linked contracts.
- **Bulk Onboarding:** Import existing unit lists and rent rolls from `.xlsx` / `.csv` with preview validation.
- **Acceptance Criteria:** Staff can locate any unit and inspect its complete tenancy, deposit, and maintenance state in ≤ 2 clicks without opening external Excel sheets.

### Module 2: Tenancy, Leasing & Lifecycle Hub (`/tenancies`)
- **Directories:** Owners and Tenants with **Malaysian PDPA PII masking** (`NRIC`, `SSM`, `bank_account` masked by default; explicit role-gated reveal logged in `audit_log`).
- **End-to-End Lease Lifecycle:**
  1. **Active Lease Creation:** Server-enforced deposit rules (default `2.0` months security deposit + `0.5` month utility deposit, configurable per contract).
  2. **6-Step Onboarding Handover Checklist:** Auto-generated per new lease (key handover, access card issuance, meter reading, defect check, house rules briefing, deposit receipt).
  3. **90-Day Renewal Alert:** Automatic dashboard alert & task creation 90 days before `end_date`.
  4. **60-Day (2-Month) Termination Notice:** Tracks written notice date, move-out inspection date, and move-out deductions.
  5. **30-Day Deposit Refund SLA:** Countdown timer from `move_out_date` to ensure refunds are settled within 30 days after inspection & deductions.
- **AI PDF Lease Extractor (Level 2):** Upload a signed Tenancy Agreement PDF → AI extracts tenant, unit, dates, monthly rent, deposits, and special clauses into structured JSON for staff review and 1-click save.
- **Acceptance Criteria:** Zero leases expire unnoticed within 90 days; every move-out generates a tracked 30-day deposit refund workflow.

### Module 3: Maintenance Work Orders, Vendors & PM SLAs (`/maintenance`)
- **Structured Work Orders:** Linked to a specific `unit_id` or `common_area`, categorized (`Plumbing`, `Electrical`, `Lift`, `Aircond`, `Civil`, `Security`, `Cleaning`), with **Landlord vs. Tenant Responsibility** tagging.
- **Glenmarie SLA Engine:**
  - `Emergency` (water leak, power trip, lift entrapment): **4 hours** response/action SLA.
  - `Urgent` (no water, aircond fault): **24 hours** SLA.
  - `Normal` (lighting, minor repairs): **3 working days** SLA.
  - Live countdown badges (`On Track`, `At Risk`, `Breached`) updated automatically.
- **Approved Vendor Directory:** Tracks company, trade specialty, 24h emergency hotline, standard callout fee (`RM`), job history, and SLA on-time completion score.
- **Preventive Maintenance (PM) Scheduler:** Auto-spawns recurring jobs (fire alarm checks, `500kVA` standby generator auto-start tests, lift servicing, rooftop water tank inspection) with SOP checklists.
- **AI Multimodal Defect Triage (VLM + RAG):** Staff attaches a defect photo or EN/BM description (e.g., *"Paip bocor Unit A-12-03"*) → AI classifies severity (`Emergency 4h`), cites Maintenance SOP on responsibility, recommends an approved vendor, and prepares a draft Work Order.
- **Acceptance Criteria:** Every work order has an active SLA timer; emergency tickets trigger immediate PMO escalation; recurring PM tasks respawn cleanly on completion.

### Module 4: Permits, Facility Bookings & Access Desk (`/operations`)
- **Renovation / Fit-Out Permits:**
  - Enforces Glenmarie's **6-step application workflow**.
  - Tracks **RM3,000** refundable renovation deposit, **RM200** non-refundable admin fee, permitted hacking/working hours, contractor passes, post-renovation inspection, and **RM500** rule-violation penalties.
- **Facility Bookings:** Supports `Function Hall`, `Meeting Pod A`, `Loading Bay`, `Gym/Pool`, and `BBQ Pavilion` with conflict-free time-slot checks, server-computed hourly/session rates, deposit hold, and visitor pass records.
- **Parking & Access Cards:**
  - Season parking tiers (`RM220` / `RM120` / `RM80` per month), RFID tags (`RM60`), EV charging bay usage logs (`11kW`, `RM1.20/kWh`), and **RM30** lost card/ticket penalty tracking.
- **Acceptance Criteria:** Double-bookings are blocked server-side; all fees and deposits are computed from DB tariffs rather than user-editable client fields.

### Module 5: Finance Ledger & HITL Approval Inbox (`/finance`, `/approvals`)
- **Invoices & Payments:** Monthly rent, service charge, utility, facility, and penalty invoices; partial/full payment recording; receipt numbering; automated **30 / 60 / 90+ day arrears aging**; configurable late-interest rules.
- **Deposit Ledger:** Separate tracking of Security, Utility, and Renovation deposits with itemized move-out deductions and net refund computation.
- **Human-in-the-Loop (HITL) Approval Inbox (`/approvals`):**
  - **Level 3 (Auto-Executed + Logged):** Routine rent reminders, SOP answers, low-risk ticket routing, checklist generation.
  - **Level 2 (Human Approval Required):** Vendor quotes/dispatches `> RM500`, **any** deposit deduction or refund payout, **any** fee/interest waiver or discount, lease renewal/termination/subletting approvals, and confidential document sharing.
  - High-risk payouts require **step-up password re-authentication** (`super_admin` / `finance_officer`).
- **Board Packs:** Formula-safe `.xlsx` and `.pdf` exports (arrears schedule, deposit liabilities, monthly collection report).
- **Acceptance Criteria:** No deposit refund, waiver, or >RM500 spend can execute without a recorded human approval and audit entry.

### Module 6: Embedded KEYRA Agentic Copilot & Production RAG v3 (`/copilot` + Drawer)
- **Always-Available Drawer + Full Workspace:** Accessible via `/copilot` or a slide-over drawer (`Ctrl+K` / header trigger) on any module, aware of the current property/unit context.
- **Unified Live DB + SOP RAG:** Answers operational questions by combining read-only structured SQL tool calls with department-scoped SOP/contract retrieval (`bge-m3` + FTS5/BM25 + metadata pre-filter + cache + reranker + abstention gate).
- **Interactive Action Cards:** Renders structured **Unit 360° Cards**, **SLA Status Cards**, **Deposit Refund Breakdowns**, **Approval Gate Cards**, and **Bilingual EN/BM Draft Notice Cards** (with `Edit / Approve / Copy / Export PDF`).
- **KEYRA Live Voice & Attachment Intake:** Preserves offline `faster-whisper` voice dictation/transcription and private per-message attachment analysis (PDF, Office docs, audio/video).
- **Scoped Local MCP Server:** Exposes least-privilege property read/draft tools and SOP search to local desktop agents.
- **Acceptance Criteria:** Answers cite `[1]` source passages or live DB records; out-of-scope queries abstain cleanly instead of hallucinating RM figures.

### Module 7: Executive Command Center & 30-Day Pulse (`/dashboard`)
- **Real Property KPIs:** Portfolio Occupancy `%`, Monthly Rent Billed vs. Collected (`RM`), Total Arrears Aging (`30/60/90+ days`), Leases Expiring (`30/60/90 days`), Maintenance SLA Compliance `%`, Open Emergency Tickets, Pending HITL Approvals, and Deposit Refunds Due `≤30d`.
- **Automated 30-Day & Weekly Executive Brief:** AI synthesizes operational metrics into a concise EN or BM executive digest (viewable on dashboard, exportable as PDF/Excel, or optionally emailed/sent as a redacted admin summary).
- **Acceptance Criteria:** Every KPI chart pairs with an accessible `.data-table` and real-time drill-down link to the underlying filtered list.

---

## 04 Explicit V1 Non-Goals

To ship real property value quickly and avoid V2's scope sprawl, **V1 explicitly excludes**:
1. **No LLM Fine-Tuning / Training Lab** (`unified_training`, Unsloth, TRL, GRPO, mergekit).
2. **No Multi-Role Software-Dev AI Team** (`ai_team` Debugger/Tester personas) or AI Research Skill Marketplace.
3. **No 40-Agent Automated Social Media Bot Farm** (TikTok/IG/YouTube content farms).
4. **No External Tenant / Owner Self-Service Portal** or **Public WhatsApp Bot** in V1 (deferred to Phase 5 once internal data, RBAC, and HITL gates are battle-tested).
5. **No Cloud LLM APIs** (OpenAI/Anthropic/Gemini API calls) — 100% local Ollama inference only.

---

## 05 Measurable Success Metrics

| Metric | Target |
| :--- | :--- |
| **Maintenance SLA Compliance** | `>= 95%` Emergency (`4h`) and `>= 90%` Urgent (`24h`) resolved within SLA |
| **Lease & Refund Timeliness** | `0` missed 90-day renewal alerts; `100%` deposit refunds processed within 30 days |
| **RAG Faithfulness (Golden Set)** | `>= 0.90` grounded accuracy across EN & BM SOP + DB queries |
| **Hallucination / Abstention** | `<= 2%` false answers on unanswerable/missing-doc queries |
| **PII & Secret Leaks** | `0` unmasked NRIC/bank leaks in logs, exports, or LLM prompts |
| **Cached FAQ Latency** | `< 2.0s` median response time for cached SOP queries |
