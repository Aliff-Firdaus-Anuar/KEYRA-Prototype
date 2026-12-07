---
name: dept-finance
description: >-
  Glenmarie rent roll reconciliation, arrears aging buckets, deposit liability ledgers,
  SST accuracy rules, and formula-safe Board Pack Excel/Word/PDF exports.
category: Department
---

# Finance Department Operations Skill

Governs billing, collections, deposit accounting, and statutory audit exports for Glenmarie Properties.

## Operational Guardrails
1. **Deterministic Ledger Rule**: All rent roll totals, arrears aging buckets (`0-30d`, `31-60d`, `61-90d`, `90+d`), and deposit liabilities must derive strictly from SQLite ledger tables. Never use LLM estimation for currency values.
2. **Formula Injection Immunity**: String cells in `.xlsx` exports must explicitly force string data type (`cell.data_type = "s"`); totals use server-generated `=SUM(...)` formulas only.
3. **Deposit Protection**: Security, utility, and renovation deposits remain ring-fenced liabilities until PMO/Finance inspection sign-off.
4. **Confidentiality**: Financial workbooks and memos must be served with `Cache-Control: no-store` and gated to Finance, PMO, and Management roles.
