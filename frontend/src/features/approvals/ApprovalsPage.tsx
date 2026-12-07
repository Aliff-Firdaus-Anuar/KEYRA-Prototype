import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Plus, ShieldCheck, X } from "lucide-react";
import { apiFetch, ApiError, formatRM } from "../../api/client";
import type { ApprovalRequest, ApprovalRule } from "../../types";
import { useAuth } from "../auth/AuthContext";
import { StatusBadge } from "../../components/StatusBadge";
import { StepUpModal } from "../../components/StepUpModal";

export function ApprovalsPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const isApprover = ["super_admin", "pmo_manager", "finance_officer"].includes(user?.role ?? "");

  const [statusFilter, setStatusFilter] = useState("pending");
  const [error, setError] = useState("");
  const [pendingStepUp, setPendingStepUp] = useState<{ label: string; run: () => Promise<void> } | null>(null);
  const [showNew, setShowNew] = useState(false);

  // Submit form
  const [actionType, setActionType] = useState("fee_waiver");
  const [resourceType, setResourceType] = useState("invoice");
  const [resourceId, setResourceId] = useState("1");
  const [title, setTitle] = useState("");
  const [amountRm, setAmountRm] = useState("100");

  const rulesQ = useQuery({
    queryKey: ["approval-rules"],
    queryFn: () => apiFetch<{ rules: ApprovalRule[] }>("/api/approvals/rules"),
  });
  const reqsQ = useQuery({
    queryKey: ["approval-requests", statusFilter],
    queryFn: () => {
      const p = statusFilter ? `?status=${statusFilter}` : "";
      return apiFetch<{ requests: ApprovalRequest[] }>(`/api/approvals${p}`);
    },
  });

  async function decide(req: ApprovalRequest, decision: "approved" | "rejected") {
    setError("");
    const exec = async () => {
      await apiFetch(`/api/approvals/${req.id}/decide`, {
        method: "POST",
        body: JSON.stringify({
          decision,
          note: decision === "approved" ? "Approved via HITL Inbox" : "Rejected via HITL Inbox",
        }),
      });
      await qc.invalidateQueries({ queryKey: ["approval-requests"] });
      await qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
      await qc.invalidateQueries({ queryKey: ["finance-invoices"] });
      await qc.invalidateQueries({ queryKey: ["finance-arrears"] });
      await qc.invalidateQueries({ queryKey: ["work-orders"] });
    };
    try {
      await exec();
    } catch (err) {
      if (err instanceof ApiError && err.code === "STEPUP_REQUIRED") {
        setPendingStepUp({ label: `${decision} ${req.title}`, run: exec });
      } else {
        setError(err instanceof ApiError ? err.message : "Decision failed.");
      }
    }
  }

  async function submitNew(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      await apiFetch("/api/approvals", {
        method: "POST",
        body: JSON.stringify({
          action_type: actionType,
          resource_type: resourceType,
          resource_id: Number(resourceId),
          title,
          amount_rm: Number(amountRm) || 0,
        }),
      });
      setTitle("");
      setShowNew(false);
      await qc.invalidateQueries({ queryKey: ["approval-requests"] });
      await qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to submit approval request.");
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-kicker">Governance · Level 2 Human-in-the-Loop</div>
          <h1 className="page-title">HITL Approval Inbox</h1>
          <p className="page-subtitle">Level 2 human governance gates for payouts, waivers, vendor quotes &gt; RM500, and lease actions</p>
        </div>
        <button type="button" className="btn btn-primary" onClick={() => { setError(""); setShowNew(true); }}>
          <Plus size={15} /> Submit Request
        </button>
      </div>

      {error && <div className="alert-banner" style={{ marginBottom: 16 }}>{error}</div>}

      <section className="panel" style={{ marginBottom: 18 }}>
        <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: 10 }}>
          <h2 style={{ margin: 0, fontSize: 15 }}>Active Governance Rules</h2>
          <select className="select" style={{ maxWidth: 180 }} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="pending">Pending Only</option>
            <option value="">All Requests</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
          </select>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 10 }}>
          {rulesQ.data?.rules.map((r) => (
            <div key={r.id} style={{ padding: "10px 12px", background: "var(--surface-2)", border: "1px solid var(--border)", borderRadius: "var(--radius-sm)" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                <strong className="mono" style={{ fontSize: 12 }}>{r.action_type}</strong>
                {Boolean(r.requires_stepup_auth) && (
                  <span className="badge badge-warn"><ShieldCheck size={11} /> Step-Up</span>
                )}
              </div>
              <div style={{ fontSize: 12, color: "var(--muted)", marginTop: 4 }}>{r.description}</div>
            </div>
          ))}
        </div>
      </section>

      <section className="panel">
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr><th>ID</th><th>Action</th><th>Request</th><th>Amount (RM)</th><th>Requested By</th><th>Status</th><th>Decision</th></tr>
            </thead>
            <tbody>
              {reqsQ.data?.requests.length ? (
                reqsQ.data.requests.map((req) => (
                  <tr key={req.id}>
                    <td className="mono">#{req.id}</td>
                    <td className="mono">{req.action_type}</td>
                    <td>
                      <div style={{ fontWeight: 500 }}>{req.title}</div>
                      <div style={{ fontSize: 11, color: "var(--muted)" }}>
                        {req.resource_type} #{req.resource_id} {req.requested_by_ai ? "· AI Drafted" : ""}
                      </div>
                    </td>
                    <td className="tabular" style={{ fontWeight: 600 }}>{formatRM(req.amount_rm)}</td>
                    <td>{req.requested_by_name || "System"}</td>
                    <td><StatusBadge status={req.status} /></td>
                    <td>
                      {req.status === "pending" && isApprover ? (
                        <div className="row-actions">
                          <button type="button" className="btn btn-primary btn-sm" onClick={() => void decide(req, "approved")}>
                            <Check size={13} /> Approve
                          </button>
                          <button type="button" className="btn btn-danger btn-sm" onClick={() => void decide(req, "rejected")}>
                            <X size={13} /> Reject
                          </button>
                        </div>
                      ) : (
                        <span style={{ fontSize: 12, color: "var(--muted)" }}>
                          {req.reviewed_by_name ? `${req.reviewed_by_name}: ${req.decision_note}` : "—"}
                        </span>
                      )}
                    </td>
                  </tr>
                ))
              ) : (
                <tr><td colSpan={7} style={{ color: "var(--muted)" }}>No approval requests in this view.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {showNew && (
        <div className="overlay-center" role="dialog" aria-modal="true" aria-label="Submit Approval Request">
          <div className="modal">
            <div className="modal-header">
              <h3 className="modal-title">Submit Approval Request</h3>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowNew(false)}><X size={16} /></button>
            </div>
            <form onSubmit={submitNew} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div className="form-grid">
                <div className="field">
                  <label>Action Type</label>
                  <select
                    className="select"
                    value={actionType}
                    onChange={(e) => {
                      const v = e.target.value;
                      setActionType(v);
                      setResourceType(v === "fee_waiver" ? "invoice" : v === "vendor_spend" ? "work_order" : "lease");
                    }}
                  >
                    <option value="fee_waiver">Fee / Interest Waiver</option>
                    <option value="deposit_refund">Deposit Refund</option>
                    <option value="deposit_deduction">Deposit Deduction</option>
                    <option value="vendor_spend">Vendor Spend (&gt; RM500)</option>
                    <option value="lease_termination">Lease Termination</option>
                    <option value="sublet_request">Sublet Request</option>
                  </select>
                </div>
                <div className="field"><label>Resource ID</label><input type="number" min="1" className="input" value={resourceId} onChange={(e) => setResourceId(e.target.value)} required /></div>
                <div className="field"><label>Amount (RM)</label><input type="number" step="0.01" min="0" className="input" value={amountRm} onChange={(e) => setAmountRm(e.target.value)} /></div>
              </div>
              <div className="field"><label>Title / Justification</label><input className="input" value={title} onChange={(e) => setTitle(e.target.value)} required /></div>
              <div className="row-actions" style={{ justifyContent: "flex-end" }}>
                <button type="button" className="btn" onClick={() => setShowNew(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary">Submit</button>
              </div>
            </form>
          </div>
        </div>
      )}

      <StepUpModal
        open={pendingStepUp !== null}
        actionLabel={pendingStepUp?.label ?? ""}
        onClose={() => setPendingStepUp(null)}
        onVerified={async () => {
          const act = pendingStepUp;
          setPendingStepUp(null);
          if (act) await act.run();
        }}
      />
    </div>
  );
}
