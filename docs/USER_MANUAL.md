# PAC · KEYRA — User Manual

**KEYRA** is PAC's on-premise **Property Operating System (PropOS)** with an embedded offline AI copilot. It runs entirely inside the company network — no cloud, no external AI service, zero data leaving the building. Currency is **MYR (RM)**, and the system works in **English and Bahasa Melayu**.

Live address (this machine): `http://127.0.0.1:8030`

---

## 1. What KEYRA is

KEYRA replaces scattered spreadsheets and manual follow-ups with one system for the whole property operation:

- **Portfolio & leasing** — properties, units, owners, tenants, leases, deposits.
- **Finance** — billing, arrears aging, deposit liability, SST-aware ledgers.
- **Operations** — maintenance SLAs, renovation permits, facility bookings, access passes.
- **Governance** — human-in-the-loop approvals for money and legal decisions.
- **Knowledge** — SOP/policy documents indexed locally and answered by the AI copilot.
- **Automation (24/7)** — hourly verified backups, SLA/lease watchdog, live updates.

The **KEYRA Copilot** is an offline AI assistant grounded in *your* live records and *your* SOP documents. It drafts and recommends; a human approves anything financial or legal before it happens.

## 2. Running the system (for the machine owner)

| Piece | What it is | Auto-run? |
|---|---|---|
| KEYRA server | FastAPI app on port 8030 (`START_KEYRA_PROTOTYPE.bat`) | Start via the .bat file |
| Ollama | Local model server on port 11434 | **Yes — enabled at Windows login**, plus running now |
| Models | `qwen3:8b` (default chat), `gemma4:e2b` (fast/vision), `gpt-oss:20b` (detailed), `bge-m3` (embeddings) | Stored in `D:\OllamaModels` |

If AI answers suddenly become keyword-only, Ollama has stopped — see Troubleshooting (§11).

## 3. Sign-in, accounts and roles

- Sign-in is **local username/password** for `@glenmarieproperties.com` accounts only.
- New staff use **Request Access** on the login page; an **Admin** approves the account and assigns role + department in the **Admin Console** before sign-in works.
- Your **office location** is one of **Wisma DRB-Hicom – Level 1 to 6** (set in your Profile).

| Role | Typical use |
|---|---|
| **Admin** (`super_admin`) | Full control: users, uploads, deletes, confidential vault, backups |
| **PMO Manager** | Portfolio oversight, approvals, reporting |
| **Leasing Officer** | Units, tenancies, lease lifecycle |
| **Maintenance Tech** | Work orders, SLA jobs |
| **Finance Officer** | Billing, arrears, deposits, finance reports |
| **Front Desk** | Operations desk, visitors, bookings, tasks |

Some pages are role-restricted (Finance/BI for finance roles; War Room, Security & AI Ops and Admin Console for Admin; approval decisions by finance/PMO/Admin by amount threshold).

## 4. Daily workflow (typical day)

1. Sign in → **Dashboard** shows rent roll, occupancy, expiring leases, overdue tasks and alerts.
2. Ask **KEYRA Copilot** anything (“Which units are expiring within 90 days?”, “What is the renovation deposit rule?”) — in English or Bahasa Melayu.
3. Work your **Task Hub** (Kanban / list / week calendar); capture tasks with shortcuts (§6.9).
4. Clear the **Approval Inbox** (vendor spend, fee waivers, refunds, terminations need a human decision).
5. Update records as things change: work order done → unit status → lease signed → invoice issued.
6. Admin uploads new SOPs/policies to the **Vault** so Copilot answers stay current.

## 5. Module guide

### 5.1 Dashboard (`/dashboard`)
Executive overview: total properties/units, occupancy %, active leases, monthly rent roll (RM), leases expiring ≤ 90 days, incomplete handovers, deposit refunds due, deposits held, and the live alerts feed (overdue tasks, upcoming meetings, SLA breaches). All numbers are live from the database.

### 5.2 BI Analytics Studio (`/analytics`) — Finance roles
Interactive charts over the live ledgers: rent roll by property, arrears aging buckets (current / 31–60 / 61–90 / >90 days), occupancy and expiry trends. Use filters to cross-examine.

### 5.3 Properties & Units (`/properties`)
- **Floor Matrix** view: one tile per unit, colour-coded by occupancy status, grouped by property. Click a tile for **Unit 360°**.
- **Table** view: searchable/sortable list (search by unit code, property, tenant).
- **Filters:** property, occupancy status.
- **Add Unit** (Admin, PMO, Leasing): register a unit under an existing property with code, area, rent, service charge, owner. (Properties are provisioned by your system administrator outside this screen — there is no Add Property button.)
- **Import Rent Roll** (Admin): upload an Excel/CSV rent roll (dry-run preview, then commit).
- **Delete Property / Delete Unit** (Admin only, password step-up confirmed): permanent; blocked automatically while leases or other records still reference the unit/property. The **All Properties · Admin** list shows every property — including empty ones with no units — each with its own Delete button.
- **Unit 360° drawer:** lease, tenant, deposit summary, notices, work orders, permits and access passes for one unit in a single view.

