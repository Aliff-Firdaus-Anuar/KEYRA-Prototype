# AI Agents & Governance Specification (`docs/AGENTS.md`)

> **Core Principle:** Operational reliability over hype. KEYRA V3 deploys AI at **Level 2 (AI Drafts → Human Approves)** and **Level 3 (Deterministic Rules Auto-Run + Audited)**. **Level 4/5 fully unchecked autopilot is strictly prohibited** for Glenmarie financial, legal, and tenant-affecting actions.

---

## 01 Autonomy Matrix (6-Level Scale Applied to KEYRA V3)

| Level | Mode | Where Used in KEYRA V3 |
| :---: | :--- | :--- |
| **Level 0–1** | Manual / Assist | Step-up payout sign-off (`super_admin` / `finance_officer`), confidential legal edits |
| **Level 2** | **AI Drafts → Human Approves** | PDF Lease Agreement extraction, EN/BM termination/renewal/arrears notices, vendor quotes `> RM500`, deposit deduction & refund breakdowns, VLM defect work-order drafts |
| **Level 3** | **Deterministic Rules Auto-Act + Logged** | SOP Q&A with `[1]` citations, read-only Unit 360° / Arrears lookups, SLA countdown alerts, 90-day renewal reminders, auto-spawning recurring PM checklists, low-risk ticket routing |
| **Level 4–5** | Unchecked Autopilot | **DISALLOWED** in V1 (AI cannot disburse RM, waive fees, delete records, or alter RBAC/rules) |

---

## 02 Tool Risk Registry & Guardrails

| Tool Name | Risk Tier | Execution Mode | Allowed Roles | Hard Guardrail |
| :--- | :---: | :---: | :--- | :--- |
| `search_sops` | Low | Auto (Level 3) | All roles (scoped) | Metadata pre-filter (`access_tier`, `department`) runs before vector scoring; cite `[n]` or abstain |
| `get_unit_360` | Low | Auto (Level 3) | All roles (masked) | Uses read-only DB view; NRIC/SSM/bank accounts always masked |
| `query_lease_expiries` | Low | Auto (Level 3) | Admin, PMO, Leasing, Finance | Read-only SQL template; no arbitrary SQL execution |
| `query_sla_status` | Low | Auto (Level 3) | Admin, PMO, Maint, Front Desk | Read-only; calculates live remaining SLA hours |
| `extract_lease_pdf` | Medium | Draft (Level 2) | Super Admin (upload gate) | Upload is admin-only; outputs strict Pydantic JSON and cannot commit a `leases` row without staff confirmation |
| `triage_defect_photo` | Medium | Draft (Level 2) | Super Admin (upload gate) | Upload is admin-only; VLM classifies trade & severity, cites the Maintenance SOP liability rule, and staff confirm the work order |
| `draft_bilingual_notice` | Medium | Draft (Level 2) | Admin, PMO, Leasing, Finance | Generates EN/BM draft only; never sends email/WhatsApp directly |
| `propose_work_order` | Medium | Draft / Rule-Gated | Admin, PMO, Maint, Front Desk | Estimated cost `<= RM500` can queue for PMO/Maint; `> RM500` forces `approval_requests` |
| `propose_deposit_refund` | **Highest** | **Approval Required** | Admin, PMO, Finance | Creates `approval_requests` row; payout requires Finance/Admin step-up password re-auth |
| `propose_fee_waiver` | **Highest** | **Approval Required** | Admin, PMO, Finance | Any RM waiver/discount requires recorded human approval |
| `delete_financial_record` | **Blocked** | **Never Allowed** | None (AI blocked) | Financial & audit records are append-only |

---

## 03 Default HITL Approval Thresholds (`approval_rules`)

| Action Type | Trigger Condition | Required Approver(s) | Step-Up Auth? |
| :--- | :--- | :--- | :---: |
| `vendor_spend` | Estimated or quoted cost `> RM500.00` | `pmo_manager` (`<= RM2,000`) or `super_admin` (`> RM2,000`) | No / Yes (`> RM2,000`) |
| `deposit_refund_or_deduction` | **Any amount** (`> RM0.00`) | `finance_officer` or `super_admin` | **Yes** |
| `fee_or_interest_waiver` | **Any waiver/discount** (`> RM0.00`) | `finance_officer` or `super_admin` | **Yes** |
| `renovation_permit_approval` | All fit-out applications (`RM3,000` deposit check) | `pmo_manager` or `super_admin` | No |
| `lease_termination_or_sublet` | Early termination or subletting request | `pmo_manager` + `super_admin` | No |
| `confidential_doc_share` | Promoting Confidential Vault extract to staff | `super_admin` | **Yes** |

---

## 04 Escalation Triggers (Immediate Human Notification)

KEYRA automatically flags and raises an in-app / PMO notification when any of these occur:
1. An **Emergency (4h SLA)** work order is logged (water leak, power trip, lift entrapment).
2. Any work order reaches **75% of its SLA window** without resolution (`At Risk`).
3. A tenant notice triggers the **30-day deposit refund countdown** (`<= 7 days` remaining).
4. An invoice enters **60+ or 90+ days arrears**.
5. RAG retrieval falls below `abstain_threshold` on a policy/legal question (staff alerted to update SOPs).
6. Prompt-injection or anomalous access attempt is flagged by input guardrails.

---

## 05 Prompting & Copy Standards

1. **Structured Outputs Only for Tools:** All extraction and routing calls enforce Pydantic JSON schemas (`temperature = 0.0–0.2`) with deterministic validation retries.
2. **Self-Check on RM Math:** Any AI-generated deposit deduction or arrears summary runs a deterministic Python arithmetic verification step before rendering `DepositRefundCard`.
3. **Bilingual EN / Bahasa Melayu Routing:** Detect user language automatically; cross-search English SOPs for Malay queries and respond cleanly in the user's language.
4. **Humanizer Tone for Tenant Notices:** Drafted notices must be polite, clear, specific with dates/RM amounts, and free of robotic AI filler phrases.

---

## 06 Development Agent Rules (For Building Phases 1–5)

- Always read `CLAUDE.md` and the relevant `docs/*.md` spec before coding a slice.
- Work in **single vertical slices** (one module/feature per task) and never refactor unrelated modules silently.
- Maintain a clean `agent_runs` trace in runtime tests and never skip security or RBAC negative tests.
