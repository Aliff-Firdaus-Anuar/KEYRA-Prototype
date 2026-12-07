# Design System (`docs/DESIGN_SYSTEM.md`)

> **Aesthetic Direction:** *Architectural Luxury v3* — calm, editorial, authoritative (*Linear × Notion × Luxury Hospitality Studio*), tailored for **Glenmarie Property Group**.  
> **Rule:** Every React component and Tailwind utility MUST reference these tokens. Ad-hoc hex codes or unapproved SaaS styles are prohibited.

---

## 01 Color Palette (Dark-First Warm Obsidian)

| Token | Hex | Usage |
| :--- | :--- | :--- |
| `--bg` | `#0b0c0f` | Primary application canvas (Warm Obsidian) |
| `--surface` | `#13161d` | Cards, panels, tables, navigation rail (Layer 1) |
| `--surface-2` | `#1a1e28` | Drawers, modals, hover states, table headers, popovers (Layer 2) |
| `--border` | `rgba(243, 241, 236, 0.10)` | 1px structural hairline borders |
| `--text` | `#f3f1ec` | Primary text (Warm Ivory — WCAG AA high contrast) |
| `--muted` | `#9ca3af` | Secondary labels, captions, table metadata (`>= 4.5:1` on `--surface`) |
| `--primary` | `#d4a24c` | **Champagne Brass** — primary CTAs, active nav, key highlights |
| `--primary-ink` | `#0b0c0f` | Text on Champagne Brass buttons |
| `--accent` | `#63aee8` | **Architectural Sky** — interactive links, focus rings, secondary chart series |
| `--ok` | `#10b981` | SLA On-Track, Occupied, Paid, Approved |
| `--warn` | `#f59e0b` | SLA At-Risk, Expiring `<=90d`, Pending Approval |
| `--danger` | `#ef4444` | Emergency 4h SLA, SLA Breached, Arrears `90+d`, Rejected |

---

## 02 Typography & Tabular Numerals

- **Font Stack:** `'Inter', system-ui, -apple-system, sans-serif` (UI & prose); `'JetBrains Mono', monospace` (unit codes, invoice IDs, SLA timers).
- **Scale:**
  - `H1`: `28px / 36px` (`-0.02em`, SemiBold) — Page headers
  - `H2`: `20px / 28px` (`-0.015em`, SemiBold) — Section headers
  - `H3`: `16px / 24px` (Medium) — Card & drawer titles
  - `Body`: `14px / 22px` (Regular) — Tables, forms, prose (`65–75ch` max width in Copilot replies)
  - `Caption`: `12px / 18px` (Medium) — Status pills, timestamps, metadata
- **Mandatory Tabular Numerals:** All currency (`RM 4,500.00`), unit numbers (`B-08-02`), percentages (`94.2%`), dates, and SLA countdowns (`02h 14m`) MUST use `font-variant-numeric: tabular-nums`.

---

## 03 Spacing, Elevation & Motion Craft

- **8px Spacing Grid:** `4px`, `8px`, `12px`, `16px`, `24px`, `32px`, `48px`.
- **Border Radii:** `6px` (inputs/badges), `10px` (buttons/cards), `14px` (drawers/modals).
- **Max 2 Elevation Layers:** `--bg` → `--surface` → `--surface-2`. Never nest cards inside cards inside cards; use 1px `--border` hairlines and whitespace instead.
- **Motion Principles (`Response`, `Springs`, `Momentum`, `Depth`, `Typography`, `Restraint`):**
  - Animate only GPU-composited `transform` and `opacity` (`150ms–220ms cubic-bezier(0.2, 0.8, 0.2, 1)`).
  - Respect `prefers-reduced-motion` and user `data-motion="off"` / `data-size="1..4"` accessibility settings.
- **Responsive Breakpoints:** Mobile (`<640px`), Tablet (`640–1024px`), Laptop (`1024–1440px`), Desktop (`>=1440px`). Tap targets `>= 40px`, zero horizontal page overflow (`scrollWidth <= innerWidth`).

---

## 04 Anti-AI-Slop Hard Rules (Never Violate)

1. **No generic AI purple/violet/cyan neon gradients** or glowing rainbow borders.
2. **No decorative badge soup:** Every badge MUST represent live operational state (`Occupied`, `Emergency · 4h`, `Pending Approval`, `Verified`).
3. **No fake telemetry or placeholder percentages:** Never show unbacked metrics.
4. **Zero wall-of-text Copilot answers:** Structured data must render as **Interactive AI Cards** (defined below).

---

## 05 Data Visualization Rules

- **Trend over time** → Line chart (e.g., Monthly Collection vs. Billed `RM`).
- **Part-to-whole** → Doughnut chart (e.g., Unit Occupancy Breakdown, Arrears Aging `30/60/90+`).
- **Category comparison** → Bar chart (e.g., Work Orders by Trade or SLA Compliance by Vendor).
- **Palette:** Series 1 = Champagne Brass (`#d4a24c`), Series 2 = Architectural Sky (`#63aee8`), Semantic = `--ok`/`--warn`/`--danger`. Gridlines `rgba(243, 241, 236, 0.07)`.
- **Accessibility:** Fixed-height chart container + `animation: false` when reduced motion is active + **every chart must pair with an accessible `.data-table`** for keyboard users and CSV/Excel export.

---

## 06 Interactive AI Card Specifications (Copilot)

Instead of plain markdown walls, KEYRA Copilot streams typed JSON payloads that render into 5 native React components:

| Card Component | Triggered When | Required Contents & Actions |
| :--- | :--- | :--- |
| **`Unit360Card`** | Query references a unit (`A-12-03`) | Unit code, occupancy badge, masked tenant name, lease end date, deposit held (`RM`), arrears (`RM`), open work orders + `[Open Unit Drawer]` |
| **`SlaStatusCard`** | Maintenance triage or SLA query | Ticket #, severity (`Emergency 4h` / `Urgent 24h`), live countdown, SOP responsibility citation `[1]`, suggested vendor + `[Create Draft Work Order]` |
| **`DepositRefundCard`** | Move-out or deposit query | Security + Utility + Renovation deposits held, itemized arrears/damage deductions, net refund (`RM`), 30-day deadline + `[Submit for Finance Approval]` |
| **`ApprovalGateCard`** | Action hits Level 2 threshold | Rule triggered (e.g., `> RM500`), amount (`RM`), risk badge, requester + `[Approve]` / `[Reject]` (if user role permits) |
| **`DraftNoticeCard`** | Drafting EN/BM tenant letter | Language toggle (`EN` / `BM`), cited SOP clauses `[1][2]`, editable preview + `[Copy]` / `[Export PDF]` |

---

## 07 Unified Shell & Navigation

- **Left Sidebar / Top Bar (Role-Filtered):** Shows only routes permitted to the signed-in role (`Dashboard`, `Properties`, `Tenancies`, `Maintenance`, `Operations`, `Finance`, `Approvals` with live pending badge, `Copilot`, `Admin`).
- **Global Copilot Drawer (`Ctrl+K` or header button):** Slides over from the right (`440px` desktop, full-screen mobile) without losing the active page, automatically passing current `property_id` / `unit_id` context.
