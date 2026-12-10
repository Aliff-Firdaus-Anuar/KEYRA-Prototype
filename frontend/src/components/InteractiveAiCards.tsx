import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { BarChart3, CalendarClock, CheckCircle2, Copy, Paperclip, PlusCircle, Send, ShieldCheck, Wrench } from "lucide-react";
import { apiFetch, ApiError, formatRM, formatDateDMY } from "../api/client";
import type { AiCard } from "../types";
import { StatusBadge } from "./StatusBadge";

export function InteractiveAiCards({ cards }: { cards: AiCard[] }) {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [actionMsg, setActionMsg] = useState("");
  const [noticeDrafts, setNoticeDrafts] = useState<Record<number, string>>({});

  if (!cards.length) return null;

  async function createTaskFromCard(c: AiCard) {
    setActionMsg("");
    try {
      const res = await apiFetch<{ task: { id: number; title: string } }>("/api/tasks", {
        method: "POST",
        body: JSON.stringify({
          title: String(c.title || "Operational Task"),
          category: String(c.category || "operations"),
          priority: String(c.priority || "normal"),
          due_date: String(c.due_date || ""),
          unit_code: String(c.unit_code || ""),
        }),
      });
      setActionMsg(`Added Task #${res.task.id}: ${res.task.title}`);
      await qc.invalidateQueries({ queryKey: ["tasks-hub"] });
      await qc.invalidateQueries({ queryKey: ["proactive-alerts"] });
    } catch (err) {
      setActionMsg(err instanceof ApiError ? err.message : "Could not create task.");
    }
  }

  async function createWorkOrderFromCard(c: AiCard) {
    setActionMsg("");
    try {
      const res = await apiFetch<{ work_order: { ticket_no: string } }>("/api/work-orders", {
        method: "POST",
        body: JSON.stringify({
          property_id: Number(c.property_id || 1),
          unit_id: c.unit_id ? Number(c.unit_id) : null,
          vendor_id: c.vendor_id ? Number(c.vendor_id) : null,
          category: String(c.category || "general"),
          severity: String(c.severity || "normal"),
          responsibility: String(c.responsibility || "landlord"),
          title: String(c.title || "AI Triaged Issue"),
          description: String(c.vision_notes || "Drafted by KEYRA Copilot"),
          estimated_cost_rm: Number(c.estimated_cost_rm || 0),
        }),
      });
      setActionMsg(`Created Work Order ${res.work_order.ticket_no}`);
      await qc.invalidateQueries({ queryKey: ["work-orders"] });
      await qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
    } catch (err) {
      setActionMsg(err instanceof ApiError ? err.message : "Could not create work order.");
    }
  }

  async function submitRefundApproval(c: AiCard) {
    setActionMsg("");
    try {
      const res = await apiFetch<{ request: { id: number } }>("/api/approvals", {
        method: "POST",
        body: JSON.stringify({
          action_type: "deposit_refund",
          resource_type: "lease",
          resource_id: Number(c.lease_id),
          title: `Deposit Refund ${String(c.unit_code || "")} (${String(c.lease_no || "")})`,
          amount_rm: Number(c.net_refund_rm || 0),
          payload: { deposit_type: "security", description: "Copilot move-out net refund proposal" },
        }),
      });
      setActionMsg(`Submitted Approval #${res.request.id} to Finance HITL Inbox.`);
      await qc.invalidateQueries({ queryKey: ["approval-requests"] });
      await qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
    } catch (err) {
      setActionMsg(err instanceof ApiError ? err.message : "Could not submit approval.");
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "0.65rem", marginTop: "0.7rem" }}>
      {actionMsg && (
        <div className="alert-banner alert-ok">
          <CheckCircle2 size={14} style={{ marginRight: "0.4rem", verticalAlign: "middle" }} />
          {actionMsg}
        </div>
      )}

      {cards.map((c, idx) => {
        if (c.type === "Unit360Card") {
          return (
            <div key={idx} className="ai-card" data-tone="brass">
              <div className="row-actions" style={{ justifyContent: "space-between" }}>
                <span className="mono" style={{ fontSize: "0.86rem", fontWeight: 650, color: "var(--text-strong)" }}>
                  {String(c.property_code)} · {String(c.unit_code)}
                </span>
                <StatusBadge status={String(c.occupancy_status)} />
              </div>
              <div className="kv-grid" style={{ padding: "0.55rem 0" }}>
                <div>
                  <div className="kv-label">Tenant / Lease</div>
                  <div className="kv-val">{String(c.tenant_name || "Vacant")}</div>
                </div>
                <div>
                  <div className="kv-label">Deposits / Arrears</div>
                  <div className="kv-val tabular">
                    {formatRM(Number(c.deposits_held_rm))} /{" "}
                    <span style={{ color: Number(c.unpaid_arrears_rm) > 0 ? "var(--danger)" : "var(--ok)" }}>
                      {formatRM(Number(c.unpaid_arrears_rm))}
                    </span>
                  </div>
                </div>
              </div>
            </div>
          );
        }

        if (c.type === "SlaStatusCard") {
          const sevTone = String(c.severity) === "emergency" ? "danger" : String(c.severity) === "urgent" ? "warn" : "sky";
          return (
            <div key={idx} className="ai-card" data-tone={sevTone}>
              <div className="row-actions" style={{ justifyContent: "space-between" }}>
                <strong style={{ fontSize: "0.88rem", color: "var(--text-strong)" }}>
                  <Wrench size={14} style={{ marginRight: "0.4rem", verticalAlign: "middle" }} />
                  {String(c.title)}
                </strong>
                <StatusBadge status={String(c.severity)} />
              </div>
              <div className="kv-grid" style={{ padding: "0.55rem 0" }}>
                <div>
                  <div className="kv-label">Trade / Liability</div>
                  <div className="kv-val">{String(c.category)} · {String(c.responsibility)}</div>
                </div>
                <div>
                  <div className="kv-label">Suggested Vendor</div>
                  <div className="kv-val">{String(c.suggested_vendor)}</div>
                </div>
              </div>
              <div>
                <button type="button" className="btn btn-primary btn-sm" onClick={() => void createWorkOrderFromCard(c)}>
                  Create Draft Work Order
                </button>
              </div>
            </div>
          );
        }

        if (c.type === "DepositRefundCard") {
          return (
            <div key={idx} className="ai-card" data-tone="ok">
              <div className="row-actions" style={{ justifyContent: "space-between" }}>
                <strong style={{ fontSize: "0.88rem", color: "var(--text-strong)" }}>
                  Deposit Refund Breakdown · {String(c.unit_code)}
                </strong>
                <span className="badge badge-warn">Level 2 Gate</span>
              </div>
              <div className="kv-grid" style={{ padding: "0.55rem 0" }}>
                <div>
                  <div className="kv-label">Deposits Held</div>
                  <div className="kv-val tabular">{formatRM(Number(c.total_held_rm))}</div>
                </div>
                <div>
                  <div className="kv-label">Arrears Deduction</div>
                  <div className="kv-val tabular" style={{ color: "var(--danger)" }}>
                    -{formatRM(Number(c.arrears_deduction_rm))}
                  </div>
                </div>
                <div>
                  <div className="kv-label">Net Refund</div>
                  <div className="kv-val tabular" style={{ color: "var(--primary)", fontWeight: 700 }}>
                    {formatRM(Number(c.net_refund_rm))}
                  </div>
                </div>
                <div>
                  <div className="kv-label">30-Day Refund Deadline</div>
                  <div className="kv-val tabular">{c.refund_due_date ? formatDateDMY(String(c.refund_due_date)) : "On move-out"}</div>
                </div>
              </div>
              <div>
                <button type="button" className="btn btn-primary btn-sm" onClick={() => void submitRefundApproval(c)}>
                  <Send size={13} /> Submit for Finance Approval
                </button>
              </div>
            </div>
          );
        }

        if (c.type === "DraftNoticeCard") {
          const textVal = noticeDrafts[idx] ?? String(c.body || "");
          return (
            <div key={idx} className="ai-card" data-tone="sky">
              <div className="row-actions" style={{ justifyContent: "space-between" }}>
                <strong style={{ fontSize: "0.88rem", color: "var(--text-strong)" }}>{String(c.subject)}</strong>
                <span className="badge badge-info">{String(c.lang).toUpperCase()} Draft</span>
              </div>
              <textarea
                className="textarea"
                rows={6}
                aria-label="Draft notice body"
                value={textVal}
                onChange={(e) => setNoticeDrafts((prev) => ({ ...prev, [idx]: e.target.value }))}
              />
              <div>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => {
                    void navigator.clipboard.writeText(textVal);
                    setActionMsg("Copied draft notice to clipboard.");
                  }}
                >
                  <Copy size={13} /> Copy Notice
                </button>
              </div>
            </div>
          );
        }

        if (c.type === "ApprovalGateCard") {
          const items = (c.items as Array<{ id: number; title: string; amount_rm: number }>) ?? [];
          return (
            <div key={idx} className="ai-card" data-tone="warn">
              <div className="row-actions" style={{ justifyContent: "space-between" }}>
                <strong style={{ fontSize: "0.88rem", color: "var(--text-strong)" }}>
                  Pending HITL Approvals ({String(c.pending_count)})
                </strong>
                <button type="button" className="btn btn-primary btn-sm" onClick={() => navigate("/approvals")}>
                  Open Inbox
                </button>
              </div>
              {items.map((it) => (
                <div key={it.id} style={{ display: "flex", justifyContent: "space-between", fontSize: "0.82rem", padding: "0.2rem 0" }}>
                  <span>#{it.id} · {it.title}</span>
                  <span className="tabular">{formatRM(it.amount_rm)}</span>
                </div>
              ))}
            </div>
          );
        }

        if (c.type === "PortfolioKpiCard") {
          const props = (c.by_property as Array<{ property_code: string; property_name: string; occupancy_pct: number; monthly_rent_roll_rm: number }>) ?? [];
          return (
            <div key={idx} className="ai-card" data-tone="brass">
              <div className="row-actions" style={{ justifyContent: "space-between" }}>
                <strong style={{ fontSize: "0.88rem", color: "var(--text-strong)" }}>
                  <BarChart3 size={14} style={{ marginRight: "0.4rem", verticalAlign: "middle" }} />
                  Live Portfolio KPI Snapshot
                </strong>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/analytics")}>
                  Open BI Studio
                </button>
              </div>
              <div className="kv-grid" style={{ padding: "0.5rem 0" }}>
                <div>
                  <div className="kv-label">Occupancy</div>
                  <div className="kv-val tabular">{String(c.occupancy_pct)}% ({String(c.occupied_units)}/{String(c.total_units)})</div>
                </div>
                <div>
                  <div className="kv-label">Monthly Rent Roll</div>
                  <div className="kv-val tabular">{formatRM(Number(c.monthly_rent_roll_rm))}</div>
                </div>
                <div>
                  <div className="kv-label">Overdue Arrears</div>
                  <div className="kv-val tabular" style={{ color: Number(c.total_arrears_rm) > 0 ? "var(--danger)" : "var(--ok)" }}>
                    {formatRM(Number(c.total_arrears_rm))}
                  </div>
                </div>
                <div>
                  <div className="kv-label">SLA Compliance</div>
                  <div className="kv-val tabular">{String(c.sla_compliance_pct)}% ({String(c.open_work_orders)} open)</div>
                </div>
              </div>
              {props.map((p) => (
                <div key={p.property_code} style={{ display: "flex", justifyContent: "space-between", fontSize: "0.78rem", color: "var(--muted)" }}>
                  <span className="mono">{p.property_code} · {p.property_name}</span>
                  <span className="tabular">{p.occupancy_pct}% · {formatRM(p.monthly_rent_roll_rm)}</span>
                </div>
              ))}
            </div>
          );
        }

        if (c.type === "LeaseRadarCard") {
          const expItems = (c.expiring_items as Array<{ lease_no: string; unit_code: string; tenant_name: string; end_date: string; days_remaining: number }>) ?? [];
          return (
            <div key={idx} className="ai-card" data-tone="sky">
              <div className="row-actions" style={{ justifyContent: "space-between" }}>
                <strong style={{ fontSize: "0.88rem", color: "var(--text-strong)" }}>
                  <CalendarClock size={14} style={{ marginRight: "0.4rem", verticalAlign: "middle" }} />
                  90-Day Lease &amp; Refund Radar
                </strong>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/tenancies")}>
                  Open Tenancies
                </button>
              </div>
              <div className="row-actions" style={{ gap: "0.45rem", flexWrap: "wrap", padding: "0.35rem 0" }}>
                <span className="badge badge-warn tabular">Expiring (90d): {String(c.expiring_count)}</span>
                <span className="badge badge-info tabular">Handovers: {String(c.pending_handover_count)}</span>
                <span className="badge badge-ok tabular">Refunds (30d): {String(c.refunds_due_count)}</span>
              </div>
              {expItems.map((it) => (
                <div key={it.lease_no} style={{ display: "flex", justifyContent: "space-between", fontSize: "0.8rem", gap: "0.5rem" }}>
                  <span><strong className="mono">{it.unit_code}</strong> · {it.tenant_name}</span>
                  <span className="mono tabular" style={{ color: "var(--muted)" }}>{it.end_date} ({it.days_remaining}d)</span>
                </div>
              ))}
            </div>
          );
        }

        if (c.type === "SecurityPulseCard") {
          return (
            <div key={idx} className="ai-card" data-tone="ok">
              <div className="row-actions" style={{ justifyContent: "space-between" }}>
                <strong style={{ fontSize: "0.88rem", color: "var(--text-strong)" }}>
                  <ShieldCheck size={14} style={{ marginRight: "0.4rem", verticalAlign: "middle" }} />
                  24h Security &amp; Ops Pulse
                </strong>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/system-ops")}>
                  Open Security Ops
                </button>
              </div>
              <div className="kv-grid" style={{ padding: "0.45rem 0" }}>
                <div>
                  <div className="kv-label">Threat Status</div>
                  <div className="kv-val mono">{String(c.threat_level).toUpperCase()}</div>
                </div>
                <div>
                  <div className="kv-label">24h Audit / Fails</div>
                  <div className="kv-val tabular">{String(c.total_events_24h)} events · {String(c.failed_logins_24h)} fails</div>
                </div>
                <div>
                  <div className="kv-label">Backups / Vault</div>
                  <div className="kv-val tabular">{String(c.backup_snapshots)} zips · {String(c.documents_total)} docs</div>
                </div>
                <div>
                  <div className="kv-label">Skills / Sessions</div>
                  <div className="kv-val tabular">{String(c.skills_count)} skills · {String(c.active_sessions_count)} active</div>
                </div>
              </div>
            </div>
          );
        }

        if (c.type === "AttachmentCard") {
          const files = (c.files as Array<{ filename: string; category: string; summary: string }>) ?? [];
          return (
            <div key={idx} className="ai-card" data-tone="sky">
              <div className="row-actions" style={{ justifyContent: "space-between" }}>
                <strong style={{ fontSize: "0.86rem", color: "var(--text-strong)" }}>
                  <Paperclip size={13} style={{ marginRight: "0.35rem", verticalAlign: "middle" }} />
                  Attached Context ({files.length} file{files.length === 1 ? "" : "s"})
                </strong>
                <span className="badge badge-info">Offline Screened</span>
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: "0.3rem" }}>
                {files.map((f, fIdx) => (
                  <div key={`${f.filename}-${fIdx}`} style={{ display: "flex", justifyContent: "space-between", gap: "0.5rem", fontSize: "0.8rem" }}>
                    <span>
                      <strong className="mono">{f.filename}</strong>{" "}
                      <span className="badge badge-info" style={{ marginLeft: "0.25rem" }}>{f.category}</span>
                    </span>
                    <span style={{ color: "var(--muted)" }}>{f.summary}</span>
                  </div>
                ))}
              </div>
            </div>
          );
        }

        if (c.type === "TaskDraftCard") {
          return (
            <div key={idx} className="ai-card" data-tone="brass">
              <div className="row-actions" style={{ justifyContent: "space-between" }}>
                <strong style={{ fontSize: "0.88rem", color: "var(--text-strong)" }}>
                  <PlusCircle size={14} style={{ marginRight: "0.4rem", verticalAlign: "middle" }} />
                  Draft Task Hub Action
                </strong>
                <span className="badge badge-warn">Confirm to Save</span>
              </div>
              <div style={{ fontWeight: 600, fontSize: "0.88rem" }}>{String(c.title)}</div>
              <div className="row-actions" style={{ gap: "0.4rem", flexWrap: "wrap" }}>
                <span className="badge badge-info mono">#{String(c.category)}</span>
                <span className="badge badge-warn">{String(c.priority)}</span>
                {Boolean(c.due_date) && <span className="badge badge-info mono">@{formatDateDMY(String(c.due_date))}</span>}
                {Boolean(c.unit_code) && <span className="badge badge-ok mono">unit:{String(c.unit_code)}</span>}
              </div>
              <div className="row-actions" style={{ gap: "0.45rem" }}>
                <button type="button" className="btn btn-primary btn-sm" onClick={() => void createTaskFromCard(c)}>
                  <PlusCircle size={13} /> Create Task in Hub
                </button>
                <button type="button" className="btn btn-ghost btn-sm" onClick={() => navigate("/tasks")}>
                  View Task Hub
                </button>
              </div>
            </div>
          );
        }

        return null;
      })}
    </div>
  );
}
