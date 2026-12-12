import { useQuery } from "@tanstack/react-query";
import { Copy, X } from "lucide-react";
import { apiFetch, formatRM, formatDateDMY } from "../../api/client";
import type { Unit360 } from "../../types";
import { StatusBadge } from "../../components/StatusBadge";

interface Unit360DrawerProps {
  unitId: number | null;
  onClose: () => void;
}

export function Unit360Drawer({ unitId, onClose }: Unit360DrawerProps) {
  const { data, isLoading, error } = useQuery({
    queryKey: ["unit-360", unitId],
    queryFn: () => apiFetch<Unit360>(`/api/units/${unitId}/360`),
    enabled: unitId !== null,
  });

  if (unitId === null) return null;

  return (
    <div className="overlay" onClick={onClose}>
      <aside
        className="drawer"
        role="dialog"
        aria-modal="true"
        aria-label="Unit 360° Details"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="modal-header">
          <div>
            <div className="brand-eyebrow">Unit 360° Registry</div>
            <h2 className="modal-title" style={{ marginTop: 4 }}>
              {data ? `${data.property.code} · ${data.unit.unit_code}` : "Loading unit..."}
            </h2>
              {data && (
                <div className="row-actions" style={{ marginTop: "0.45rem" }}>
                  <img
                    src={`/api/units/${data.unit.id}/portal-qr`}
                    alt="Tenant portal QR"
                    style={{ width: 80, height: 80, border: "1px solid var(--border)", borderRadius: "var(--radius-sm)", background: "white", padding: 4 }}
                    title={`Tenant portal: ${window.location.origin}/portal/${data.unit.unit_code}`}
                  />
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => {
                      void navigator.clipboard.writeText(`${window.location.origin}/portal/${data.unit.unit_code}`);
                    }}
                  >
                    <Copy size={13} style={{ marginRight: 4, verticalAlign: "-2px" }} /> Copy Link
                  </button>
                </div>
              )}
          </div>
          <button type="button" className="btn btn-ghost btn-sm" onClick={onClose} aria-label="Close drawer">
            <X size={18} />
          </button>
        </div>

        {isLoading && <div style={{ color: "var(--muted)" }}>Loading Unit 360°...</div>}
        {error && <div className="alert-banner">Unable to load unit details.</div>}

        {data && (
          <>
            <div className="kv-grid">
              <div>
                <div className="kv-label">Status</div>
                <div className="kv-val"><StatusBadge status={data.unit.occupancy_status} /></div>
              </div>
              <div>
                <div className="kv-label">Floor / Area</div>
                <div className="kv-val tabular">Floor {data.unit.floor || "—"} · {data.unit.sqft} sqft</div>
              </div>
              <div>
                <div className="kv-label">Base Rent</div>
                <div className="kv-val tabular">{formatRM(data.unit.base_rent_rm)}</div>
              </div>
              <div>
                <div className="kv-label">Service Charge</div>
                <div className="kv-val tabular">{formatRM(data.unit.service_charge_rm)}</div>
              </div>
              <div style={{ gridColumn: "1 / -1" }}>
                <div className="kv-label">Owner (PDPA Masked)</div>
                <div className="kv-val">
                  {data.owner
                    ? `${data.owner.full_name} · ID ${data.owner.id_number_masked || "—"} · ${data.owner.bank_name} ${data.owner.bank_account_masked}`
                    : "Unassigned"}
                </div>
              </div>
            </div>

            <section>
              <h3 style={{ margin: "0 0 8px", fontSize: 14 }}>Active Tenancy</h3>
              {data.active_lease ? (
                <div className="kv-grid">
                  <div>
                    <div className="kv-label">Lease No</div>
                    <div className="kv-val mono">{data.active_lease.lease_no}</div>
                  </div>
                  <div>
                    <div className="kv-label">Tenant</div>
                    <div className="kv-val">{data.active_lease.tenant_company || data.active_lease.tenant_name}</div>
                  </div>
                  <div>
                    <div className="kv-label">Term</div>
                    <div className="kv-val tabular">{formatDateDMY(data.active_lease.start_date)} → {formatDateDMY(data.active_lease.end_date)}</div>
                  </div>
                  <div>
                    <div className="kv-label">Contracted Rent</div>
                    <div className="kv-val tabular">{formatRM(data.active_lease.monthly_rent_rm)}</div>
                  </div>
                </div>
              ) : (
                <div style={{ color: "var(--muted)", fontSize: 13 }}>No active lease on this unit.</div>
              )}
            </section>

            <section>
              <h3 style={{ margin: "0 0 8px", fontSize: 14 }}>Deposits Held</h3>
              <div className="kv-grid">
                <div>
                  <div className="kv-label">Security</div>
                  <div className="kv-val tabular">{formatRM(data.deposit_summary_rm.security)}</div>
                </div>
                <div>
                  <div className="kv-label">Utility</div>
                  <div className="kv-val tabular">{formatRM(data.deposit_summary_rm.utility)}</div>
                </div>
                <div>
                  <div className="kv-label">Renovation</div>
                  <div className="kv-val tabular">{formatRM(data.deposit_summary_rm.renovation)}</div>
                </div>
                <div>
                  <div className="kv-label">Total Held</div>
                  <div className="kv-val tabular" style={{ color: "var(--primary)" }}>
                    {formatRM(data.deposit_summary_rm.total_held_rm)}
                  </div>
                </div>
              </div>
            </section>

            {data.checklists.length > 0 && (
              <section>
                <h3 style={{ margin: "0 0 8px", fontSize: 14 }}>
                  Onboarding Handover ({data.checklists.filter((c) => c.is_done).length}/{data.checklists.length})
                </h3>
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  {data.checklists.map((step) => (
                    <div
                      key={step.id}
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        padding: "8px 10px",
                        borderRadius: "var(--radius-sm)",
                        background: "var(--surface-2)",
                        border: "1px solid var(--border)",
                        fontSize: 13,
                      }}
                    >
                      <span>{step.step_order}. {step.title}</span>
                      <span className={`badge ${step.is_done ? "badge-ok" : "badge-muted"}`}>
                        {step.is_done ? "Done" : "Pending"}
                      </span>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {data.work_orders && data.work_orders.length > 0 && (
              <section>
                <h3 style={{ margin: "0 0 8px", fontSize: 14 }}>Work Orders ({data.work_orders.length})</h3>
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  {data.work_orders.slice(0, 5).map((w) => (
                    <div key={w.id} style={{ display: "flex", justifyContent: "space-between", padding: "8px 10px", background: "var(--surface-2)", border: "1px solid var(--border)", borderRadius: "var(--radius-sm)", fontSize: 13 }}>
                      <span><strong className="mono">{w.ticket_no}</strong> · {w.title}</span>
                      <StatusBadge status={w.status} />
                    </div>
                  ))}
                </div>
              </section>
            )}

            {data.renovation_permits && data.renovation_permits.length > 0 && (
              <section>
                <h3 style={{ margin: "0 0 8px", fontSize: 14 }}>Renovation Permits ({data.renovation_permits.length})</h3>
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  {data.renovation_permits.map((rp) => (
                    <div key={rp.id} style={{ display: "flex", justifyContent: "space-between", padding: "8px 10px", background: "var(--surface-2)", border: "1px solid var(--border)", borderRadius: "var(--radius-sm)", fontSize: 13 }}>
                      <span><strong className="mono">{rp.permit_no}</strong> · {rp.contractor_name}</span>
                      <StatusBadge status={rp.step_status} />
                    </div>
                  ))}
                </div>
              </section>
            )}

            {data.parking_passes && data.parking_passes.length > 0 && (
              <section>
                <h3 style={{ margin: "0 0 8px", fontSize: 14 }}>Parking & Access Passes ({data.parking_passes.length})</h3>
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  {data.parking_passes.map((ps) => (
                    <div key={ps.id} style={{ display: "flex", justifyContent: "space-between", padding: "8px 10px", background: "var(--surface-2)", border: "1px solid var(--border)", borderRadius: "var(--radius-sm)", fontSize: 13 }}>
                      <span><strong className="mono">{ps.card_uid || ps.vehicle_plate || ps.pass_type}</strong> · {ps.holder_name}</span>
                      <StatusBadge status={ps.status} />
                    </div>
                  ))}
                </div>
              </section>
            )}
          </>
        )}
      </aside>
    </div>
  );
}
