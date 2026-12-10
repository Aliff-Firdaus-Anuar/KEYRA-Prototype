"""Phase 1 SQLite schema DDL and idempotent initialization."""
from __future__ import annotations

import sqlite3
import time

from db.connection import connect, session

SCHEMA_VERSION = 6

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY,
    applied_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'front_desk'
        CHECK (role IN ('super_admin','pmo_manager','leasing_officer','maintenance_tech','finance_officer','front_desk')),
    department TEXT NOT NULL DEFAULT 'front_desk'
        CHECK (department IN ('management','pmo','leasing','maintenance','finance','front_desk','general','hr','sales','it','project')),
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending','active','disabled')),
    job_title TEXT NOT NULL DEFAULT '',
    office_location TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    voice_enabled INTEGER NOT NULL DEFAULT 0,
    avatar_updated_at REAL,
    created_at REAL NOT NULL,
    approved_at REAL,
    approved_by INTEGER REFERENCES users(id),
    last_login REAL
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    csrf_token TEXT NOT NULL,
    ip TEXT NOT NULL DEFAULT '',
    user_agent TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    revoked_at REAL,
    last_reauth_at REAL
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id, expires_at);

CREATE TABLE IF NOT EXISTS password_recovery (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    reset_requested INTEGER NOT NULL DEFAULT 0,
    requested_at REAL,
    otp_hash TEXT,
    otp_expires REAL,
    otp_attempts INTEGER NOT NULL DEFAULT 0,
    recovery_key_hash TEXT,
    recovery_key_set_at REAL
);