### 5.4 Tenancies & Leases (`/tenancies`)
Full lease lifecycle: create lease (deposits calculated automatically — security + utility per policy), 6-step onboarding/handover checklist, notices (including 60-day termination → 30-day refund flow), deposit ledger per lease, PDPA-masked tenant identity numbers. Double-leasing the same unit is blocked (409).

### 5.5 Finance & Arrears (`/finance`) — Finance roles
Billing ledger and arrears: invoices per lease/period (idempotent monthly billing — re-runs don't double-bill), payments, arrears aging buckets, deposit liability balances, and SST handling. Amounts are always computed from ledger tables, never estimated.

### 5.6 Maintenance & SLAs (`/maintenance`)
Work orders with priority and SLA timers (state, open, in-progress, resolved, overdue escalation). Technicians update progress; the 24/7 watchdog auto-creates tasks for breached SLAs.

### 5.7 Operations Desk (`/operations`) & Department Workspaces (`/workspaces`)
Operations Desk covers concierge/access work: renovation fit-out permits, facility bookings, parking/access passes, visitor pre-registration. Department Workspaces are six collaboration boards (Management, PMO, Leasing, Maintenance, Finance, HR & Admin + announcements) for department posts and briefings.

### 5.8 Approval Inbox (`/approvals`)
Human-in-the-loop governance. Copilot and workflows *draft*; humans decide:
- Vendor spend ≤ RM 2,000 — PMO/Admin approval; above RM 2,000 — Admin step-up.
- Fee waivers, deposit refunds, lease terminations — finance/PMO/Admin by threshold.
No money movement or termination happens without a recorded human approval.

### 5.9 Task Hub & Meetings (`/tasks`)
Personal/team task board with three views (Kanban, List Triage, Week Calendar) and real-time SSE sync (changes appear instantly for everyone). Capture tasks with smart shortcuts in one line:

```
Fix lobby leak #maintenance !high @tomorrow ~weekly unit:A-12-08
#category  !priority (low/medium/high/urgent)  @due date  ~repeat  unit:CODE
```

Meetings scheduled in tasks can be exported as a generic **.ics** calendar file (works with any calendar app — KEYRA itself never syncs to Outlook/Microsoft 365).

### 5.10 Document Vault & Export Studio (`/vault`)
The knowledge base behind Copilot:
- **Uploads are Admin-only** (single file, ZIP bulk up to 2,500 files/batch, chat uploads, rent-roll import).
- Access tiers: company-wide, department, and **Admin Confidential**. Confidential files demand a fresh password step-up every time you preview or download — even for Admins.
- Files are converted to searchable text and indexed (FTS + local embeddings) for Copilot.
- **Export Studio:** generate formula-safe Excel/Word/PDF reports (cells are text-typed so formulas from data can never execute).

### 5.11 KEYRA Copilot (`/copilot`, floating panel everywhere)
Your offline AI assistant. Modes (top of the panel):

| Mode | Model | Use it for |
|---|---|---|
| **Everyday** (default) | Qwen 3 8B | Balanced EN/BM reasoning, default for most questions |
| **Fast** | Gemma 4 E2B | Quick questions, vision/photo checks |
| **Detailed · Slower** | GPT-OSS 20B | Thorough analysis, long summaries |
| **Offline Mode** | No LLM | Direct SOP + live-ledger lookup, instant, no model wait |

Examples that work well: “Which leases expire in 90 days?”, “Unit 360 for A-12-08”, “Berapa deposit renovasi?” (BM), “Show overdue maintenance”), draft-notice and approval-card actions. Answers show which source documents were used (Admins see filenames/citations; other staff see grounded answers without source files). If nothing reliable matches, Copilot **abstains** instead of inventing an answer. You can also **teach** Copilot a corrected answer (Admin/PMO approval queues it into the knowledge base), upload a file in chat (Admin), or use **voice** input (Admin).

### 5.12 AI Training Studio (`/training`)
Curated learning: review suggested Q&A pairs from real questions, approve corrections, and index policy documents (“learn policy”). Approved knowledge is indexed immediately into Offline Mode search.

### 5.13 AI War Room (`/war-room`) — Admin
Multi-specialist AI missions (security, ops, finance angles) that produce findings and draft actions; execution still passes the HITL gate. Includes the ops notification feed.

