export type Role =
  | "super_admin"
  | "pmo_manager"
  | "leasing_officer"
  | "maintenance_tech"
  | "finance_officer"
  | "front_desk";

export type OccupancyStatus =
  | "occupied"
  | "vacant"
  | "expiring_90d"
  | "renovation"
  | "maintenance";

export interface User {
  id: number;
  email: string;
  name: string;
  role: Role;
  department: string;
  status: "pending" | "active" | "disabled";
  job_title: string;
  office_location?: string;
  phone: string;
  avatar_updated_at?: number | null;
  last_login?: number | null;
  last_reauth_at?: number | null;
  created_at?: number;
}

export interface Property {
  id: number;
  code: string;
  name: string;
  property_type: "commercial" | "retail" | "residential" | "mixed";
  address: string;
  city: string;
  total_floors: number;
  management_fee_rate: number;
  status: string;
  unit_count?: number;
  occupied_count?: number;
  vacant_count?: number;
}

export interface Owner {
  id: number;
  full_name: string;
  entity_type: "individual" | "corporate";
  id_number_masked: string;
  email: string;
  phone: string;
  bank_name: string;
  bank_account_masked: string;
  unit_count?: number;
}

export interface Unit {
  id: number;
  property_id: number;
  property_code: string;
  property_name: string;
  owner_id: number | null;
  owner_name: string | null;
  unit_code: string;
  floor: string;
  zone: string;
  category: string;
  sqft: number;
  base_rent_rm: number;
  service_charge_rm: number;
  occupancy_status: OccupancyStatus;
  notes: string;
  active_lease_id?: number | null;
  active_lease_no?: string | null;
  lease_end_date?: string | null;
  active_rent_rm?: number | null;
  tenant_name?: string | null;
  tenant_company?: string | null;
}

export interface Tenant {
  id: number;
  full_name: string;
  company_name: string;
  tenant_type: "individual" | "corporate";
  id_number_masked: string;
  email: string;
  phone: string;
  emergency_contact: string;
  status: string;
  active_leases?: number;
}

export interface Lease {
  id: number;
  lease_no: string;
  unit_id: number;
  unit_code: string;
  property_id: number;
  property_code: string;
  property_name: string;
  tenant_id: number;
  tenant_name: string;
  tenant_company: string;
  tenant_type?: "individual" | "corporate";
  tenant_id_masked?: string;
  tenant_email?: string;
  tenant_phone?: string;
  start_date: string;
  end_date: string;
  monthly_rent_rm: number;
  service_charge_rm: number;
  security_deposit_rm: number;
  utility_deposit_rm: number;
  billing_day: number;
  sublet_allowed: number;
  status: "draft" | "active" | "notice_given" | "expired" | "terminated";
  checklist_done?: number;
  checklist_total?: number;
}

export interface LeaseChecklistStep {
  id: number;
  lease_id: number;
  step_order: number;
  step_key: string;
  title: string;
  is_done: number;
  completed_by_name?: string | null;
  completed_at?: number | null;
  notes: string;
}

export interface DepositEntry {
  id: number;
  lease_id: number;
  unit_id: number;
  deposit_type: "security" | "utility" | "renovation";
  entry_type: "received" | "deduction" | "refund" | "forfeit";
  amount_rm: number;
  description: string;
  recorded_by_name?: string | null;
  created_at: number;
}

export interface LeaseNotice {
  id: number;
  lease_id: number;
  notice_type: "renewal_90d" | "termination_60d" | "sublet_request";
  notice_date: string;
  effective_date: string;
  move_out_inspection_at: string;
  refund_due_date: string;
  status: string;
  notes: string;
}

export interface Unit360 {
  unit: Unit;
  property: Property;
  owner: Owner | null;
  active_lease: Lease | null;
  checklists: LeaseChecklistStep[];
  deposits: DepositEntry[];
  deposit_summary_rm: {
    security: number;
    utility: number;
    renovation: number;
    total_held_rm: number;
  };
  notices: LeaseNotice[];
  lease_history: Lease[];
  work_orders?: WorkOrder[];
  renovation_permits?: RenovationPermit[];
  parking_passes?: ParkingPass[];
}