CREATE TABLE IF NOT EXISTS account_flags (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    must_change_password INTEGER NOT NULL DEFAULT 0,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until REAL,
    temp_set_at REAL,
    temp_set_by INTEGER
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    actor_id INTEGER REFERENCES users(id),
    actor_email TEXT NOT NULL DEFAULT '',
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL DEFAULT '',
    resource_id TEXT NOT NULL DEFAULT '',
    detail_redacted TEXT NOT NULL DEFAULT '',
    result TEXT NOT NULL DEFAULT 'ok',
    ip TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_log(ts DESC);
CREATE INDEX IF NOT EXISTS idx_audit_action_ts ON audit_log(action, ts);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind TEXT NOT NULL DEFAULT 'system',
    title TEXT NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    link TEXT NOT NULL DEFAULT '',
    resource_type TEXT NOT NULL DEFAULT '',
    resource_id TEXT NOT NULL DEFAULT '',
    dedupe_key TEXT,
    created_at REAL NOT NULL,
    read_at REAL,
    emailed_at REAL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_notifications_dedupe
    ON notifications(user_id, dedupe_key) WHERE dedupe_key IS NOT NULL;

CREATE TABLE IF NOT EXISTS notification_prefs (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    in_app INTEGER NOT NULL DEFAULT 1,
    email_assignments INTEGER NOT NULL DEFAULT 1,
    email_digest INTEGER NOT NULL DEFAULT 1,
    digest_hour INTEGER NOT NULL DEFAULT -1,
    last_digest_date TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS properties (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name TEXT NOT NULL,
    property_type TEXT NOT NULL DEFAULT 'commercial'
        CHECK (property_type IN ('commercial','retail','residential','mixed')),
    address TEXT NOT NULL DEFAULT '',
    city TEXT NOT NULL DEFAULT 'Shah Alam',
    total_floors INTEGER NOT NULL DEFAULT 1 CHECK (total_floors >= 1),
    management_fee_rate REAL NOT NULL DEFAULT 0.0 CHECK (management_fee_rate >= 0),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','inactive')),
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS owners (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    entity_type TEXT NOT NULL DEFAULT 'individual'
        CHECK (entity_type IN ('individual','corporate')),
    id_number_masked TEXT NOT NULL DEFAULT '',
    id_number_enc TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    bank_name TEXT NOT NULL DEFAULT '',
    bank_account_masked TEXT NOT NULL DEFAULT '',
    bank_account_enc TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS units (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    property_id INTEGER NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    owner_id INTEGER REFERENCES owners(id) ON DELETE SET NULL,
    unit_code TEXT NOT NULL,
    floor TEXT NOT NULL DEFAULT '',
    zone TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'commercial',
    sqft REAL NOT NULL DEFAULT 0.0 CHECK (sqft >= 0),
    base_rent_rm REAL NOT NULL DEFAULT 0.0 CHECK (base_rent_rm >= 0),
    service_charge_rm REAL NOT NULL DEFAULT 0.0 CHECK (service_charge_rm >= 0),
    occupancy_status TEXT NOT NULL DEFAULT 'vacant'
        CHECK (occupancy_status IN ('occupied','vacant','expiring_90d','renovation','maintenance')),
    notes TEXT NOT NULL DEFAULT '',
    updated_at REAL NOT NULL,
    UNIQUE(property_id, unit_code)
);
CREATE INDEX IF NOT EXISTS idx_units_property ON units(property_id, occupancy_status);

CREATE TABLE IF NOT EXISTS tenants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    company_name TEXT NOT NULL DEFAULT '',
    tenant_type TEXT NOT NULL DEFAULT 'individual'
        CHECK (tenant_type IN ('individual','corporate')),
    id_number_masked TEXT NOT NULL DEFAULT '',
    id_number_enc TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    emergency_contact TEXT NOT NULL DEFAULT '',
    pdpa_consent_at REAL,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','inactive')),
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tenants_name ON tenants(full_name, company_name);

CREATE TABLE IF NOT EXISTS leases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lease_no TEXT NOT NULL UNIQUE,
    unit_id INTEGER NOT NULL REFERENCES units(id) ON DELETE RESTRICT,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    monthly_rent_rm REAL NOT NULL CHECK (monthly_rent_rm > 0),
    service_charge_rm REAL NOT NULL DEFAULT 0.0 CHECK (service_charge_rm >= 0),
    security_deposit_rm REAL NOT NULL DEFAULT 0.0 CHECK (security_deposit_rm >= 0),
    utility_deposit_rm REAL NOT NULL DEFAULT 0.0 CHECK (utility_deposit_rm >= 0),
    billing_day INTEGER NOT NULL DEFAULT 1 CHECK (billing_day BETWEEN 1 AND 28),
    sublet_allowed INTEGER NOT NULL DEFAULT 0 CHECK (sublet_allowed IN (0,1)),
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('draft','active','notice_given','expired','terminated')),
    source_doc_id INTEGER,
    created_by INTEGER REFERENCES users(id),
    created_at REAL NOT NULL,
    CHECK (end_date > start_date)
);
CREATE INDEX IF NOT EXISTS idx_leases_end_status ON leases(end_date, status);
CREATE INDEX IF NOT EXISTS idx_leases_unit ON leases(unit_id, status);

CREATE TABLE IF NOT EXISTS lease_checklists (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lease_id INTEGER NOT NULL REFERENCES leases(id) ON DELETE CASCADE,
    step_order INTEGER NOT NULL,
    step_key TEXT NOT NULL,
    title TEXT NOT NULL,
    is_done INTEGER NOT NULL DEFAULT 0 CHECK (is_done IN (0,1)),
    completed_by INTEGER REFERENCES users(id),
    completed_at REAL,
    notes TEXT NOT NULL DEFAULT '',
    UNIQUE(lease_id, step_key)
);

CREATE TABLE IF NOT EXISTS deposit_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lease_id INTEGER NOT NULL REFERENCES leases(id) ON DELETE RESTRICT,
    unit_id INTEGER NOT NULL REFERENCES units(id) ON DELETE RESTRICT,
    deposit_type TEXT NOT NULL CHECK (deposit_type IN ('security','utility','renovation')),
    entry_type TEXT NOT NULL CHECK (entry_type IN ('received','deduction','refund','forfeit')),
    amount_rm REAL NOT NULL CHECK (amount_rm > 0),
    description TEXT NOT NULL DEFAULT '',
    approval_request_id INTEGER,
    recorded_by INTEGER REFERENCES users(id),
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_deposit_lease ON deposit_ledger(lease_id, created_at);

CREATE TABLE IF NOT EXISTS lease_notices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lease_id INTEGER NOT NULL REFERENCES leases(id) ON DELETE RESTRICT,
    notice_type TEXT NOT NULL CHECK (notice_type IN ('renewal_90d','termination_60d','sublet_request')),
    notice_date TEXT NOT NULL,
    effective_date TEXT NOT NULL,
    move_out_inspection_at TEXT NOT NULL DEFAULT '',
    refund_due_date TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','approved','completed','cancelled')),
    approval_request_id INTEGER,
    notes TEXT NOT NULL DEFAULT '',
    created_by INTEGER REFERENCES users(id),
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_notices_lease ON lease_notices(lease_id, status);

CREATE TABLE IF NOT EXISTS vendors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_name TEXT NOT NULL,
    trade TEXT NOT NULL
        CHECK (trade IN ('plumbing','electrical','lift','aircond','civil','security','cleaning','fire_safety','general')),
    contact_person TEXT NOT NULL DEFAULT '',
    hotline_24h TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    callout_fee_rm REAL NOT NULL DEFAULT 0.0 CHECK (callout_fee_rm >= 0),
    sla_score_pct REAL NOT NULL DEFAULT 100.0 CHECK (sla_score_pct >= 0 AND sla_score_pct <= 100),
    is_approved INTEGER NOT NULL DEFAULT 1 CHECK (is_approved IN (0,1)),
    notes TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS pm_schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    property_id INTEGER NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'general',
    vendor_id INTEGER REFERENCES vendors(id) ON DELETE SET NULL,
    frequency TEXT NOT NULL CHECK (frequency IN ('weekly','monthly','quarterly','biannual','annual')),
    checklist_json TEXT NOT NULL DEFAULT '[]',
    next_due_at TEXT NOT NULL,
    last_completed_at REAL,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pm_next_due ON pm_schedules(is_active, next_due_at);

CREATE TABLE IF NOT EXISTS work_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_no TEXT NOT NULL UNIQUE,
    property_id INTEGER NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    unit_id INTEGER REFERENCES units(id) ON DELETE SET NULL,
    vendor_id INTEGER REFERENCES vendors(id) ON DELETE SET NULL,
    category TEXT NOT NULL DEFAULT 'general',
    severity TEXT NOT NULL DEFAULT 'normal' CHECK (severity IN ('emergency','urgent','normal')),
    responsibility TEXT NOT NULL DEFAULT 'landlord' CHECK (responsibility IN ('landlord','tenant','common_area')),
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    sla_hours INTEGER NOT NULL CHECK (sla_hours > 0),
    sla_due_at REAL NOT NULL,
    responded_at REAL,
    resolved_at REAL,
    estimated_cost_rm REAL NOT NULL DEFAULT 0.0 CHECK (estimated_cost_rm >= 0),
    actual_cost_rm REAL NOT NULL DEFAULT 0.0 CHECK (actual_cost_rm >= 0),
    requires_approval INTEGER NOT NULL DEFAULT 0 CHECK (requires_approval IN (0,1)),
    status TEXT NOT NULL DEFAULT 'open'
        CHECK (status IN ('open','triaged','awaiting_approval','in_progress','resolved','closed')),
    assigned_to INTEGER REFERENCES users(id) ON DELETE SET NULL,
    pm_schedule_id INTEGER REFERENCES pm_schedules(id) ON DELETE SET NULL,
    created_by INTEGER REFERENCES users(id),
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_wo_status_sla ON work_orders(status, sla_due_at);
CREATE INDEX IF NOT EXISTS idx_wo_unit ON work_orders(unit_id, status);

CREATE TABLE IF NOT EXISTS work_order_comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    work_order_id INTEGER NOT NULL REFERENCES work_orders(id) ON DELETE CASCADE,
    author_id INTEGER REFERENCES users(id),
    author_name TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'comment' CHECK (kind IN ('comment','status_change','sla_alert','ai_triage')),
    body TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_wo_comments ON work_order_comments(work_order_id, id);

CREATE TABLE IF NOT EXISTS renovation_permits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    permit_no TEXT NOT NULL UNIQUE,
    unit_id INTEGER NOT NULL REFERENCES units(id) ON DELETE RESTRICT,
    lease_id INTEGER REFERENCES leases(id) ON DELETE SET NULL,
    contractor_name TEXT NOT NULL,
    contractor_ic_masked TEXT NOT NULL DEFAULT '',
    contractor_ic_enc TEXT NOT NULL DEFAULT '',
    scope_summary TEXT NOT NULL DEFAULT '',
    hacking_hours TEXT NOT NULL DEFAULT '09:00-17:00 Mon-Fri',
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    deposit_rm REAL NOT NULL DEFAULT 3000.0 CHECK (deposit_rm >= 0),
    admin_fee_rm REAL NOT NULL DEFAULT 200.0 CHECK (admin_fee_rm >= 0),
    penalty_rm REAL NOT NULL DEFAULT 0.0 CHECK (penalty_rm >= 0),
    violation_count INTEGER NOT NULL DEFAULT 0 CHECK (violation_count >= 0),
    step_status TEXT NOT NULL DEFAULT 'submitted'
        CHECK (step_status IN ('submitted','docs_verified','deposit_paid','approved','in_progress','completed')),
    notes TEXT NOT NULL DEFAULT '',
    created_by INTEGER REFERENCES users(id),
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    CHECK (end_date >= start_date)
);
CREATE INDEX IF NOT EXISTS idx_permits_unit ON renovation_permits(unit_id, step_status);

CREATE TABLE IF NOT EXISTS facilities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    property_id INTEGER NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    facility_type TEXT NOT NULL DEFAULT 'other',
    hourly_rate_rm REAL NOT NULL DEFAULT 0.0 CHECK (hourly_rate_rm >= 0),
    deposit_rm REAL NOT NULL DEFAULT 0.0 CHECK (deposit_rm >= 0),
    max_capacity INTEGER NOT NULL DEFAULT 10 CHECK (max_capacity >= 1),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS facility_bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_no TEXT NOT NULL UNIQUE,
    facility_id INTEGER NOT NULL REFERENCES facilities(id) ON DELETE RESTRICT,
    unit_id INTEGER REFERENCES units(id) ON DELETE SET NULL,
    booked_by_name TEXT NOT NULL,
    start_at TEXT NOT NULL,
    end_at TEXT NOT NULL,
    visitor_pass_count INTEGER NOT NULL DEFAULT 0 CHECK (visitor_pass_count >= 0),
    fee_rm REAL NOT NULL DEFAULT 0.0 CHECK (fee_rm >= 0),
    deposit_rm REAL NOT NULL DEFAULT 0.0 CHECK (deposit_rm >= 0),
    status TEXT NOT NULL DEFAULT 'confirmed' CHECK (status IN ('confirmed','cancelled','completed')),
    notes TEXT NOT NULL DEFAULT '',
    created_by INTEGER REFERENCES users(id),
    created_at REAL NOT NULL,
    CHECK (end_at > start_at)
);
CREATE INDEX IF NOT EXISTS idx_bookings_fac_time ON facility_bookings(facility_id, status, start_at, end_at);

