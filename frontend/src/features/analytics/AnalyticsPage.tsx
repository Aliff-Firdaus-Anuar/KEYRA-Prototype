import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Download, FilterX, SlidersHorizontal } from "lucide-react";
import { apiFetch, formatRM } from "../../api/client";
import { StatusBadge } from "../../components/StatusBadge";
import type { OccupancyStatus } from "../../types";

interface BiDataset {
  filters: {
    property_code: string | null;
    occupancy_status: string | null;
    severity: string | null;
  };
  kpis: {
    total_units: number;
    occupied_units: number;
    occupancy_pct: number;
    monthly_rent_roll_rm: number;
    avg_rent_per_sqft_rm: number;
    total_arrears_rm: number;
    total_deposits_rm: number;
    open_work_orders: number;
    sla_compliance_pct: number;
  };
  by_property: Array<{
    property_code: string;
    property_name: string;
    total_units: number;
    occupied_units: number;
    occupancy_pct: number;
    monthly_rent_roll_rm: number;
    arrears_rm: number;
    open_tickets: number;
  }>;
  arrears_buckets: Array<{ bucket: string; amount_rm: number; count: number }>;
  occupancy_mix: Array<{ status: string; count: number; monthly_rent_rm: number }>;
  maintenance_by_trade: Array<{ trade: string; count: number; est_cost_rm: number; emergency_count: number }>;
  unit_drilldown: Array<{
    id: number;
    property_code: string;
    unit_code: string;
    floor: string;
    category: string;
    sqft: number;
    occupancy_status: OccupancyStatus;
    monthly_rent_rm: number;
    base_rent_rm: number;
    tenant_name: string;
  }>;
  slicers: {
    properties: Array<{ code: string; name: string }>;
    occupancy_statuses: string[];
    severities: string[];
  };
}

const STATUS_COLORS: Record<string, string> = {
  occupied: "var(--ok)",
  expiring_90d: "var(--warn)",
  vacant: "var(--muted)",
  renovation: "var(--accent)",
  maintenance: "var(--danger)",
};

