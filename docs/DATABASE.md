# Database & RBAC Specification (`docs/DATABASE.md`)

> **Engine:** SQLite (`PRAGMA secure_delete = ON`, foreign keys `ON`, parameterized `?` queries only) with repository-layer compatibility for PostgreSQL.  
> **Location:** Stored outside the repo in `GlenmarieV3Data/keyra_v3.db`.  
> **Audit Policy:** Financial ledgers, deposit entries, and `audit_log` rows are **append-only** (never hard-deleted).

---

## 01 Domain Entity-Relationship Diagram

```mermaid
erDiagram
    PROPERTIES ||--o{ UNITS : contains
    OWNERS ||--o{ UNITS : owns
    UNITS ||--o{ LEASES : leased_under
    TENANTS ||--o{ LEASES : signs
    LEASES ||--o{ LEASE_CHECKLISTS : onboarding_steps
    LEASES ||--o{ DEPOSIT_LEDGER : holds_deposits
    LEASES ||--o{ LEASE_NOTICES : renewal_or_termination
    LEASES ||--o{ INVOICES : bills
    INVOICES ||--o{ PAYMENTS : settled_by

    UNITS ||--o{ WORK_ORDERS : maintenance_for
    VENDORS ||--o{ WORK_ORDERS : assigned_to
    WORK_ORDERS ||--o{ WORK_ORDER_COMMENTS : updates
    PROPERTIES ||--o{ PM_SCHEDULES : preventive_jobs

    UNITS ||--o{ RENOVATION_PERMITS : fit_out
    PROPERTIES ||--o{ FACILITIES : amenities
    FACILITIES ||--o{ FACILITY_BOOKINGS : reserved_by
    UNITS ||--o{ PARKING_ACCESS_PASSES : issued_passes

    USERS ||--o{ APPROVAL_REQUESTS : requests_or_reviews
    APPROVAL_RULES ||--o{ APPROVAL_REQUESTS : governs
    USERS ||--o{ CONVERSATIONS : owns
    CONVERSATIONS ||--o{ MESSAGES : contains
    DOCUMENTS ||--o{ DOCUMENT_CHUNKS : indexed_as
```

---

## 02 Schema Definition (35 Domain Tables)

### A. Identity & Security (8 tables)
| Table | Key Columns | Constraints & Indexes |
| :--- | :--- | :--- |
| **`users`** | `id`, `email`, `name`, `password_hash`, `role`, `department`, `status`, `job_title`, `office_location`, `phone`, `voice_enabled`, `avatar_updated_at`, `created_at`, `approved_at`, `approved_by`, `last_login` | `email UNIQUE NOCASE`; `role IN ('super_admin','pmo_manager','leasing_officer','maintenance_tech','finance_officer','front_desk')`; `department IN ('management','pmo','leasing','maintenance','finance','front_desk','general','hr','sales','it','project')`; `status IN ('pending','active','disabled')` |
| **`sessions`** | `token_hash`, `user_id` (FK), `ip`, `user_agent`, `created_at`, `expires_at`, `revoked_at`, `last_reauth_at` | `PRIMARY KEY (token_hash)`; `INDEX (user_id, expires_at)` |
| **`password_recovery`** | `user_id` (PK, FK), `reset_requested`, `requested_at`, `otp_hash`, `otp_expires`, `otp_attempts`, `recovery_key_hash`, `recovery_key_set_at` | Salted PBKDF2 hashes only |
| **`account_flags`** | `user_id` (PK, FK), `must_change_password`, `failed_attempts`, `locked_until`, `temp_set_at`, `temp_set_by` | Enforces lockouts & forced password rotation |
| **`audit_log`** | `id`, `ts`, `actor_id` (FK), `actor_email`, `action`, `resource_type`, `resource_id`, `detail_redacted`, `result`, `ip` | Append-only; `INDEX (ts DESC)`, `INDEX (action, ts)` |
| **`notifications`** | `id`, `user_id` (FK), `kind`, `title`, `body`, `link`, `resource_type`, `resource_id`, `dedupe_key`, `created_at`, `read_at`, `emailed_at` | `UNIQUE (user_id, dedupe_key) WHERE dedupe_key IS NOT NULL` |
| **`notification_prefs`** | `user_id` (PK, FK), `in_app`, `email_assignments`, `email_digest`, `digest_hour`, `last_digest_date` | Per-staff alert preferences |
| **`microsoft_identities`** | `user_id` (PK, FK), `tenant`, `object_id`, `email`, `display_name`, `department`, `job_title`, `office`, `updated_at` | `UNIQUE (tenant, object_id)` |

