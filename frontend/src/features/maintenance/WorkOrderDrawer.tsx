import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, X } from "lucide-react";
import { apiFetch, ApiError, formatRM, formatDateTimeDMY } from "../../api/client";
import type { Vendor, WorkOrder, WorkOrderComment } from "../../types";
import { useAuth } from "../auth/AuthContext";
import { StatusBadge } from "../../components/StatusBadge";

interface WorkOrderDetailPayload {
  work_order: WorkOrder;
  comments: WorkOrderComment[];
}

export function WorkOrderDrawer({
  workOrderId,
  vendors,
  onClose,
}: {
  workOrderId: number | null;
  vendors: Vendor[];
  onClose: () => void;
}) {
  const { user } = useAuth();
  const qc = useQueryClient();
  const isManager = ["super_admin", "pmo_manager"].includes(user?.role ?? "");
  const canUpdate = ["super_admin", "pmo_manager", "maintenance_tech"].includes(user?.role ?? "");

  const [commentBody, setCommentBody] = useState("");
  const [actualCost, setActualCost] = useState("");
  const [error, setError] = useState("");

  const detailQ = useQuery({
    queryKey: ["work-order-detail", workOrderId],
    queryFn: () => apiFetch<WorkOrderDetailPayload>(`/api/work-orders/${workOrderId}`),
    enabled: workOrderId !== null,
  });

  if (workOrderId === null) return null;

  async function refresh() {
    await qc.invalidateQueries({ queryKey: ["work-order-detail", workOrderId] });
    await qc.invalidateQueries({ queryKey: ["work-orders"] });
    await qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
  }

  async function updateField(patch: Record<string, unknown>) {
    if (workOrderId === null) return;
    setError("");
    try {
      await apiFetch(`/api/work-orders/${workOrderId}`, {
        method: "PATCH",
        body: JSON.stringify(patch),
      });
      await refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Update failed.");
    }
  }

  async function approveSpend() {
    if (workOrderId === null) return;
    setError("");
    try {
      await apiFetch(`/api/work-orders/${workOrderId}/approve`, {
        method: "POST",
        body: JSON.stringify({ note: "Approved via Maintenance Workspace" }),
      });
      await refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Approval failed.");
    }
  }

  async function submitComment(e: FormEvent) {
    e.preventDefault();
    if (!commentBody.trim() || workOrderId === null) return;
    setError("");
    try {
      await apiFetch(`/api/work-orders/${workOrderId}/comments`, {
        method: "POST",
        body: JSON.stringify({ body: commentBody }),
      });
      setCommentBody("");
      await refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to post comment.");
    }
  }

  const wo = detailQ.data?.work_order;
  const comments = detailQ.data?.comments ?? [];

  return (
    <div className="overlay" onClick={onClose}>
      <aside className="drawer" role="dialog" aria-modal="true" aria-label="Work Order Detail" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div>
            <div className="brand-eyebrow">Maintenance Work Order</div>
            <h2 className="modal-title" style={{ marginTop: 4 }}>
              {wo ? `${wo.ticket_no} · ${wo.title}` : "Loading..."}
            </h2>
          </div>
          <button type="button" className="btn btn-ghost btn-sm" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>

        {error && <div className="alert-banner">{error}</div>}

        {wo && (
          <>
            <div className="kv-grid">
              <div>
                <div className="kv-label">Location</div>
                <div className="kv-val mono">{wo.property_code} {wo.unit_code ? `· ${wo.unit_code}` : "(Common Area)"}</div>
              </div>
              <div>
                <div className="kv-label">Severity / SLA</div>
                <div className="kv-val"><StatusBadge status={wo.severity} /></div>
              </div>
              <div>
                <div className="kv-label">Status</div>
                <div className="kv-val"><StatusBadge status={wo.status} /></div>
              </div>
              <div>
                <div className="kv-label">SLA Health</div>
                <div className="kv-val"><StatusBadge status={wo.sla_state ?? "on_track"} /></div>
              </div>
              <div>
                <div className="kv-label">Responsibility</div>
                <div className="kv-val" style={{ textTransform: "capitalize" }}>{wo.responsibility.replace("_", " ")}</div>
              </div>
              <div>
                <div className="kv-label">Estimated / Actual Cost</div>
                <div className="kv-val tabular">{formatRM(wo.estimated_cost_rm)} / {formatRM(wo.actual_cost_rm)}</div>
              </div>
            </div>

            {wo.description && (
              <div style={{ fontSize: 13, color: "var(--muted)", whiteSpace: "pre-line" }}>
                {wo.description}
              </div>
            )}

            {wo.status === "awaiting_approval" && isManager && (
              <div className="alert-banner" style={{ borderColor: "rgba(212, 162, 76, 0.5)", background: "rgba(212, 162, 76, 0.12)", color: "var(--text)" }}>
                <div className="row-actions" style={{ justifyContent: "space-between" }}>
                  <span>Exceeds RM 500.00 threshold ({formatRM(wo.estimated_cost_rm)}). PMO/Admin approval required.</span>
                  <button type="button" className="btn btn-primary btn-sm" onClick={() => void approveSpend()}>
                    <CheckCircle2 size={14} /> Approve Spend
                  </button>
                </div>
              </div>
            )}

            {canUpdate && (
              <section style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                <h3 style={{ margin: 0, fontSize: 14 }}>Controls</h3>
                <div className="form-grid">
                  <div className="field">
                    <label>Status</label>
                    <select
                      className="select"
                      value={wo.status}
                      disabled={wo.status === "awaiting_approval"}
                      onChange={(e) => void updateField({ status: e.target.value })}
                    >
                      <option value="open">Open</option>
                      <option value="triaged">Triaged</option>
                      {wo.status === "awaiting_approval" && <option value="awaiting_approval">Awaiting Approval</option>}
                      <option value="in_progress">In Progress</option>
                      <option value="resolved">Resolved</option>
                      <option value="closed">Closed</option>
                    </select>
                  </div>

                  {isManager && (
                    <div className="field">
                      <label>Assigned Vendor</label>
                      <select
                        className="select"
                        value={wo.vendor_id ? String(wo.vendor_id) : ""}
                        onChange={(e) => void updateField({ vendor_id: e.target.value ? Number(e.target.value) : null })}
                      >
                        <option value="">Unassigned</option>
                        {vendors.map((v) => (
                          <option key={v.id} value={String(v.id)}>
                            {v.company_name} ({v.trade})
                          </option>
                        ))}
                      </select>
                    </div>
                  )}
                </div>

                <div className="row-actions">
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    className="input"
                    style={{ maxWidth: 180 }}
                    placeholder="Actual cost (RM)"
                    value={actualCost}
                    onChange={(e) => setActualCost(e.target.value)}
                  />
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => {
                      if (actualCost !== "") void updateField({ actual_cost_rm: Number(actualCost) });
                    }}
                  >
                    Save Actual Cost
                  </button>
                </div>
              </section>
            )}

            <section>
              <h3 style={{ margin: "0 0 8px", fontSize: 14 }}>Activity Timeline ({comments.length})</h3>
              <div style={{ display: "flex", flexDirection: "column", gap: 6, marginBottom: 12 }}>
                {comments.map((c) => (
                  <div
                    key={c.id}
                    style={{
                      padding: "8px 10px",
                      borderRadius: "var(--radius-sm)",
                      background: "var(--surface-2)",
                      border: "1px solid var(--border)",
                      fontSize: 13,
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, color: "var(--muted)" }}>
                      <strong>{c.author_name}</strong>
                      <span className="tabular">{formatDateTimeDMY(c.created_at)}</span>
                    </div>
                    <div style={{ marginTop: 4 }}>{c.body}</div>
                  </div>
                ))}
              </div>

              <form onSubmit={submitComment} className="row-actions">
                <input
                  className="input"
                  style={{ flex: 1 }}
                  placeholder="Add inspection update or note..."
                  value={commentBody}
                  onChange={(e) => setCommentBody(e.target.value)}
                />
                <button type="submit" className="btn btn-primary btn-sm">Post</button>
              </form>
            </section>
          </>
        )}
      </aside>
    </div>
  );
}