export function AnalyticsPage() {
  const [propFilter, setPropFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [sevFilter, setSevFilter] = useState("");

  const biQ = useQuery({
    queryKey: ["bi-dataset", propFilter, statusFilter, sevFilter],
    queryFn: () => {
      const sp = new URLSearchParams();
      if (propFilter) sp.set("property_code", propFilter);
      if (statusFilter) sp.set("occupancy_status", statusFilter);
      if (sevFilter) sp.set("severity", sevFilter);
      const qs = sp.toString();
      return apiFetch<BiDataset>(`/api/analytics/bi-dataset${qs ? `?${qs}` : ""}`);
    },
  });

  const d = biQ.data;
  const k = d?.kpis;
  const hasFilters = Boolean(propFilter || statusFilter || sevFilter);

  const maxPropRent = Math.max(1, ...(d?.by_property ?? []).map((p) => p.monthly_rent_roll_rm));
  const maxArrears = Math.max(1, ...(d?.arrears_buckets ?? []).map((b) => b.amount_rm));
  const maxTradeCost = Math.max(1, ...(d?.maintenance_by_trade ?? []).map((t) => t.est_cost_rm));
  const totalMixCount = Math.max(1, (d?.occupancy_mix ?? []).reduce((acc, m) => acc + m.count, 0));

  function clearSlicers() {
    setPropFilter("");
    setStatusFilter("");
    setSevFilter("");
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-kicker">Interactive Power BI Canvas · Cross-Filtering Over Live Ledgers</div>
          <h1 className="page-title">Portfolio BI Analytics Studio</h1>
          <p className="page-subtitle">
            Click any slicer control or property/status visual below to cross-filter rent roll, arrears aging, deposit
            coverage, and SLA performance.
          </p>
        </div>

        <div className="row-actions">
          <a className="btn" href="/api/reports/board-pack.xlsx" download>
            <Download size={15} /> Excel (.xlsx)
          </a>
          <a className="btn" href="/api/reports/board-pack.docx?lang=en" download>
            <Download size={15} /> Word (.docx)
          </a>
        </div>
      </div>

      <section className="panel" style={{ marginBottom: "1.1rem" }} aria-label="Power BI Slicers">
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: "0.75rem",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <div className="row-actions" style={{ flexWrap: "wrap", gap: "0.7rem" }}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: "0.4rem", fontWeight: 600 }}>
              <SlidersHorizontal size={15} style={{ color: "var(--primary)" }} /> Slicers:
            </span>

            <select
              aria-label="Slice by property"
              value={propFilter}
              onChange={(e) => setPropFilter(e.target.value)}
            >
              <option value="">All Properties</option>
              {(d?.slicers.properties ?? []).map((p) => (
                <option key={p.code} value={p.code}>
                  {p.code} · {p.name}
                </option>
              ))}
            </select>

            <select
              aria-label="Slice by occupancy status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="">All Unit Statuses</option>
              {(d?.slicers.occupancy_statuses ?? []).map((st) => (
                <option key={st} value={st}>
                  {st}
                </option>
              ))}
            </select>

            <select
              aria-label="Slice by maintenance severity"
              value={sevFilter}
              onChange={(e) => setSevFilter(e.target.value)}
            >
              <option value="">All Ticket Severities</option>
              {(d?.slicers.severities ?? []).map((sv) => (
                <option key={sv} value={sv}>
                  {sv}
                </option>
              ))}
            </select>
          </div>

          {hasFilters && (
            <button type="button" className="btn btn-secondary" onClick={clearSlicers}>
              <FilterX size={14} /> Reset Slicers
            </button>
          )}
        </div>
      </section>

      <div className="kpi-grid" style={{ marginBottom: "1.1rem" }}>
        <div className="kpi-card">
          <div className="kpi-label">Filtered Rent Roll</div>
          <div className="kpi-value tabular">{k ? formatRM(k.monthly_rent_roll_rm) : "..."}</div>
          <div className="kpi-sub tabular">Avg {k ? formatRM(k.avg_rent_per_sqft_rm) : "RM 0.00"} / sqft</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">Occupancy Rate</div>
          <div className="kpi-value tabular">{k ? `${k.occupancy_pct.toFixed(1)}%` : "..."}</div>
          <div className="kpi-sub tabular">
            {k ? `${k.occupied_units} / ${k.total_units} units occupied` : "Loading"}
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">Filtered Overdue Arrears</div>
          <div className="kpi-value tabular" style={{ color: (k?.total_arrears_rm ?? 0) > 0 ? "var(--danger)" : "var(--ok)" }}>
            {k ? formatRM(k.total_arrears_rm) : "..."}
          </div>
          <div className="kpi-sub tabular">Deposits Held: {k ? formatRM(k.total_deposits_rm) : "..."}</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">SLA Compliance</div>
          <div className="kpi-value tabular">{k ? `${k.sla_compliance_pct.toFixed(1)}%` : "..."}</div>
          <div className="kpi-sub tabular">{k ? `${k.open_work_orders} open work orders` : "Loading"}</div>
        </div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(340px, 1fr))", gap: "1.1rem", marginBottom: "1.1rem" }}>
        {/* Visual 1: Interactive Property Rent Roll Bars */}
        <section className="panel" aria-label="Rent Roll by Property">
          <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.85rem" }}>
            <h2 style={{ margin: 0, fontSize: "1rem" }}>Monthly Rent Roll by Property</h2>
            <span className="kpi-sub">Click bar to slice</span>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: "0.72rem" }}>
            {(d?.by_property ?? []).map((prop) => {
              const selected = propFilter === prop.property_code;
              const pctW = Math.max(4, (prop.monthly_rent_roll_rm / maxPropRent) * 100);
              return (
                <button
                  key={prop.property_code}
                  type="button"
                  onClick={() => setPropFilter(selected ? "" : prop.property_code)}
                  style={{
                    textAlign: "left",
                    background: selected ? "var(--primary-soft)" : "transparent",
                    border: selected ? "1px solid var(--border-brass)" : "1px solid transparent",
                    borderRadius: "var(--radius-sm)",
                    padding: "0.45rem 0.55rem",
                    cursor: "pointer",
                  }}
                >
                  <div className="row-actions" style={{ justifyContent: "space-between", fontSize: "0.83rem", marginBottom: "0.3rem" }}>
                    <strong>
                      {prop.property_code} · {prop.property_name}
                    </strong>
                    <span className="mono tabular">{formatRM(prop.monthly_rent_roll_rm)}</span>
                  </div>
                  <div style={{ height: "9px", borderRadius: "999px", background: "var(--surface-2)", overflow: "hidden" }}>
                    <div
                      style={{
                        width: `${pctW}%`,
                        height: "100%",
                        background: selected ? "var(--primary)" : "var(--accent)",
                        borderRadius: "999px",
                      }}
                    />
                  </div>
                  <div className="kpi-sub tabular" style={{ marginTop: "0.24rem" }}>
                    {prop.occupied_units}/{prop.total_units} occupied ({prop.occupancy_pct}%) · Arrears {formatRM(prop.arrears_rm)}
                  </div>
                </button>
              );
            })}
          </div>
        </section>

        {/* Visual 2: Arrears Aging Column Chart */}
        <section className="panel" aria-label="Arrears Aging Buckets">
          <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.85rem" }}>
            <h2 style={{ margin: 0, fontSize: "1rem" }}>Arrears Aging Distribution</h2>
            <span className="kpi-sub">RM balance by bucket</span>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: "0.75rem", alignItems: "end", height: "185px", paddingTop: "1rem" }}>
            {(d?.arrears_buckets ?? []).map((b) => {
              const hPct = b.amount_rm > 0 ? Math.max(12, Math.round((b.amount_rm / maxArrears) * 100)) : 4;
              const tone = b.bucket === "90+d" ? "var(--danger)" : b.bucket === "61-90d" ? "var(--warn)" : "var(--primary)";
              return (
                <div key={b.bucket} style={{ display: "flex", flexDirection: "column", alignItems: "center", height: "100%", justifyContent: "flex-end", gap: "0.35rem" }}>
                  <span className="mono tabular" style={{ fontSize: "0.72rem", color: "var(--text)" }}>
                    {formatRM(b.amount_rm)}
                  </span>
                  <div
                    style={{
                      width: "70%",
                      height: `${hPct}%`,
                      minHeight: "6px",
                      background: tone,
                      borderRadius: "6px 6px 2px 2px",
                    }}
                  />
                  <span className="mono" style={{ fontSize: "0.76rem", fontWeight: 600 }}>
                    {b.bucket} ({b.count})
                  </span>
                </div>
              );
            })}
          </div>
        </section>

        {/* Visual 3: Clickable Occupancy Mix */}
        <section className="panel" aria-label="Occupancy Mix Breakdown">
          <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.85rem" }}>
            <h2 style={{ margin: 0, fontSize: "1rem" }}>Unit Status Mix</h2>
            <span className="kpi-sub">Click status to slice</span>
          </div>
          <div style={{ display: "flex", height: "14px", borderRadius: "999px", overflow: "hidden", marginBottom: "0.9rem", background: "var(--surface-2)" }}>
            {(d?.occupancy_mix ?? []).map((m) => (
              <div
                key={m.status}
                title={`${m.status}: ${m.count} units`}
                style={{
                  width: `${(m.count / totalMixCount) * 100}%`,
                  background: STATUS_COLORS[m.status] || "var(--accent)",
                }}
              />
            ))}
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: "0.45rem" }}>
            {(d?.occupancy_mix ?? []).map((m) => {
              const active = statusFilter === m.status;
              return (
                <button
                  key={m.status}
                  type="button"
                  onClick={() => setStatusFilter(active ? "" : m.status)}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    padding: "0.45rem 0.65rem",
                    borderRadius: "var(--radius-sm)",
                    border: active ? "1px solid var(--border-brass)" : "1px solid var(--border)",
                    background: active ? "var(--primary-soft)" : "var(--bg-elevated)",
                    cursor: "pointer",
                  }}
                >
                  <span style={{ display: "inline-flex", alignItems: "center", gap: "0.45rem" }}>
                    <span
                      style={{
                        width: "8px",
                        height: "8px",
                        borderRadius: "50%",
                        background: STATUS_COLORS[m.status] || "var(--accent)",
                      }}
                    />
                    <span className="mono">{m.status}</span>
                  </span>
                  <span className="mono tabular" style={{ fontSize: "0.82rem" }}>
                    {m.count} units · {formatRM(m.monthly_rent_rm)}
                  </span>
                </button>
              );
            })}
          </div>
        </section>

        {/* Visual 4: Maintenance Spend by Trade */}
        <section className="panel" aria-label="Maintenance Cost by Trade">
          <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.85rem" }}>
            <h2 style={{ margin: 0, fontSize: "1rem" }}>Maintenance Cost by Trade</h2>
            <span className="kpi-sub">Estimated spend (RM)</span>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: "0.55rem" }}>
            {(d?.maintenance_by_trade ?? []).map((tr) => {
              const pctW = tr.est_cost_rm > 0 ? Math.max(8, (tr.est_cost_rm / maxTradeCost) * 100) : 6;
              return (
                <div key={tr.trade}>
                  <div className="row-actions" style={{ justifyContent: "space-between", fontSize: "0.82rem" }}>
                    <span className="mono">
                      {tr.trade} ({tr.count} tickets)
                    </span>
                    <span className="mono tabular">{formatRM(tr.est_cost_rm)}</span>
                  </div>
                  <div style={{ height: "7px", borderRadius: "999px", background: "var(--surface-2)", marginTop: "0.22rem" }}>
                    <div
                      style={{
                        width: `${pctW}%`,
                        height: "100%",
                        borderRadius: "999px",
                        background: tr.emergency_count > 0 ? "var(--danger)" : "var(--primary)",
                      }}
                    />
                  </div>
                </div>
              );
            })}
            {(d?.maintenance_by_trade ?? []).length === 0 && (
              <p style={{ margin: 0, color: "var(--muted)" }}>No work orders match the active slicer selection.</p>
            )}
          </div>
        </section>
      </div>

      <section className="panel" aria-label="Filtered Unit Drilldown Matrix">
        <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.75rem" }}>
          <h2 style={{ margin: 0, fontSize: "1rem" }}>Unit Drilldown Matrix</h2>
          <span className="kpi-sub tabular">{(d?.unit_drilldown ?? []).length} units in slice</span>
        </div>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Property</th>
                <th>Unit</th>
                <th>Floor</th>
                <th>Type</th>
                <th className="tabular">Sqft</th>
                <th>Status</th>
                <th>Tenant</th>
                <th className="tabular">Active Rent</th>
              </tr>
            </thead>
            <tbody>
              {(d?.unit_drilldown ?? []).map((u) => (
                <tr key={u.id}>
                  <td className="mono">{u.property_code}</td>
                  <td className="mono" style={{ fontWeight: 600 }}>
                    {u.unit_code}
                  </td>
                  <td>{u.floor}</td>
                  <td>{u.category}</td>
                  <td className="mono tabular">{u.sqft.toLocaleString()}</td>
                  <td>
                    <StatusBadge status={u.occupancy_status} />
                  </td>
                  <td>{u.tenant_name}</td>
                  <td className="mono tabular">{formatRM(u.monthly_rent_rm)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