### B. Portfolio (3 tables)
| Table | Key Columns | Constraints & Indexes |
| :--- | :--- | :--- |
| **`properties`** | `id`, `code`, `name`, `property_type`, `address`, `city`, `total_floors`, `management_fee_rate`, `status`, `created_at` | `code UNIQUE` (e.g. `GPG-TOWER-A`); `property_type IN ('commercial','retail','residential','mixed')` |
| **`units`** | `id`, `property_id` (FK), `owner_id` (FK nullable), `unit_code`, `floor`, `zone`, `category`, `sqft`, `base_rent_rm`, `service_charge_rm`, `occupancy_status`, `notes`, `updated_at` | `UNIQUE (property_id, unit_code)`; `occupancy_status IN ('occupied','vacant','expiring_90d','renovation','maintenance')` |
| **`owners`** | `id`, `full_name`, `entity_type`, `id_number_masked`, `id_number_enc`, `email`, `phone`, `bank_name`, `bank_account_masked`, `bank_account_enc`, `created_at` | PII encrypted at rest; masked columns used for UI lists & LLM prompts |

### C. Leasing & Lifecycle (5 tables)
| Table | Key Columns | Constraints & Indexes |
| :--- | :--- | :--- |
| **`tenants`** | `id`, `full_name`, `company_name`, `tenant_type`, `id_number_masked`, `id_number_enc`, `email`, `phone`, `emergency_contact`, `pdpa_consent_at`, `status`, `created_at` | `tenant_type IN ('individual','corporate')`; `INDEX (full_name, company_name)` |
| **`leases`** | `id`, `lease_no`, `unit_id` (FK), `tenant_id` (FK), `start_date`, `end_date`, `monthly_rent_rm`, `service_charge_rm`, `security_deposit_rm`, `utility_deposit_rm`, `billing_day`, `sublet_allowed`, `status`, `source_doc_id` (FK nullable), `created_by`, `created_at` | `lease_no UNIQUE`; `status IN ('draft','active','notice_given','expired','terminated')`; `CHECK (end_date > start_date)`; `INDEX (end_date, status)` |
| **`lease_checklists`** | `id`, `lease_id` (FK), `step_order`, `step_key`, `title`, `is_done`, `completed_by` (FK), `completed_at`, `notes` | Auto-seeded 6-step onboarding handover checklist per lease |
| **`deposit_ledger`** | `id`, `lease_id` (FK), `unit_id` (FK), `deposit_type`, `entry_type`, `amount_rm`, `description`, `approval_request_id` (FK nullable), `recorded_by`, `created_at` | `deposit_type IN ('security','utility','renovation')`; `entry_type IN ('received','deduction','refund','forfeit')` |
| **`lease_notices`** | `id`, `lease_id` (FK), `notice_type`, `notice_date`, `effective_date`, `move_out_inspection_at`, `refund_due_date`, `status`, `approval_request_id` (FK), `created_by`, `created_at` | `notice_type IN ('renewal_90d','termination_60d','sublet_request')`; `refund_due_date` defaults to `effective_date + 30 days` |

