import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Columns3, List, Play, Plus, RefreshCw, X } from "lucide-react";
import { apiFetch, ApiError, formatRM } from "../../api/client";
import type { PmSchedule, Property, Unit, Vendor, WorkOrder } from "../../types";
import { useAuth } from "../auth/AuthContext";
import { StatusBadge } from "../../components/StatusBadge";
import { WorkOrderDrawer } from "./WorkOrderDrawer";

export function MaintenancePage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const isManager = ["super_admin", "pmo_manager"].includes(user?.role ?? "");
  const canCreateWo = ["super_admin", "pmo_manager", "maintenance_tech", "front_desk"].includes(user?.role ?? "");
  const canRunPm = ["super_admin", "pmo_manager", "maintenance_tech"].includes(user?.role ?? "");

  const [tab, setTab] = useState<"work_orders" | "pm" | "vendors">("work_orders");
  const [woView, setWoView] = useState<"kanban" | "table">("kanban");
  const [sevFilter, setSevFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [selectedWoId, setSelectedWoId] = useState<number | null>(null);

  const [showNewWo, setShowNewWo] = useState(false);
  const [showNewVendor, setShowNewVendor] = useState(false);
  const [formError, setFormError] = useState("");

  // New Work Order form
  const [woPropId, setWoPropId] = useState("");
  const [woUnitId, setWoUnitId] = useState("");
  const [woVendorId, setWoVendorId] = useState("");
  const [woCat, setWoCat] = useState("plumbing");
  const [woSev, setWoSev] = useState("urgent");
  const [woResp, setWoResp] = useState("landlord");
  const [woTitle, setWoTitle] = useState("");
  const [woDesc, setWoDesc] = useState("");
  const [woEst, setWoEst] = useState("0");

  // New Vendor form
  const [vName, setVName] = useState("");
  const [vTrade, setVTrade] = useState("plumbing");
  const [vContact, setVContact] = useState("");
  const [vHotline, setVHotline] = useState("");
  const [vFee, setVFee] = useState("150");

  const propsQ = useQuery({
    queryKey: ["properties"],
    queryFn: () => apiFetch<{ properties: Property[] }>("/api/properties"),
  });
  const unitsQ = useQuery({
    queryKey: ["units"],
    queryFn: () => apiFetch<{ units: Unit[] }>("/api/units"),
  });
  const vendorsQ = useQuery({
    queryKey: ["vendors"],
    queryFn: () => apiFetch<{ vendors: Vendor[] }>("/api/vendors"),
  });
  const woQ = useQuery({
    queryKey: ["work-orders", sevFilter, statusFilter],
    queryFn: () => {
      const p = new URLSearchParams();
      if (sevFilter) p.set("severity", sevFilter);
      if (statusFilter) p.set("status", statusFilter);
      return apiFetch<{ work_orders: WorkOrder[] }>(`/api/work-orders?${p.toString()}`);
    },
  });
  const pmQ = useQuery({
    queryKey: ["pm-schedules"],
    queryFn: () => apiFetch<{ pm_schedules: PmSchedule[] }>("/api/pm-schedules"),
  });

  async function submitWorkOrder(e: FormEvent) {
    e.preventDefault();
    setFormError("");
    try {
      await apiFetch("/api/work-orders", {
        method: "POST",
        body: JSON.stringify({
          property_id: Number(woPropId || propsQ.data?.properties[0]?.id),
          unit_id: woUnitId ? Number(woUnitId) : null,
          vendor_id: woVendorId ? Number(woVendorId) : null,
          category: woCat,
          severity: woSev,
          responsibility: woResp,
          title: woTitle,
          description: woDesc,
          estimated_cost_rm: Number(woEst) || 0,
        }),
      });
      setWoTitle("");
      setWoDesc("");
      setWoEst("0");
      setShowNewWo(false);
      await qc.invalidateQueries({ queryKey: ["work-orders"] });
      await qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Failed to log work order.");
    }
  }

  async function submitVendor(e: FormEvent) {
    e.preventDefault();
    setFormError("");
    try {
      await apiFetch("/api/vendors", {
        method: "POST",
        body: JSON.stringify({
          company_name: vName,
          trade: vTrade,
          contact_person: vContact,
          hotline_24h: vHotline,
          callout_fee_rm: Number(vFee) || 0,
        }),
      });
      setVName("");
      setVContact("");
      setVHotline("");
      setShowNewVendor(false);
      await qc.invalidateQueries({ queryKey: ["vendors"] });
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Failed to add vendor.");
    }
  }

  async function spawnPm(pmId: number) {
    await apiFetch(`/api/pm-schedules/${pmId}/spawn`, { method: "POST" });
    await qc.invalidateQueries({ queryKey: ["work-orders"] });
    await qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
    setTab("work_orders");
  }

  async function completePm(pmId: number) {
    await apiFetch(`/api/pm-schedules/${pmId}/complete`, { method: "POST" });
    await qc.invalidateQueries({ queryKey: ["pm-schedules"] });
  }

  const propUnits = (unitsQ.data?.units ?? []).filter(
    (u) => !woPropId || String(u.property_id) === woPropId,
  );

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-kicker">Facilities & Engineering · SLA Engine</div>
          <h1 className="page-title">Maintenance & SLA Engine</h1>
          <p className="page-subtitle">Emergency (4h), Urgent (24h), Normal (3 working days) SLAs, vendors, and PM scheduler</p>
        </div>
        <div className="row-actions">
          {isManager && (
            <button type="button" className="btn" onClick={() => { setFormError(""); setShowNewVendor(true); }}>
              <Plus size={15} /> Add Vendor
            </button>
          )}
          {canCreateWo && (
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => {
                setFormError("");
                setWoPropId(String(propsQ.data?.properties[0]?.id ?? ""));
                setShowNewWo(true);
              }}
            >
              <Plus size={15} /> Log Work Order
            </button>
          )}
        </div>
      </div>

      <div className="tabs" role="tablist">
        <button type="button" className="tab-btn" role="tab" aria-selected={tab === "work_orders"} onClick={() => setTab("work_orders")}>
          Work Orders ({woQ.data?.work_orders.length ?? 0})
        </button>
        <button type="button" className="tab-btn" role="tab" aria-selected={tab === "pm"} onClick={() => setTab("pm")}>
          Preventive Schedules ({pmQ.data?.pm_schedules.length ?? 0})
        </button>
        <button type="button" className="tab-btn" role="tab" aria-selected={tab === "vendors"} onClick={() => setTab("vendors")}>
          Approved Vendors ({vendorsQ.data?.vendors.length ?? 0})
        </button>
      </div>

      {tab === "work_orders" && (
        <>
          <div className="panel" style={{ marginBottom: 16 }}>
            <div className="row-actions">
              <select className="select" style={{ maxWidth: 200 }} value={sevFilter} onChange={(e) => setSevFilter(e.target.value)}>
                <option value="">All Severities</option>
                <option value="emergency">Emergency (4h)</option>
                <option value="urgent">Urgent (24h)</option>
                <option value="normal">Normal (3 Working Days)</option>
              </select>
              <select className="select" style={{ maxWidth: 210 }} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                <option value="">All Statuses</option>
                <option value="awaiting_approval">Awaiting Approval</option>
                <option value="open">Open</option>
                <option value="in_progress">In Progress</option>
                <option value="resolved">Resolved</option>
                <option value="closed">Closed</option>
              </select>
              <div className="segmented" style={{ marginLeft: "auto" }}>
                <button type="button" aria-pressed={woView === "kanban"} onClick={() => setWoView("kanban")}>
                  <Columns3 size={13} style={{ marginRight: "0.3rem", verticalAlign: "middle" }} />
                  Kanban Board
                </button>
                <button type="button" aria-pressed={woView === "table"} onClick={() => setWoView("table")}>
                  <List size={13} style={{ marginRight: "0.3rem", verticalAlign: "middle" }} />
                  Table
                </button>
              </div>
            </div>
          </div>

          {woView === "kanban" ? (
            <div className="kanban-grid">
              {[
                { key: "open", label: "Open Queue" },
                { key: "in_progress", label: "In Progress" },
                { key: "awaiting_approval", label: "Awaiting HITL" },
                { key: "resolved", label: "Resolved / Closed" },
              ].map((col) => {
                const items = (woQ.data?.work_orders ?? []).filter((w) =>
                  col.key === "resolved" ? w.status === "resolved" || w.status === "closed" : w.status === col.key,
                );
                return (
                  <div key={col.key} className="kanban-col">
                    <div className="kanban-col-head">
                      <span>{col.label}</span>
                      <span className="badge badge-muted tabular">{items.length}</span>
                    </div>
                    {items.length === 0 ? (
                      <div style={{ fontSize: "0.8rem", color: "var(--faint)", padding: "0.4rem 0" }}>No tickets</div>
                    ) : (
                      items.map((w) => (
                        <button key={w.id} type="button" className="wo-card" onClick={() => setSelectedWoId(w.id)}>
                          <div className="row-actions" style={{ justifyContent: "space-between", width: "100%" }}>
                            <span className="mono" style={{ fontSize: "0.75rem", color: "var(--primary)" }}>{w.ticket_no}</span>
                            <StatusBadge status={w.severity} />
                          </div>
                          <div style={{ fontWeight: 600, fontSize: "0.86rem", color: "var(--text-strong)" }}>{w.title}</div>
                          <div style={{ fontSize: "0.76rem", color: "var(--muted)" }}>
                            {w.property_code} {w.unit_code ? `· ${w.unit_code}` : "· Common"} · {w.vendor_name || "Unassigned"}
                          </div>
                          <div className="row-actions" style={{ justifyContent: "space-between", width: "100%", borderTop: "1px solid var(--border)", paddingTop: "0.4rem", marginTop: "0.15rem" }}>
                            <StatusBadge status={w.sla_state ?? "on_track"} />
                            <span className="tabular" style={{ fontSize: "0.78rem", color: "var(--text)" }}>{formatRM(w.estimated_cost_rm)}</span>
                          </div>
                        </button>
                      ))
                    )}
                  </div>
                );
              })}
            </div>
          ) : (
            <section className="panel">
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Ticket</th>
                      <th>Location</th>
                      <th>Issue</th>
                      <th>Severity</th>
                      <th>SLA Health</th>
                      <th>Est. Cost</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {woQ.data?.work_orders.map((w) => (
                      <tr key={w.id} className="clickable" onClick={() => setSelectedWoId(w.id)}>
                        <td className="mono">{w.ticket_no}</td>
                        <td className="mono">{w.property_code} {w.unit_code ? `· ${w.unit_code}` : "· Common"}</td>
                        <td>
                          <div style={{ fontWeight: 500 }}>{w.title}</div>
                          <div style={{ fontSize: 11, color: "var(--muted)" }}>{w.category} · {w.vendor_name || "No vendor"}</div>
                        </td>
                        <td><StatusBadge status={w.severity} /></td>
                        <td><StatusBadge status={w.sla_state ?? "on_track"} /></td>
                        <td className="tabular">{formatRM(w.estimated_cost_rm)}</td>
                        <td><StatusBadge status={w.status} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}

      {tab === "pm" && (
        <section className="panel">
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr><th>Property</th><th>Schedule</th><th>Frequency</th><th>Next Due</th><th>Vendor</th><th>Actions</th></tr>
              </thead>
              <tbody>
                {pmQ.data?.pm_schedules.map((pm) => (
                  <tr key={pm.id}>
                    <td className="mono">{pm.property_code}</td>
                    <td>
                      <div style={{ fontWeight: 500 }}>{pm.title}</div>
                      <div style={{ fontSize: 11, color: "var(--muted)" }}>{pm.checklist.length} checklist steps</div>
                    </td>
                    <td style={{ textTransform: "capitalize" }}>{pm.frequency}</td>
                    <td className="tabular">{pm.next_due_at}</td>
                    <td>{pm.vendor_name || "Internal"}</td>
                    <td>
                      {canRunPm && (
                        <div className="row-actions">
                          <button type="button" className="btn btn-sm" onClick={() => void spawnPm(pm.id)}>
                            <Play size={13} /> Spawn Ticket
                          </button>
                          <button type="button" className="btn btn-primary btn-sm" onClick={() => void completePm(pm.id)}>
                            <RefreshCw size={13} /> Complete Cycle
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === "vendors" && (
        <section className="panel">
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr><th>Vendor</th><th>Trade</th><th>Contact</th><th>24h Hotline</th><th>Callout Fee</th><th>SLA Score</th></tr>
              </thead>
              <tbody>
                {vendorsQ.data?.vendors.map((v) => (
                  <tr key={v.id}>
                    <td style={{ fontWeight: 500 }}>{v.company_name}</td>
                    <td style={{ textTransform: "capitalize" }}>{v.trade.replace("_", " ")}</td>
                    <td>{v.contact_person || "—"}</td>
                    <td className="mono">{v.hotline_24h || "—"}</td>
                    <td className="tabular">{formatRM(v.callout_fee_rm)}</td>
                    <td className="tabular">{v.sla_score_pct.toFixed(1)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {showNewWo && (
        <div className="overlay-center" role="dialog" aria-modal="true" aria-label="Log Work Order">
          <div className="modal">
            <div className="modal-header">
              <div>
                <h3 className="modal-title">Log Maintenance Work Order</h3>
                <p className="page-subtitle">Quotes above RM 500.00 automatically queue for PMO/Admin approval.</p>
              </div>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowNewWo(false)}><X size={16} /></button>
            </div>
            {formError && <div className="alert-banner">{formError}</div>}
            <form onSubmit={submitWorkOrder} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div className="form-grid">
                <div className="field">
                  <label>Property</label>
                  <select className="select" value={woPropId} onChange={(e) => { setWoPropId(e.target.value); setWoUnitId(""); }} required>
                    {propsQ.data?.properties.map((p) => (
                      <option key={p.id} value={String(p.id)}>{p.code} — {p.name}</option>
                    ))}
                  </select>
                </div>
                <div className="field">
                  <label>Unit (optional)</label>
                  <select className="select" value={woUnitId} onChange={(e) => setWoUnitId(e.target.value)}>
                    <option value="">Common Area / Building</option>
                    {propUnits.map((u) => (
                      <option key={u.id} value={String(u.id)}>{u.unit_code}</option>
                    ))}
                  </select>
                </div>
                <div className="field">
                  <label>Severity (SLA)</label>
                  <select className="select" value={woSev} onChange={(e) => setWoSev(e.target.value)}>
                    <option value="emergency">Emergency (4h SLA)</option>
                    <option value="urgent">Urgent (24h SLA)</option>
                    <option value="normal">Normal (3 Working Days)</option>
                  </select>
                </div>
                <div className="field">
                  <label>Trade Category</label>
                  <select className="select" value={woCat} onChange={(e) => setWoCat(e.target.value)}>
                    <option value="plumbing">Plumbing</option>
                    <option value="electrical">Electrical</option>
                    <option value="aircond">Aircond</option>
                    <option value="lift">Lift</option>
                    <option value="fire_safety">Fire Safety</option>
                    <option value="civil">Civil</option>
                    <option value="general">General</option>
                  </select>
                </div>
                <div className="field">
                  <label>Responsibility</label>
                  <select className="select" value={woResp} onChange={(e) => setWoResp(e.target.value)}>
                    <option value="landlord">Landlord</option>
                    <option value="tenant">Tenant</option>
                    <option value="common_area">Common Area</option>
                  </select>
                </div>
                <div className="field">
                  <label>Estimated Cost (RM)</label>
                  <input type="number" step="0.01" min="0" className="input" value={woEst} onChange={(e) => setWoEst(e.target.value)} />
                </div>
              </div>
              <div className="field">
                <label>Vendor (optional)</label>
                <select className="select" value={woVendorId} onChange={(e) => setWoVendorId(e.target.value)}>
                  <option value="">Assign later</option>
                  {vendorsQ.data?.vendors.map((v) => (
                    <option key={v.id} value={String(v.id)}>{v.company_name} ({v.trade})</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Issue Title</label>
                <input className="input" value={woTitle} onChange={(e) => setWoTitle(e.target.value)} placeholder="e.g. Chilled water pipe leak at pantry" required />
              </div>
              <div className="field">
                <label>Description</label>
                <textarea className="textarea" rows={2} value={woDesc} onChange={(e) => setWoDesc(e.target.value)} />
              </div>
              <div className="row-actions" style={{ justifyContent: "flex-end" }}>
                <button type="button" className="btn" onClick={() => setShowNewWo(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary">Create Ticket</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {showNewVendor && (
        <div className="overlay-center" role="dialog" aria-modal="true" aria-label="Add Vendor">
          <div className="modal">
            <div className="modal-header">
              <h3 className="modal-title">Add Approved Vendor</h3>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowNewVendor(false)}><X size={16} /></button>
            </div>
            {formError && <div className="alert-banner">{formError}</div>}
            <form onSubmit={submitVendor} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div className="form-grid">
                <div className="field"><label>Company Name</label><input className="input" value={vName} onChange={(e) => setVName(e.target.value)} required /></div>
                <div className="field">
                  <label>Trade</label>
                  <select className="select" value={vTrade} onChange={(e) => setVTrade(e.target.value)}>
                    <option value="plumbing">Plumbing</option>
                    <option value="electrical">Electrical</option>
                    <option value="aircond">Aircond</option>
                    <option value="lift">Lift</option>
                    <option value="fire_safety">Fire Safety</option>
                    <option value="general">General</option>
                  </select>
                </div>
                <div className="field"><label>Contact Person</label><input className="input" value={vContact} onChange={(e) => setVContact(e.target.value)} /></div>
                <div className="field"><label>24h Hotline</label><input className="input" value={vHotline} onChange={(e) => setVHotline(e.target.value)} /></div>
                <div className="field"><label>Callout Fee (RM)</label><input type="number" step="0.01" min="0" className="input" value={vFee} onChange={(e) => setVFee(e.target.value)} /></div>
              </div>
              <div className="row-actions" style={{ justifyContent: "flex-end" }}>
                <button type="button" className="btn" onClick={() => setShowNewVendor(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary">Save Vendor</button>
              </div>
            </form>
          </div>
        </div>
      )}

      <WorkOrderDrawer
        workOrderId={selectedWoId}
        vendors={vendorsQ.data?.vendors ?? []}
        onClose={() => setSelectedWoId(null)}
      />
    </div>
  );
}
