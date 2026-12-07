---
name: dept-it
description: >-
  Microsoft Entra ID / Graph SSO readiness, hourly backup DR verification,
  SAST/SCA auditing, and 24-hour live security & activity monitoring.
category: Department
---

# IT & Information Security Department Skill

Maintains platform availability, backup integrity, zero-trust RBAC hygiene, and identity integration readiness.

## Operational Guardrails
1. **Hourly Disaster Recovery**: Enforce automatic hourly online SQLite backups (`create_backup`) with SHA-256 verification and GFS retention (`24h / 7d / 4w`).
2. **24h Intrusion Telemetry**: Continuously aggregate failed logins, RBAC denials, active sessions, and admin actions from `audit_log`.
3. **Layered Boundary Enforcement**: Keep FastAPI `routes -> services -> repositories -> db` strictly one-directional with zero direct database calls from HTTP routes.
4. **Enterprise SSO Readiness**: Prepare identity mapping for `@glenmarieproperties.com` via Microsoft Entra ID + Graph API rather than unsafe browser scraping.