CREATE TABLE IF NOT EXISTS parking_access_passes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    property_id INTEGER NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    unit_id INTEGER REFERENCES units(id) ON DELETE SET NULL,
    pass_type TEXT NOT NULL
        CHECK (pass_type IN ('season_reserved','season_floating','season_motorcycle','rfid_tag','access_card','ev_log')),
    holder_name TEXT NOT NULL,
    vehicle_plate TEXT NOT NULL DEFAULT '',
    card_uid TEXT NOT NULL DEFAULT '',
    monthly_fee_rm REAL NOT NULL DEFAULT 0.0 CHECK (monthly_fee_rm >= 0),
    one_time_fee_rm REAL NOT NULL DEFAULT 0.0 CHECK (one_time_fee_rm >= 0),
    kwh_used REAL NOT NULL DEFAULT 0.0 CHECK (kwh_used >= 0),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','lost','revoked')),
    issued_at REAL NOT NULL,
    lost_reported_at REAL,
    penalty_rm REAL NOT NULL DEFAULT 0.0 CHECK (penalty_rm >= 0),
    notes TEXT NOT NULL DEFAULT '',
    created_by INTEGER REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_passes_unit ON parking_access_passes(unit_id, status);

CREATE TABLE IF NOT EXISTS invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_no TEXT NOT NULL UNIQUE,
    property_id INTEGER NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    unit_id INTEGER NOT NULL REFERENCES units(id) ON DELETE RESTRICT,
    lease_id INTEGER REFERENCES leases(id) ON DELETE SET NULL,
    charge_type TEXT NOT NULL
        CHECK (charge_type IN ('rent','service_charge','utility','renovation_fee','facility','penalty','other')),
    billing_period TEXT NOT NULL DEFAULT '',
    due_date TEXT NOT NULL,
    subtotal_rm REAL NOT NULL CHECK (subtotal_rm > 0),
    late_interest_rm REAL NOT NULL DEFAULT 0.0 CHECK (late_interest_rm >= 0),
    waived_rm REAL NOT NULL DEFAULT 0.0 CHECK (waived_rm >= 0),
    total_rm REAL NOT NULL CHECK (total_rm >= 0),
    paid_rm REAL NOT NULL DEFAULT 0.0 CHECK (paid_rm >= 0),
    status TEXT NOT NULL DEFAULT 'unpaid' CHECK (status IN ('unpaid','partial','paid','void')),
    notes TEXT NOT NULL DEFAULT '',
    created_by INTEGER REFERENCES users(id),
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_invoices_due_status ON invoices(due_date, status);
CREATE INDEX IF NOT EXISTS idx_invoices_unit_status ON invoices(unit_id, status);

CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    receipt_no TEXT NOT NULL UNIQUE,
    invoice_id INTEGER NOT NULL REFERENCES invoices(id) ON DELETE RESTRICT,
    amount_rm REAL NOT NULL CHECK (amount_rm > 0),
    method TEXT NOT NULL CHECK (method IN ('bank_transfer','fpx','cheque','cash','contra_deposit')),
    reference_no TEXT NOT NULL DEFAULT '',
    idempotency_key TEXT NOT NULL DEFAULT '',
    paid_at TEXT NOT NULL,
    recorded_by INTEGER REFERENCES users(id),
    created_at REAL NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_payments_idemp
    ON payments(idempotency_key) WHERE idempotency_key IS NOT NULL AND idempotency_key != '';

CREATE TABLE IF NOT EXISTS approval_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_key TEXT NOT NULL UNIQUE,
    action_type TEXT NOT NULL,
    threshold_rm REAL NOT NULL DEFAULT 0.0 CHECK (threshold_rm >= 0),
    required_role TEXT NOT NULL,
    requires_stepup_auth INTEGER NOT NULL DEFAULT 0 CHECK (requires_stepup_auth IN (0,1)),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
    description TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS approval_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_key TEXT NOT NULL DEFAULT '',
    action_type TEXT NOT NULL
        CHECK (action_type IN ('vendor_spend','deposit_refund','deposit_deduction','fee_waiver','lease_termination','sublet_request','confidential_share')),
    resource_type TEXT NOT NULL,
    resource_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    amount_rm REAL NOT NULL DEFAULT 0.0 CHECK (amount_rm >= 0),
    requested_by INTEGER REFERENCES users(id),
    requested_by_ai INTEGER NOT NULL DEFAULT 0 CHECK (requested_by_ai IN (0,1)),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected','expired')),
    reviewed_by INTEGER REFERENCES users(id),
    reviewed_at REAL,
    decision_note TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_approvals_status ON approval_requests(status, created_at DESC);

CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    file_ext TEXT NOT NULL,
    storage_relpath TEXT NOT NULL,
    access_tier TEXT NOT NULL DEFAULT 'general'
        CHECK (access_tier IN ('general','department','admin_confidential')),
    department TEXT NOT NULL DEFAULT 'general',
    property_id INTEGER REFERENCES properties(id) ON DELETE SET NULL,
    doc_type TEXT NOT NULL DEFAULT 'sop',
    uploaded_by INTEGER REFERENCES users(id),
    source_document_id INTEGER REFERENCES documents(id) ON DELETE SET NULL,
    indexed_at REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'indexed' CHECK (status IN ('indexed','failed','archived'))
);
CREATE INDEX IF NOT EXISTS idx_docs_scope ON documents(access_tier, department, status);

CREATE TABLE IF NOT EXISTS document_chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_order INTEGER NOT NULL,
    group_key TEXT NOT NULL DEFAULT '',
    text TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    embedding_json TEXT NOT NULL DEFAULT '[]',
    embed_model TEXT NOT NULL DEFAULT '',
    token_count INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_chunks_doc ON document_chunks(document_id, chunk_order);

CREATE VIRTUAL TABLE IF NOT EXISTS document_chunks_fts USING fts5(
    chunk_id UNINDEXED,
    text
);

