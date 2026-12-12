# KEYRA V3 — Hardening & Adoption Plan

> Companion to [`SYSTEM_AUDIT_2026-12.md`](SYSTEM_AUDIT_2026-12.md).
> This is the “what we do next” document: a 90-day path from prototype to a
> system the company actually uses.

---

## 1. The Real Problem to Solve

The company will not adopt KEYRA because it has good security. It will adopt it
when KEYRA becomes **the fastest way to finish a task the staff already hate**.

Rank the work by that test:

| Work | Does it make a hated task faster? | Priority |
| --- | :---: | :---: |
| Defect reporting to work-order dispatch | Yes | 1 |
| Lease expiry → renewal/termination draft | Yes | 2 |
| “Where is this unit?” lookup across lease, deposit, arrears | Yes | 3 |
| SOP question answered without asking a colleague | Yes | 4 |
| Board pack generation | Yes, monthly | 5 |
| War Room missions, training studio, analytics depth | Not yet | Later |

Build trust first on the four daily tasks. Depth features only earn attention
after the daily tasks are faster than Excel and WhatsApp.

---

## 2. 30 / 60 / 90 Day Plan

### Days 1–30 — Make It Safe to Run

Goal: the system survives a power cut, a disk failure and an admin on leave.

| # | Task | Owner | Done when |
| --- | --- | --- | --- |
| 1 | Production `.env`, strong admin password, preflight exit `0` | IT | Preflight output attached |
| 2 | Encrypt backups and include `vault/`, `avatars/`, `attachments/` | Backend dev | A restored archive shows documents and avatars |
| 3 | Restore drill on a second machine | IT | Screenshot of working Unit 360 after restore |
| 4 | Register server and backup scheduled tasks, test reboot | IT | App + Ollama + backup return unattended |
| 5 | Structured logging + one named alert owner | Backend dev | Disk-full and backup-failure alerts fire in a test |
| 6 | Remove or gate the Telegram integration | Backend dev | Preflight fails if external notifications are enabled |
| 7 | Pin backend dependencies with a lockfile | Backend dev | CI installs from the lockfile |
| 8 | Enforce `--workers 1` and document the ceiling | Dev | No duplicate schedulers in any test |
| 9 | Upload delegation decision (document controller vs. approval queue) | Management | Written decision, implemented or scheduled |
| 10 | Portal upload cap, quarantine folder, challenge after N posts | Backend dev | Abuse test cannot fill the disk |

Exit gate: every P0 in the pre-deploy checklist is green, plus a written
decision on upload delegation.

### Days 31–60 — Make It Fit Real Data

Goal: one real building, real leases, real SOPs, reconciled numbers.

| # | Task | Owner | Done when |
| --- | --- | --- | --- |
| 11 | Choose one pilot building (Wisma DRB-Hicom, one floor or one block) | Management | Named in writing with a pilot owner |
| 12 | Import the real rent roll; reconcile units, rent roll, deposits, arrears | Finance + PMO | Totals match the source file to the ringgit |
| 13 | Upload 20–30 real SOPs, not 8 demo ones | PMO | Ingestion reports `failed_files=0` |
| 14 | Fix or accept OCR: decide scan policy | Management | Written policy: digital-only, or OCR shipped |
| 15 | Add Vitest + ESLint; three Playwright journeys | Frontend dev | CI runs them and blocks a broken build |
| 16 | Add a degraded-mode badge when Ollama is unavailable | Backend dev | Users see the banner in a stopped-Ollama test |
| 17 | Seed nothing. Delete every demo tenant, lease and SOP | Admin | Admin console shows zero demo records |
| 18 | Role-based training, 90 minutes per role, six sessions | Pilot owner | Attendance sheet + quick-reference card per role |

Exit gate: the pilot building's numbers are trusted by Finance. If Finance does
not trust the numbers, nothing else matters.

### Days 61–90 — Prove the Value

Goal: measured evidence that KEYRA saves time. No new features unless a
measurement demands it.