### 5.14 Security & AI Ops (`/system-ops`) — Admin
24/7 monitor: hourly SHA-256-verified backup status (create/verify snapshots), automation watchdog status and manual cycle run, service diagnostics (database, vault, scheduler, SSE health), and security telemetry. The watchdog runs every 15 minutes: SLA-breach tasks, expiring-lease tasks, refund-due tasks, chat retention cleanup.

### 5.15 Admin Console (`/admin`) — Admin only
- **Staff approvals:** approve pending accounts, set role/department.
- **Search staff** by name/email in the directory table.
- **Appoint Admin:** pick an existing user from the dropdown (or type an email) → promoted instantly (step-up protected; optional password reset).
- **Set Password:** reset any user's password (step-up protected; their sessions are signed out).
- **Disable/Activate** accounts; **Create/Verify backups**; full **audit log** (who changed what, when — passwords and PII never logged).

### 5.16 Profile (`/profile`)
Your directory card: photo (managed by Admin), job title, department, Wisma office level, account status, your account activity log, and your calendar/task radar (overdue count, upcoming meetings — local only).

### 5.17 Tenant Portal (`/portal`, no login)
Public page for tenants/visitors: enter your **unit code** (from your tenancy agreement) to view your unit and **report a defect with a photo** — it lands directly in Maintenance as a work order.

### 5.18 Landing / Showcase (`/intro` or home)
Public introduction page explaining KEYRA (`Launch KEYRA` enters the app / sign-in).

## 6. Security & privacy rules (built in, not optional)

- **100% on-premise:** models, embeddings, voice and documents never leave this machine. No cloud AI, no Microsoft 365/Outlook sync.
- **Admin-only uploads & deletes:** documents and portfolio deletions are Admin-only and step-up confirmed.
- **Confidential step-up:** `admin_confidential` files require your password again for every preview/download.
- **PDPA masking:** NRIC, bank accounts and similar PII are masked in lists and before AI use; full reveal is Admin-only and audit-logged with a reason.
- **Audit trail:** logins, approvals, role/password changes, deletions and uploads record actor + time. Passwords and document contents are never logged.
- **Safe files:** uploads are type-checked, ZIPs are inspected (traversal/bomb protection), exports can't inject spreadsheet formulas.

## 7. 24/7 automation — what runs without anyone clicking

| Job | Schedule | What it does |
|---|---|---|
| Backup Guardian | Hourly | SHA-256 snapshot of database + documents + index (GFS retention) |
| SLA/Lease Watchdog | Every 15 min | Auto-creates tasks: SLA breaches, leases expiring, deposit refunds due, overdue work orders |
| Live sync (SSE) | Real-time | Task/board changes broadcast instantly to all signed-in users |
| Chat retention | Daily cycle | Cleans aged conversations |

## 8. Example requests for Copilot

- “How many units are vacant in Tower A?”
- “List leases expiring within 90 days with renewal risk.”
- “What is the notice period for early termination?”
- “Berapa kadar deposit dan waktu hacking yang dibenarkan untuk renovasi?”
- “Draft a late-payment reminder for unit B-03-02.”
- “Show overdue maintenance tasks assigned to me.”

## 9. Troubleshooting

**AI answers are keyword-only / slow / no sources?** Ollama is down. Restart it: launch **Ollama** from the Start menu (or run `"%LOCALAPPDATA%\Programs\Ollama\ollama.exe" serve` — note: typing plain `ollama` in a terminal hits a broken Windows shim and does nothing). Confirm port 11434 answers, then refresh Copilot. KEYRA keeps working without Ollama (deterministic answers), but model modes need it.

**“STEPUP_REQUIRED” / password prompt appears?** Expected for confidential files and destructive Admin actions — re-enter your password in the modal. It expires quickly by design.

**Upload rejected?** Check size caps: chat file 20 MB, single document 64 MB, bulk ZIP 512 MB / 2,500 files per batch, rent-roll import 10 MB, portal photo 5 MB, voice 10 MB. Admin-only for document uploads.

**Can't sign in?** Confirm the `@glenmarieproperties.com` domain, account approved + active (Admin Console), and correct password. Account lockout after repeated failures is protective — ask Admin to reset via **Set Password**.

**Delete blocked (409)?** The unit/property still has leases or other records. End/remove those first, then delete.

## 10. Quick-start checklists

**New staff:** 1) Request Access on login → 2) Admin approves → 3) Set your Wisma office level in Profile → 4) Open Task Hub, create your first task with a shortcut → 5) Ask Copilot one real question.

**Admin setup:** 1) Approve accounts in Admin Console → 2) Upload core SOPs/policies to Vault (bulk ZIP is fastest) → 3) Import rent roll → 4) Verify first backup in Security & AI Ops → 5) Run one watchdog cycle manually to confirm tasks generate.