CREATE TABLE IF NOT EXISTS document_access_grants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    granted_by INTEGER REFERENCES users(id),
    approval_request_id INTEGER REFERENCES approval_requests(id) ON DELETE SET NULL,
    note TEXT NOT NULL DEFAULT '',
    expires_at REAL,
    revoked_at REAL,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_doc_grants_user_doc
    ON document_access_grants(user_id, document_id, revoked_at);

CREATE TABLE IF NOT EXISTS ingestion_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_by INTEGER REFERENCES users(id),
    access_tier TEXT NOT NULL DEFAULT 'general',
    department TEXT NOT NULL DEFAULT 'general',
    doc_type TEXT NOT NULL DEFAULT 'sop',
    total_files INTEGER NOT NULL DEFAULT 0,
    processed_files INTEGER NOT NULL DEFAULT 0,
    indexed_files INTEGER NOT NULL DEFAULT 0,
    skipped_duplicates INTEGER NOT NULL DEFAULT 0,
    failed_files INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','running','completed','failed')),
    summary_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL,
    finished_at REAL
);

CREATE TABLE IF NOT EXISTS ingestion_job_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL REFERENCES ingestion_jobs(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    sha256 TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','indexed','duplicate','failed')),
    error_message TEXT NOT NULL DEFAULT '',
    document_id INTEGER REFERENCES documents(id) ON DELETE SET NULL,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ingest_items_job ON ingestion_job_items(job_id, id);

CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    context_property_id INTEGER REFERENCES properties(id) ON DELETE SET NULL,
    context_unit_id INTEGER REFERENCES units(id) ON DELETE SET NULL,
    archived_at REAL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_conversations_user ON conversations(user_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user','assistant')),
    content TEXT NOT NULL,
    cards_json TEXT NOT NULL DEFAULT '[]',
    sources_json TEXT NOT NULL DEFAULT '[]',
    stats_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id, id);

CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    rating INTEGER NOT NULL CHECK (rating IN (-1, 1)),
    reason TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS agent_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    conversation_id INTEGER REFERENCES conversations(id) ON DELETE SET NULL,
    intent TEXT NOT NULL DEFAULT '',
    tools_called_json TEXT NOT NULL DEFAULT '[]',
    hitl_triggered INTEGER NOT NULL DEFAULT 0 CHECK (hitl_triggered IN (0,1)),
    model TEXT NOT NULL DEFAULT '',
    latency_ms INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'ok',
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS rag_cache (
    cache_key TEXT PRIMARY KEY,
    scope_hash TEXT NOT NULL,
    answer_text TEXT NOT NULL,
    sources_json TEXT NOT NULL DEFAULT '[]',
    hit_count INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS visitor_preregistrations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reference_no TEXT NOT NULL UNIQUE,
    property_id INTEGER NOT NULL REFERENCES properties(id),
    unit_id INTEGER NOT NULL REFERENCES units(id),
    unit_code TEXT NOT NULL,
    visitor_name TEXT NOT NULL,
    vehicle_plate TEXT NOT NULL DEFAULT '',
    visit_date TEXT NOT NULL,
    purpose TEXT NOT NULL DEFAULT 'visitor',
    status TEXT NOT NULL DEFAULT 'expected' CHECK (status IN ('expected','checked_in','checked_out','cancelled')),
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_visitor_date ON visitor_preregistrations(visit_date, status);

CREATE TABLE IF NOT EXISTS workspaces (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    department_code TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    skill_slug TEXT NOT NULL DEFAULT '',
    visibility TEXT NOT NULL DEFAULT 'department'
        CHECK (visibility IN ('department','open','private')),
    created_by INTEGER REFERENCES users(id),
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS workspace_members (
    workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    access_level TEXT NOT NULL DEFAULT 'viewer'
        CHECK (access_level IN ('owner','editor','viewer')),
    invited_by INTEGER REFERENCES users(id),
    joined_at REAL NOT NULL,
    PRIMARY KEY (workspace_id, user_id)
);

CREATE TABLE IF NOT EXISTS workspace_posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    author_id INTEGER REFERENCES users(id),
    kind TEXT NOT NULL DEFAULT 'brief'
        CHECK (kind IN ('brief','decision','task','handoff')),
    title TEXT NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    pinned INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ws_posts ON workspace_posts(workspace_id, id DESC);

CREATE TABLE IF NOT EXISTS war_room_missions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    prompt TEXT NOT NULL,
    requested_by INTEGER REFERENCES users(id),
    status TEXT NOT NULL DEFAULT 'awaiting_approval'
        CHECK (status IN ('deliberating','awaiting_approval','approved','rejected')),
    decision_summary TEXT NOT NULL DEFAULT '',
    approved_by INTEGER REFERENCES users(id),
    approved_at REAL,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS war_room_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mission_id INTEGER NOT NULL REFERENCES war_room_missions(id) ON DELETE CASCADE,
    agent_role TEXT NOT NULL,
    agent_name TEXT NOT NULL,
    stance TEXT NOT NULL DEFAULT 'proposal',
    content TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_war_msgs ON war_room_messages(mission_id, id ASC);

CREATE TABLE IF NOT EXISTS training_pairs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question TEXT NOT NULL,
    approved_answer TEXT NOT NULL,
    department TEXT NOT NULL DEFAULT 'general',
    source_message_id INTEGER,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending','approved','rejected')),
    submitted_by INTEGER REFERENCES users(id),
    reviewed_by INTEGER REFERENCES users(id),
    reviewed_at REAL,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS telegram_dispatches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_kind TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'info',
    redacted_message TEXT NOT NULL,
    delivered INTEGER NOT NULL DEFAULT 0 CHECK (delivered IN (0,1)),
    status_note TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'operations',
    priority TEXT NOT NULL DEFAULT 'normal' CHECK (priority IN ('high','normal','low')),
    status TEXT NOT NULL DEFAULT 'todo' CHECK (status IN ('backlog','todo','in_progress','review','done')),
    due_date TEXT NOT NULL DEFAULT '',
    assignee_id INTEGER REFERENCES users(id),
    created_by INTEGER REFERENCES users(id),
    unit_code TEXT NOT NULL DEFAULT '',
    meeting_at TEXT NOT NULL DEFAULT '',
    meeting_link TEXT NOT NULL DEFAULT '',
    outlook_sync_state TEXT NOT NULL DEFAULT 'local',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status, due_date);
"""


_DEFAULT_OFFICES = {
    "management": "Wisma DRB-Hicom - Level 6",
    "pmo": "Wisma DRB-Hicom - Level 5",
    "finance": "Wisma DRB-Hicom - Level 4",
    "hr": "Wisma DRB-Hicom - Level 3",
    "it": "Wisma DRB-Hicom - Level 3",
    "leasing": "Wisma DRB-Hicom - Level 2",
    "sales": "Wisma DRB-Hicom - Level 2",
    "project": "Wisma DRB-Hicom - Level 2",
    "maintenance": "Wisma DRB-Hicom - Level 1",
    "front_desk": "Wisma DRB-Hicom - Level 1",
    "general": "Wisma DRB-Hicom - Level 1",
}

_OFFICE_LOCATIONS = tuple(
    f"Wisma DRB-Hicom - Level {level}" for level in range(1, 7)
)

# Rebuild target for pre-v6 databases whose users.department CHECK only allowed six values.
# Child tables keep their `REFERENCES users(id)` clauses because the table is dropped and the new
# one renamed into place, rather than renaming the legacy table (which would rewrite child FKs).
_USERS_REBUILD_SQL = """
CREATE TABLE users_new (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'front_desk'
        CHECK (role IN ('super_admin','pmo_manager','leasing_officer','maintenance_tech','finance_officer','front_desk')),
    department TEXT NOT NULL DEFAULT 'front_desk'
        CHECK (department IN ('management','pmo','leasing','maintenance','finance','front_desk','general','hr','sales','it','project')),
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending','active','disabled')),
    job_title TEXT NOT NULL DEFAULT '',
    office_location TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    voice_enabled INTEGER NOT NULL DEFAULT 0,
    avatar_updated_at REAL,
    created_at REAL NOT NULL,
    approved_at REAL,
    approved_by INTEGER REFERENCES users(id),
    last_login REAL
);
"""


def _migrate_users_departments() -> None:
    """Expand the users.department CHECK in place, preserving every row and id."""
    con = connect()
    try:
        row = con.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'users'"
        ).fetchone()
        if not row or "'general'" in (row["sql"] or ""):
            return

        # Foreign keys must be disabled before the transaction starts, otherwise DROP TABLE users
        # fails while 30+ child tables still reference it.
        con.execute("PRAGMA foreign_keys = OFF")
        con.execute("BEGIN IMMEDIATE")
        try:
            con.execute("DROP TABLE IF EXISTS users_new")
            con.execute(_USERS_REBUILD_SQL)
            columns = [r["name"] for r in con.execute("PRAGMA table_info(users)").fetchall()]
            quoted = ", ".join(f'"{c}"' for c in columns)
            con.execute(f"INSERT INTO users_new ({quoted}) SELECT {quoted} FROM users")
            con.execute("DROP TABLE users")
            con.execute("ALTER TABLE users_new RENAME TO users")
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
    finally:
        con.close()


def init_db() -> None:
    with session(write=True) as con:
        con.executescript(SCHEMA_SQL)
        cols = {row["name"] for row in con.execute("PRAGMA table_info(users)").fetchall()}
        if "office_location" not in cols:
            con.execute("ALTER TABLE users ADD COLUMN office_location TEXT NOT NULL DEFAULT ''")
        doc_cols = {row["name"] for row in con.execute("PRAGMA table_info(documents)").fetchall()}
        if "source_document_id" not in doc_cols:
            con.execute("ALTER TABLE documents ADD COLUMN source_document_id INTEGER REFERENCES documents(id) ON DELETE SET NULL")
        pair_cols = {row["name"] for row in con.execute("PRAGMA table_info(training_pairs)").fetchall()}
        if "source_document_id" not in pair_cols:
            con.execute("ALTER TABLE training_pairs ADD COLUMN source_document_id INTEGER REFERENCES documents(id) ON DELETE SET NULL")
        office_marks = ", ".join("?" for _ in _OFFICE_LOCATIONS)
        for dept, loc in _DEFAULT_OFFICES.items():
            con.execute(
                f"UPDATE users SET office_location = ? WHERE department = ? "
                f"AND (office_location IS NULL OR office_location NOT IN ({office_marks}))",
                (loc, dept, *_OFFICE_LOCATIONS),
            )
        con.execute(
            "INSERT OR REPLACE INTO schema_version(version, applied_at) VALUES (?, ?)",
            (SCHEMA_VERSION, time.time()),
        )
    _migrate_users_departments()
