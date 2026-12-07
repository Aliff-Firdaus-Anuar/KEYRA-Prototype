interface StatusBadgeProps {
  status: string;
}

const LABELS: Record<string, { text: string; tone: string }> = {
  occupied: { text: "Occupied", tone: "badge-ok" },
  active: { text: "Active", tone: "badge-ok" },
  vacant: { text: "Vacant", tone: "badge-info" },
  expiring_90d: { text: "Expiring <=90d", tone: "badge-warn" },
  notice_given: { text: "Notice Given", tone: "badge-warn" },
  pending: { text: "Pending", tone: "badge-warn" },
  renovation: { text: "Renovation", tone: "badge-warn" },
  maintenance: { text: "Maintenance", tone: "badge-danger" },
  disabled: { text: "Disabled", tone: "badge-danger" },
  terminated: { text: "Terminated", tone: "badge-muted" },
  expired: { text: "Expired", tone: "badge-muted" },
  draft: { text: "Draft", tone: "badge-muted" },
  emergency: { text: "Emergency · 4h", tone: "badge-danger" },
  urgent: { text: "Urgent · 24h", tone: "badge-warn" },
  normal: { text: "Normal · 3d", tone: "badge-info" },
  on_track: { text: "SLA On Track", tone: "badge-ok" },
  at_risk: { text: "SLA At Risk", tone: "badge-warn" },
  breached: { text: "SLA Breached", tone: "badge-danger" },
  met: { text: "SLA Met", tone: "badge-ok" },
  open: { text: "Open", tone: "badge-info" },
  triaged: { text: "Triaged", tone: "badge-info" },
  awaiting_approval: { text: "Awaiting Approval", tone: "badge-warn" },
  in_progress: { text: "In Progress", tone: "badge-warn" },
  resolved: { text: "Resolved", tone: "badge-ok" },
  closed: { text: "Closed", tone: "badge-muted" },
  submitted: { text: "1. Submitted", tone: "badge-muted" },
  docs_verified: { text: "2. Docs Verified", tone: "badge-info" },
  deposit_paid: { text: "3. Deposit Paid", tone: "badge-info" },
  approved: { text: "4. Approved", tone: "badge-ok" },
  completed: { text: "6. Completed", tone: "badge-ok" },
  confirmed: { text: "Confirmed", tone: "badge-ok" },
  cancelled: { text: "Cancelled", tone: "badge-muted" },
  lost: { text: "Lost (+RM30)", tone: "badge-danger" },
  revoked: { text: "Revoked", tone: "badge-muted" },
  unpaid: { text: "Unpaid", tone: "badge-danger" },
  partial: { text: "Partial", tone: "badge-warn" },
  paid: { text: "Paid", tone: "badge-ok" },
  void: { text: "Void", tone: "badge-muted" },
  rejected: { text: "Rejected", tone: "badge-danger" },
};

export function StatusBadge({ status }: StatusBadgeProps) {
  const cfg = LABELS[status] ?? { text: status, tone: "badge-muted" };
  return <span className={`badge ${cfg.tone}`}>{cfg.text}</span>;
}