### D. Maintenance & Vendors (4 tables)
| Table | Key Columns | Constraints & Indexes |
| :--- | :--- | :--- |
| **`vendors`** | `id`, `company_name`, `trade`, `contact_person`, `hotline_24h`, `email`, `callout_fee_rm`, `sla_score_pct`, `is_approved`, `notes`, `created_at` | `trade IN ('plumbing','electrical','lift','aircond','civil','security','cleaning','fire_safety','general')` |
| **`work_orders`** | `id`, `ticket_no`, `property_id` (FK), `unit_id` (FK nullable), `vendor_id` (FK nullable), `category`, `severity`, `responsibility`, `title`, `description`, `photo_paths_json`, `sla_hours`, `sla_due_at`, `responded_at`, `resolved_at`, `estimated_cost_rm`, `actual_cost_rm`, `approval_request_id` (FK nullable), `status`, `assigned_to` (FK nullable), `created_by`, `created_at` | `severity IN ('emergency','urgent','normal')` (`4h`/`24h`/`72h` working); `responsibility IN ('landlord','tenant','common_area')`; `status IN ('open','triaged','awaiting_approval','in_progress','resolved','closed')`; `INDEX (sla_due_at, status)` |
| **`work_order_comments`** | `id`, `work_order_id` (FK), `author_id` (FK), `kind`, `body`, `created_at` | `kind IN ('comment','status_change','sla_alert','ai_triage')` |
| **`pm_schedules`** | `id`, `property_id` (FK), `title`, `category`, `vendor_id` (FK nullable), `frequency`, `checklist_json`, `next_due_at`, `last_completed_at`, `is_active` | `frequency IN ('weekly','monthly','quarterly','biannual','annual')` |

### E. Operations Desk (4 tables)
| Table | Key Columns | Constraints & Indexes |
| :--- | :--- | :--- |
| **`renovation_permits`** | `id`, `permit_no`, `unit_id` (FK), `lease_id` (FK nullable), `contractor_name`, `contractor_ic_masked`, `scope_summary`, `hacking_hours`, `start_date`, `end_date`, `deposit_rm`, `admin_fee_rm`, `penalty_rm`, `step_status`, `approval_request_id` (FK), `created_by`, `created_at` | Default `deposit_rm = 3000.00`, `admin_fee_rm = 200.00`, `penalty_rm = 0` (`500.00` per violation); 6-step workflow enum |
| **`facilities`** | `id`, `property_id` (FK), `name`, `facility_type`, `hourly_rate_rm`, `deposit_rm`, `max_capacity`, `is_active` | Seeded: `Function Hall`, `Meeting Pod A`, `Loading Bay`, `Gym/Pool`, `BBQ Pavilion` |
| **`facility_bookings`** | `id`, `facility_id` (FK), `unit_id` (FK nullable), `booked_by_name`, `start_at`, `end_at`, `visitor_pass_count`, `fee_rm`, `deposit_rm`, `status`, `created_by`, `created_at` | Overlap check enforced in service transaction; `status IN ('confirmed','cancelled','completed')` |
| **`parking_access_passes`** | `id`, `property_id` (FK), `unit_id` (FK nullable), `pass_type`, `holder_name`, `vehicle_plate`, `card_uid`, `monthly_fee_rm`, `one_time_fee_rm`, `status`, `issued_at`, `lost_reported_at`, `penalty_rm` | `pass_type IN ('season_reserved','season_floating','season_motorcycle','rfid_tag','access_card','ev_log')` |

### F. Finance & HITL Approvals (4 tables)
| Table | Key Columns | Constraints & Indexes |
| :--- | :--- | :--- |
| **`invoices`** | `id`, `invoice_no`, `property_id` (FK), `unit_id` (FK), `lease_id` (FK nullable), `charge_type`, `billing_period`, `due_date`, `subtotal_rm`, `late_interest_rm`, `waived_rm`, `total_rm`, `paid_rm`, `status`, `created_at` | `invoice_no UNIQUE`; `charge_type IN ('rent','service_charge','utility','renovation_fee','facility','penalty','other')`; `status IN ('unpaid','partial','paid','void')`; `INDEX (due_date, status)` |
| **`payments`** | `id`, `receipt_no`, `invoice_id` (FK), `amount_rm`, `method`, `reference_no`, `paid_at`, `recorded_by` (FK), `created_at` | Append-only ledger; `amount_rm > 0` |
| **`approval_rules`** | `id`, `rule_key`, `action_type`, `threshold_rm`, `required_role`, `requires_stepup_auth`, `is_active`, `description` | Seeded rules (`vendor_spend > 500`, `deposit_refund`, `fee_waiver`, `lease_termination`, `sublet`, `confidential_share`) |
| **`approval_requests`** | `id`, `rule_key`, `action_type`, `resource_type`, `resource_id`, `title`, `payload_json`, `amount_rm`, `requested_by` (FK nullable), `requested_by_ai`, `status`, `reviewed_by` (FK nullable), `reviewed_at`, `decision_note`, `created_at` | `status IN ('pending','approved','rejected','expired')`; `INDEX (status, created_at DESC)` |