| # | Task | Owner | Done when |
| --- | --- | --- | --- |
| 19 | Baseline five tasks for two weeks (stopwatch, not opinion) | Pilot owner | Baseline table signed off |
| 20 | Run the same five tasks in KEYRA for four weeks | Pilot owner | Weekly numbers recorded |
| 21 | Weekly 15-minute friction review with users | Product owner | Every friction item has an owner and a date |
| 22 | Publish a one-page result to management | Product owner | Time saved, or an honest “no gain yet” |
| 23 | Decide scale-up, extend, or stop | Management | Written go/no-go with reasons |

---

## 3. The Five Measurements That Decide Everything

Measure these before and after. Use a stopwatch and a spreadsheet, not memory.

1. **Tenant lease query** — time from question to a correct, cited answer.
2. **Renewal or termination notice** — time from decision to a draft ready for
   signature.
3. **Arrears follow-up** — time from invoice due date to a recorded follow-up.
4. **Defect intake** — time from tenant report to dispatched work order with a
   correct SLA.
5. **Weekly active staff** — how many of the six roles opened KEYRA this week
   instead of Excel or WhatsApp.

If measurements 1–4 do not improve by at least 25 percent, the system is not
earning its place. If measurement 5 stays below half the staff, the problem is
adoption, not software.

---

## 4. Adoption Playbook

Tools do not get adopted. Habits do. These five mechanics decide it.

### 4.1 One mandatory workflow

Pick **defect reporting**. From a stated date, every defect must enter through
KEYRA — tenant QR, front desk, or staff. Paper and WhatsApp reports are not
accepted into the maintenance queue. One enforced rule beats ten optional
features.

### 4.2 A champion per department

Six staff, six champions is too many. Choose three: one in PMO, one in Finance,
one in Maintenance. Give them extra training, a direct channel to the developer,
and public credit for the wins. Champions answer the “how do I…” questions so
the developer is not the help desk.

### 4.3 Ten-minute Monday demo

Every Monday, show one real thing the system did last week: a defect triaged in
90 seconds, a notice drafted in four minutes, an arrears list exported in one
click. Visible wins move adoption faster than documentation.

### 4.4 Remove the parallel path

If staff must still update the Excel tracker “just in case”, they will. Decide
which spreadsheet KEYRA replaces, and retire it. Keep a read-only archive for
the audit trail, not a live duplicate.

### 4.5 Make errors safe to report

The fastest way to kill adoption is punishing people who find bugs. Publish a
one-line rule: “If KEYRA is wrong, say so — that is a gift.” Log every report,
fix the top three each week, and tell the reporter it is fixed.

---

## 5. Governance That Keeps Trust

| Cadence | Activity | Owner |
| --- | --- | --- |
| Weekly | Friction review; top three fixes | Product owner |
| Monthly | Restore drill from the latest backup | IT |
| Monthly | SOP review: are answers still correct? | PMO |
| Monthly | Access review: who still needs which role? | Admin |
| Quarterly | Pentest + dependency update + restore test | IT + dev |
| Quarterly | Retention purge run with audit entry | DPO |
| Annually | PDPA and security policy review | DPO + management |

Write these into a calendar with named owners. Unowned governance does not
happen.

---

## 6. What Not to Build Yet

Say no to these until the pilot proves value:

- Level 4/5 autonomous agents, auto-sending notices, auto-approving spend.
- A mobile app. Responsive web is enough for six staff.
- More dashboard pages. Six roles do not need forty screens.
- More AI models. One good local model with good SOPs beats five.
- A public marketing site inside the product.
- Multi-company tenancy. One company, one deployment.

Every one of these consumes the attention the pilot needs.

---

## 7. The Honest Bottom Line

The code is good enough to trust with real data after the 30-day hardening
window. The security posture is better than most commercial property software
sold in Malaysia, and the AI refuses to do the things that would get a company
sued.

But no amount of engineering will make the company use it. Adoption is a
management act: one enforced workflow, three champions, one retired
spreadsheet, and a stopwatch. If the company does that, the pilot will produce
either a real business case or a clear answer that the tool is not needed. Both
outcomes are worth having.