export interface DashboardSummary {
  total_properties: number;
  total_units: number;
  occupied_units: number;
  vacant_units: number;
  unavailable_units: number;
  occupancy_pct: number;
  active_leases: number;
  monthly_rent_roll_rm: number;
  expiring_90d_count: number;
  incomplete_handovers_count: number;
  deposit_refunds_due_count: number;
  total_deposits_held_rm: number;
  deposits_by_type: Record<string, number>;
  open_work_orders?: number;
  emergency_open_count?: number;
  sla_breached_count?: number;
  sla_compliance_pct?: number;
  active_permits_count?: number;
  confirmed_bookings_count?: number;
  active_passes_count?: number;
  total_billed_rm?: number;
  total_collected_rm?: number;
  collection_rate_pct?: number;
  total_arrears_rm?: number;
  arrears_aging?: Record<string, number>;
  pending_approvals_count?: number;
}

export interface LifecycleAlerts {
  expiring_90d: Array<{
    id: number;
    lease_no: string;
    unit_id: number;
    unit_code: string;
    property_code: string;
    tenant_name: string;
    tenant_company: string;
    end_date: string;
    monthly_rent_rm: number;
    days_remaining: number;
    status: string;
  }>;
  pending_handovers: Array<{
    id: number;
    lease_no: string;
    unit_id: number;
    unit_code: string;
    property_code: string;
    tenant_name: string;
    start_date: string;
    done_steps: number;
    total_steps: number;
  }>;
  refunds_due_30d: Array<{
    notice_id: number;
    lease_id: number;
    lease_no: string;
    unit_id: number;
    unit_code: string;
    property_code: string;
    tenant_name: string;
    effective_date: string;
    refund_due_date: string;
    days_remaining: number | null;
    security_deposit_rm: number;
    utility_deposit_rm: number;
  }>;
}

export interface AuditEvent {
  id: number;
  ts: number;
  actor_email: string;
  action: string;
  resource_type: string;
  resource_id: string;
  detail_redacted: string;
  result: string;
  ip: string;
}

export interface Vendor {
  id: number;
  company_name: string;
  trade: string;
  contact_person: string;
  hotline_24h: string;
  email: string;
  callout_fee_rm: number;
  sla_score_pct: number;
  is_approved: number;
  notes: string;
}

export interface WorkOrder {
  id: number;
  ticket_no: string;
  property_id: number;
  property_code?: string;
  property_name?: string;
  unit_id: number | null;
  unit_code?: string | null;
  vendor_id: number | null;
  vendor_name?: string | null;
  vendor_hotline?: string | null;
  category: string;
  severity: "emergency" | "urgent" | "normal";
  responsibility: "landlord" | "tenant" | "common_area";
  title: string;
  description: string;
  sla_hours: number;
  sla_due_at: number;
  sla_state?: "on_track" | "at_risk" | "breached" | "met";
  sla_remaining_minutes?: number;
  estimated_cost_rm: number;
  actual_cost_rm: number;
  requires_approval: number;
  status: "open" | "triaged" | "awaiting_approval" | "in_progress" | "resolved" | "closed";
  assigned_to: number | null;
  assigned_to_name?: string | null;
  created_at: number;
}

export interface WorkOrderComment {
  id: number;
  work_order_id: number;
  author_name: string;
  kind: string;
  body: string;
  created_at: number;
}

export interface PmSchedule {
  id: number;
  property_id: number;
  property_code?: string;
  title: string;
  category: string;
  vendor_id: number | null;
  vendor_name?: string | null;
  frequency: string;
  checklist: string[];
  next_due_at: string;
  last_completed_at: number | null;
  is_active: number;
}

export interface RenovationPermit {
  id: number;
  permit_no: string;
  unit_id: number;
  unit_code?: string;
  property_code?: string;
  contractor_name: string;
  contractor_ic_masked: string;
  scope_summary: string;
  hacking_hours: string;
  start_date: string;
  end_date: string;
  deposit_rm: number;
  admin_fee_rm: number;
  penalty_rm: number;
  violation_count: number;
  step_status: "submitted" | "docs_verified" | "deposit_paid" | "approved" | "in_progress" | "completed";
  notes: string;
}

export interface Facility {
  id: number;
  property_id: number;
  property_code?: string;
  name: string;
  facility_type: string;
  hourly_rate_rm: number;
  deposit_rm: number;
  max_capacity: number;
}