### G. AI Copilot & Production RAG (7 tables)
| Table | Key Columns | Constraints & Indexes |
| :--- | :--- | :--- |
| **`documents`** | `id`, `filename`, `sha256`, `file_ext`, `storage_relpath`, `access_tier`, `department`, `property_id` (FK nullable), `doc_type`, `uploaded_by` (FK), `indexed_at`, `status` | `access_tier IN ('general','department','admin_confidential')` |
| **`document_chunks`** | `id`, `document_id` (FK), `chunk_order`, `group_key`, `text`, `metadata_json`, `embedding_blob`, `embed_model`, `token_count` | Indexed by `(document_id, chunk_order)` + FTS5 virtual table `document_chunks_fts` |
| **`conversations`** | `id`, `user_id` (FK), `title`, `context_property_id`, `context_unit_id`, `archived_at`, `created_at`, `updated_at` | Scoped strictly to `user_id` |
| **`messages`** | `id`, `conversation_id` (FK), `role`, `content`, `cards_json`, `sources_json`, `stats_json`, `created_at` | `role IN ('user','assistant')` |
| **`feedback`** | `id`, `message_id` (FK), `user_id` (FK), `rating`, `reason`, `created_at` | `rating IN (-1, 1)` |
| **`agent_runs`** | `id`, `user_id` (FK), `conversation_id` (FK nullable), `intent`, `tools_called_json`, `hitl_triggered`, `model`, `latency_ms`, `status`, `created_at` | Observability trace without storing raw PII |
| **`rag_cache`** | `cache_key` (PK), `scope_hash`, `answer_text`, `sources_json`, `hit_count`, `created_at`, `expires_at` | Invalidated on document upload/update in matching `scope_hash` |

---

## 03 6-Role × Resource RBAC Matrix

| Resource / Action | `super_admin` | `pmo_manager` | `leasing_officer` | `maintenance_tech` | `finance_officer` | `front_desk` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Users, RBAC & Backups** | Full | Read Team | — | — | — | — |
| **Confidential Policy Vault** | Full (30m unlock) | — | — | — | — | — |
| **Properties & Units** | Full | Full | Create / Edit | Read | Read | Read |
| **Owners & Tenants (Masked PII)** | Full + Reveal | Read + Reveal | Create / Edit + Reveal | Read Masked | Read + Reveal | Read Masked |
| **Leases, Checklists & Notices** | Full | Full | Create / Edit / Draft | Read | Read | Read |
| **Work Orders & PM Schedules** | Full | Full + Assign | Read | Read / Update Assigned | Read | Create Intake |
| **Vendors Directory** | Full | Full | Read | Read | Read | Read |
| **Renovation Permits** | Full | Full + Approve | Read | Inspect / Comment | Read (Fees) | Intake / View |
| **Facility Bookings & Parking** | Full | Full | Read | Read | Read (Fees) | Full |
| **Invoices, Payments & Deposits** | Full | Read + Request | Read Unit Status | — | Full | Read / Receipt |
| **HITL Approval Inbox** | Approve All (Step-Up) | Approve Ops (`<= RM2,000` / Permits) | Submit Only | Submit Only | Approve Finance (Step-Up) | Submit Only |
| **AI Copilot & Department RAG** | All Tiers | General + Ops/PMO | General + Leasing | General + Maint | General + Finance | General + Front Desk |

---

## 04 Storage & Backup Invariants

1. **External Data Root:** All files (`keyra_v3.db`, `vault/`, `attachments/`, `avatars/`, `backups/`, `logs/`) live in `GlenmarieV3Data/` outside the git repo. Profile photos are stored as re-encoded 512×512 WebP files named by user id — never by a client-supplied filename.
2. **Additive Migrations:** Schema upgrades are additive (`ALTER TABLE ... ADD COLUMN ... DEFAULT ...`) recorded in `schema_version`. The one exception is a `users` table rebuild when a SQLite `CHECK` constraint must be widened; it preserves ids/rows, disables foreign keys only for that atomic copy, and is covered by a migration test.
3. **Forensic Safety & Backups:** `PRAGMA secure_delete = ON`; automated GFS backups (`hourly`/`daily`/`weekly`) ship with SHA-256 manifests and create a pre-restore safety snapshot.
