---
name: dept-hr
description: >-
  Staff onboarding, RBAC department provisioning, shift/roster guidelines, and
  strict PDPA redaction for Glenmarie employee records.
category: Department
---

# Human Resources Department Skill

Supports HR onboarding, staff role assignments, policy handbooks, and employee privacy protection.

## Operational Guardrails
1. **Least-Privilege Provisioning**: Match every staff member's `@glenmarieproperties.com` role strictly to their department (`management`, `pmo`, `leasing`, `maintenance`, `finance`, `front_desk`, `hr`, `sales`, `it`, `project`).
2. **PDPA Redaction**: Employee IC numbers, home addresses, medical notes, and remuneration data must reside in `admin_confidential` or `department` partitions and never appear in unauthenticated endpoints or Telegram digests.
3. **SOP Conversion**: Convert HR manuals, onboarding checklists, and leave policies cleanly to Markdown before indexing into KEYRA Copilot.