export interface FacilityBooking {
  id: number;
  booking_no: string;
  facility_id: number;
  facility_name?: string;
  property_code?: string;
  unit_id: number | null;
  unit_code?: string | null;
  booked_by_name: string;
  start_at: string;
  end_at: string;
  visitor_pass_count: number;
  fee_rm: number;
  deposit_rm: number;
  status: "confirmed" | "cancelled" | "completed";
  notes: string;
}

export interface ParkingPass {
  id: number;
  property_id: number;
  property_code?: string;
  unit_id: number | null;
  unit_code?: string | null;
  pass_type: string;
  holder_name: string;
  vehicle_plate: string;
  card_uid: string;
  monthly_fee_rm: number;
  one_time_fee_rm: number;
  kwh_used: number;
  status: "active" | "lost" | "revoked";
  penalty_rm: number;
}

export interface Invoice {
  id: number;
  invoice_no: string;
  property_id: number;
  property_code?: string;
  unit_id: number;
  unit_code?: string;
  lease_id: number | null;
  lease_no?: string | null;
  tenant_name?: string | null;
  tenant_company?: string | null;
  charge_type: string;
  billing_period: string;
  due_date: string;
  subtotal_rm: number;
  late_interest_rm: number;
  waived_rm: number;
  total_rm: number;
  paid_rm: number;
  balance_rm?: number;
  days_overdue?: number;
  bucket?: string;
  status: "unpaid" | "partial" | "paid" | "void";
  notes: string;
}

export interface ApprovalRule {
  id: number;
  rule_key: string;
  action_type: string;
  threshold_rm: number;
  required_role: string;
  requires_stepup_auth: number;
  description: string;
}

export interface ApprovalRequest {
  id: number;
  rule_key: string;
  action_type: string;
  resource_type: string;
  resource_id: number;
  title: string;
  payload_json: string;
  amount_rm: number;
  requested_by_name?: string | null;
  requested_by_ai: number;
  status: "pending" | "approved" | "rejected" | "expired";
  reviewed_by_name?: string | null;
  reviewed_at?: number | null;
  decision_note: string;
  created_at: number;
}

export interface BackupEntry {
  filename: string;
  zip_size_bytes: number;
  created_at: number;
}

export type CopilotPersona = "executive" | "jarvis" | "friendly_my";

export interface CopilotModelOption {
  id: string;
  label: string;
  tier: string;
  description?: string;
  available: boolean;
}

export interface QueryNormalization {
  original: string;
  normalized: string;
  changed: boolean;
  detected_style: string;
  notes: string[];
  unit_code?: string | null;
}

export interface ChatAttachment {
  filename: string;
  file_ext?: string;
  category: string;
  size_bytes?: number;
  sha256_short?: string;
  summary: string;
  extracted_text: string;
}

export interface AiCard {
  type:
    | "Unit360Card"
    | "SlaStatusCard"
    | "DepositRefundCard"
    | "ApprovalGateCard"
    | "DraftNoticeCard"
    | "PortfolioKpiCard"
    | "LeaseRadarCard"
    | "SecurityPulseCard"
    | "TaskDraftCard"
    | "AttachmentCard";
  [key: string]: unknown;
}

export interface AgentStep {
  step: string;
  tool: string;
  status: string;
  detail: string;
}

export interface RagSource {
  citation: number;
  filename: string;
  access_tier: string;
  department: string;
  doc_type?: string;
  score: number;
  text: string;
}

export interface CopilotChatResponse {
  conversation_id: number;
  message_id: number;
  content: string;
  cards: AiCard[];
  sources: RagSource[];
  grounded_policy?: boolean;
  sources_visible?: boolean;
  abstained: boolean;
  cache_hit: boolean;
  rag_engine?: string;
  contextualized?: boolean;
  agent_steps?: AgentStep[];
  follow_ups?: string[];
  normalization?: QueryNormalization;
  persona?: CopilotPersona;
  model_used?: string;
  speech_text?: string;
  lang: "en" | "ms";
  tools_called: string[];
  latency_ms: number;
}

export interface ConversationSummary {
  id: number;
  title: string;
  archived_at?: number | null;
  updated_at: number;
}

export interface KnowledgeDoc {
  id: number;
  filename: string;
  file_ext: string;
  access_tier: "general" | "department" | "admin_confidential";
  department: string;
  doc_type: string;
  chunk_count?: number;
  uploaded_by_name?: string;
  indexed_at: number;
}
