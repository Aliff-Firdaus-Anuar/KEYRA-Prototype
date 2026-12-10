import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { ArrowUpRight, Download, Sparkles } from "lucide-react";
import { apiFetch, formatRM, formatDateDMY } from "../../api/client";
import type { DashboardSummary, LifecycleAlerts, Property } from "../../types";
import { useAuth } from "../auth/AuthContext";
import { StatusBadge } from "../../components/StatusBadge";
import { HorizontalMetricBars, ProportionalBar, RadialGauge, SparkProgress } from "../../components/DataViz";
import { Unit360Drawer } from "../properties/Unit360Drawer";

export function DashboardPage() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [selectedUnitId, setSelectedUnitId] = useState<number | null>(null);
  const [briefLang, setBriefLang] = useState<"en" | "ms">("en");

  const summaryQ = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: () => apiFetch<{ summary: DashboardSummary }>("/api/dashboard/summary"),
  });

  const alertsQ = useQuery({
    queryKey: ["lease-alerts"],
    queryFn: () => apiFetch<LifecycleAlerts>("/api/leases/alerts"),
  });

  const briefQ = useQuery({
    queryKey: ["executive-brief", briefLang],
    queryFn: () => apiFetch<{ title: string; bullets: string[] }>(`/api/reports/executive-brief?lang=${briefLang}`),
  });

  const arrearsQ = useQuery({
    queryKey: ["finance-arrears"],
    queryFn: () => apiFetch<{ summary: DashboardSummary }>("/api/finance/arrears"),
    enabled: user?.role !== "maintenance_tech",
  });

  const propsQ = useQuery({
    queryKey: ["properties"],
    queryFn: () => apiFetch<{ properties: Property[] }>("/api/properties"),
  });

  const s = summaryQ.data?.summary;
  const alerts = alertsQ.data;
  const aging = arrearsQ.data?.summary.arrears_aging ?? {};

  const propBars = (propsQ.data?.properties ?? []).map((p) => {
    const total = Number(p.unit_count ?? 0);
    const occ = Number(p.occupied_count ?? 0);
    const pct = total > 0 ? (occ / total) * 100 : 0;
    return {
      label: `${p.code} · ${p.name}`,
      value: occ,
      max: Math.max(total, 1),
      valueText: `${occ}/${total} (${pct.toFixed(0)}%)`,
      color: pct >= 80 ? "var(--ok)" : "var(--primary)",
    };
  });

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-kicker">PAC · Executive Command</div>
          <h1 className="page-title">Portfolio Overview</h1>
          <p className="page-subtitle">
            Real-time occupancy, escrow deposit liability, arrears aging, and human-in-the-loop governance
          </p>
        </div>
        <div className="row-actions">
          {user?.role !== "maintenance_tech" && (
            <>
              <a className="btn" href="/api/reports/board-pack.xlsx" download>
                <Download size={15} /> Board Pack (.xlsx)
              </a>
              <a className="btn" href="/api/reports/board-pack.docx?lang=en" download>
                <Download size={15} /> Executive Brief (.docx)
              </a>
              <a className="btn" href="/api/reports/board-pack.pdf" download>
                <Download size={15} /> Board Pack (.pdf)
              </a>
            </>
          )}
          <button type="button" className="btn" onClick={() => navigate("/approvals")}>
            Approvals ({s?.pending_approvals_count ?? 0})
          </button>
          <button type="button" className="btn btn-primary" onClick={() => navigate("/copilot")}>
            <Sparkles size={15} /> Open AI Copilot
          </button>
        </div>
      </div>

      {/* Asymmetric 12-Column Bento Analytics Grid */}
      <section className="bento-grid" aria-label="Executive Analytics">
        {/* Card 1: Financial Pulse & Arrears Aging (7 cols) */}
        <article className="panel span-7" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: "1.1rem" }}>
          <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: "1rem", alignItems: "center" }}>
            <div>
              <div className="kpi-label">Monthly Recurring Rent Roll</div>
              <div className="kpi-value">{s ? formatRM(s.monthly_rent_roll_rm) : "—"}</div>
              <div className="kpi-sub tabular">
                {s
                  ? `Collected ${formatRM(s.total_collected_rm ?? 0)} · Outstanding Arrears ${formatRM(s.total_arrears_rm ?? 0)}`
                  : "Loading financial summary..."}
              </div>
            </div>
            <RadialGauge
              value={s?.collection_rate_pct ?? 100}
              label="Collection Rate"
              sublabel={`${formatRM(s?.total_arrears_rm ?? 0)} arrears`}
              tone="primary"
            />
          </div>

          <div style={{ borderTop: "1px solid var(--border)", paddingTop: "0.95rem" }}>
            <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.55rem" }}>
              <span className="kpi-label">Arrears Aging Distribution</span>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => navigate("/finance")}>
                Open Ledger <ArrowUpRight size={13} />
              </button>
            </div>
            <ProportionalBar
              title="Arrears Aging Buckets"
              emptyLabel="Zero overdue balances across active tenancies"
              segments={[
                { label: "1-30d", value: aging.days_1_30 ?? 0, displayValue: formatRM(aging.days_1_30 ?? 0), color: "var(--accent)" },
                { label: "31-60d", value: aging.days_31_60 ?? 0, displayValue: formatRM(aging.days_31_60 ?? 0), color: "var(--warn)" },
                { label: "61-90d", value: aging.days_61_90 ?? 0, displayValue: formatRM(aging.days_61_90 ?? 0), color: "var(--primary)" },
                { label: "90+d", value: aging.days_90_plus ?? 0, displayValue: formatRM(aging.days_90_plus ?? 0), color: "var(--danger)" },
              ]}
            />
          </div>
        </article>

        {/* Card 2: Portfolio Occupancy & Escrow Deposits (5 cols) */}
        <article className="panel span-5" style={{ display: "flex", flexDirection: "column", gap: "1.05rem" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "1rem" }}>
            <RadialGauge
              value={s?.occupancy_pct ?? 0}
              label="Portfolio Occupancy"
              sublabel={s ? `${s.occupied_units}/${s.total_units} occupied (${s.vacant_units} vacant)` : "Loading..."}
              tone="ok"
            />
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => navigate("/properties")}>
              Units <ArrowUpRight size={13} />
            </button>
          </div>

          {propBars.length > 0 && <HorizontalMetricBars items={propBars} />}

          <div style={{ borderTop: "1px solid var(--border)", paddingTop: "0.85rem" }}>
            <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.45rem" }}>
              <span className="kpi-label">Escrow Deposits Held</span>
              <strong className="tabular" style={{ color: "var(--text-strong)", fontSize: "0.95rem" }}>
                {s ? formatRM(s.total_deposits_held_rm) : "—"}
              </strong>
            </div>
            <ProportionalBar
              title="Deposits Held Breakdown"
              segments={[
                { label: "Security", value: s?.deposits_by_type.security ?? 0, displayValue: formatRM(s?.deposits_by_type.security ?? 0), color: "var(--primary)" },
                { label: "Utility", value: s?.deposits_by_type.utility ?? 0, displayValue: formatRM(s?.deposits_by_type.utility ?? 0), color: "var(--accent)" },
                { label: "Renovation", value: s?.deposits_by_type.renovation ?? 0, displayValue: formatRM(s?.deposits_by_type.renovation ?? 0), color: "var(--ok)" },
              ]}
            />
          </div>
        </article>

        {/* Card 3: Maintenance SLA & HITL Gate (5 cols) */}
        <article className="panel span-5" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: "1rem" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "1rem" }}>
            <RadialGauge
              value={s?.sla_compliance_pct ?? 100}
              label="Maintenance SLA Health"
              sublabel={`${s?.open_work_orders ?? 0} open work order(s)`}
              tone="accent"
            />
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => navigate("/maintenance")}>
              Tickets <ArrowUpRight size={13} />
            </button>
          </div>

          <div className="kv-grid" style={{ padding: "0.75rem 0 0", borderBottom: 0 }}>
            <div>
              <div className="kv-label">Pending HITL Approvals</div>
              <div className="kv-val tabular" style={{ color: (s?.pending_approvals_count ?? 0) > 0 ? "var(--warn)" : "var(--ok)" }}>
                {s?.pending_approvals_count ?? 0} awaiting review
              </div>
            </div>
            <div>
              <div className="kv-label">90-Day Lease Radar</div>
              <div className="kv-val tabular">{alerts?.expiring_90d.length ?? 0} expiring soon</div>
            </div>
          </div>
        </article>

        {/* Card 4: Bilingual Executive Brief (7 cols) */}
        <article className="panel span-7" style={{ display: "flex", flexDirection: "column", gap: "0.85rem" }}>
          <div className="modal-header" style={{ alignItems: "center" }}>
            <div>
              <div className="kpi-label">Grounded Executive Briefing</div>
              <h2 className="modal-title" style={{ marginTop: "0.18rem" }}>
                {briefQ.data?.title ?? "PAC Portfolio Summary"}
              </h2>
            </div>
            <div className="segmented">
              <button type="button" aria-pressed={briefLang === "en"} onClick={() => setBriefLang("en")}>
                EN
              </button>
              <button type="button" aria-pressed={briefLang === "ms"} onClick={() => setBriefLang("ms")}>
                BM
              </button>
            </div>
          </div>
          <ul style={{ margin: 0, paddingLeft: "1.2rem", display: "flex", flexDirection: "column", gap: "0.45rem", color: "var(--text)" }}>
            {(briefQ.data?.bullets ?? ["Synchronizing portfolio metrics..."]).map((b, idx) => (
              <li key={idx} className="tabular" style={{ fontSize: "0.9rem" }}>{b}</li>
            ))}
          </ul>
        </article>
      </section>

      {/* Operational Action Deck */}
      <div className="bento-grid">
        <section className="panel span-7">
          <div className="modal-header" style={{ marginBottom: "0.9rem" }}>
            <div>
              <div className="kpi-label">Tenancy Renewal Horizon</div>
              <h2 className="modal-title" style={{ marginTop: "0.18rem" }}>Leases Expiring Within 90 Days</h2>
            </div>
            <span className="badge badge-warn tabular">{alerts?.expiring_90d.length ?? 0} leases</span>
          </div>

          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Lease</th>
                  <th>Unit</th>
                  <th>Tenant</th>
                  <th>End Date</th>
                  <th>Countdown</th>
                  <th>Rent (RM)</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {alerts?.expiring_90d.length ? (
                  alerts.expiring_90d.map((item) => (
                    <tr key={item.id} className="clickable" onClick={() => setSelectedUnitId(item.unit_id)}>
                      <td className="mono">{item.lease_no}</td>
                      <td className="mono">{item.property_code} · {item.unit_code}</td>
                      <td>{item.tenant_company || item.tenant_name}</td>
                      <td className="tabular">{item.end_date}</td>
                      <td className="tabular">
                        <div style={{ display: "inline-flex", alignItems: "center", gap: "0.45rem" }}>
                          <SparkProgress value={Math.max(0, 90 - item.days_remaining)} max={90} tone={item.days_remaining <= 30 ? "danger" : "warn"} />
                          <span className={`badge ${item.days_remaining <= 30 ? "badge-danger" : "badge-warn"}`}>
                            {item.days_remaining}d
                          </span>
                        </div>
                      </td>
                      <td className="tabular">{formatRM(item.monthly_rent_rm)}</td>
                      <td><StatusBadge status={item.status} /></td>
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan={7} style={{ color: "var(--muted)" }}>
                      No active leases expiring in the next 90 days.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>

        <section className="panel span-5">
          <div className="modal-header" style={{ marginBottom: "0.9rem" }}>
            <div>
              <div className="kpi-label">Leasing & Finance Queue</div>
              <h2 className="modal-title" style={{ marginTop: "0.18rem" }}>Handovers & 30-Day Refunds</h2>
            </div>
          </div>

          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Action</th>
                  <th>Unit</th>
                  <th>Status / Deadline</th>
                </tr>
              </thead>
              <tbody>
                {alerts?.pending_handovers.map((h) => (
                  <tr key={`ho-${h.id}`} className="clickable" onClick={() => setSelectedUnitId(h.unit_id)}>
                    <td><span className="badge badge-info">Onboarding</span></td>
                    <td>
                      <div className="mono" style={{ fontWeight: 600 }}>{h.property_code} · {h.unit_code}</div>
                      <div style={{ fontSize: "0.78rem", color: "var(--muted)" }}>{h.tenant_name}</div>
                    </td>
                    <td className="tabular">{h.done_steps}/{h.total_steps} steps complete</td>
                  </tr>
                ))}
                {alerts?.refunds_due_30d.map((r) => (
                  <tr key={`rf-${r.notice_id}`} className="clickable" onClick={() => setSelectedUnitId(r.unit_id)}>
                    <td><span className="badge badge-danger">30d Refund</span></td>
                    <td>
                      <div className="mono" style={{ fontWeight: 600 }}>{r.property_code} · {r.unit_code}</div>
                      <div style={{ fontSize: "0.78rem", color: "var(--muted)" }}>{r.tenant_name}</div>
                    </td>
                    <td className="tabular">
                      <div>Due {formatDateDMY(r.refund_due_date)} ({r.days_remaining ?? "—"}d)</div>
                      <div style={{ fontSize: "0.78rem", color: "var(--primary)" }}>
                        Held {formatRM(r.security_deposit_rm + r.utility_deposit_rm)}
                      </div>
                    </td>
                  </tr>
                ))}
                {!alerts?.pending_handovers.length && !alerts?.refunds_due_30d.length && (
                  <tr>
                    <td colSpan={3} style={{ color: "var(--muted)" }}>
                      All onboarding checklists and deposit refund SLAs are up to date.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <Unit360Drawer unitId={selectedUnitId} onClose={() => setSelectedUnitId(null)} />
    </div>
  );
}
