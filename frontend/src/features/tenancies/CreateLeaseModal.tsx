import { useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import { apiFetch, ApiError, formatRM } from "../../api/client";
import type { Tenant, Unit } from "../../types";

interface CreateLeaseModalProps {
  open: boolean;
  units: Unit[];
  tenants: Tenant[];
  onClose: () => void;
}

export function CreateLeaseModal({ open, units, tenants, onClose }: CreateLeaseModalProps) {
  const qc = useQueryClient();
  const vacantUnits = units.filter((u) => u.occupancy_status === "vacant");
  const [unitId, setUnitId] = useState(String(vacantUnits[0]?.id ?? units[0]?.id ?? ""));
  const [tenantId, setTenantId] = useState(String(tenants[0]?.id ?? ""));
  const [startDate, setStartDate] = useState(new Date().toISOString().slice(0, 10));
  const [endDate, setEndDate] = useState(() => {
    const d = new Date();
    d.setFullYear(d.getFullYear() + 2);
    return d.toISOString().slice(0, 10);
  });
  const [rentRm, setRentRm] = useState("5000");
  const [scRm, setScRm] = useState("650");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  // Combined flow: register a new tenant (PDPA-encrypted) or pick an existing one, then execute the lease.
  const [tenantMode, setTenantMode] = useState<"new" | "existing">("new");
  const [tName, setTName] = useState("");
  const [tCompany, setTCompany] = useState("");
  const [tType, setTType] = useState("corporate");
  const [tIdNo, setTIdNo] = useState("");
  const [tEmail, setTEmail] = useState("");
  const [tPhone, setTPhone] = useState("");

  if (!open) return null;

  const rentNum = Number(rentRm) || 0;
  const secPreview = rentNum * 2.0;
  const utilPreview = rentNum * 0.5;

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      let resolvedTenantId = Number(tenantId);
      if (tenantMode === "new") {
        const res = await apiFetch<{ tenant: Tenant }>("/api/tenants", {
          method: "POST",
          body: JSON.stringify({
            full_name: tName,
            company_name: tCompany,
            tenant_type: tType,
            id_number: tIdNo,
            email: tEmail,
            phone: tPhone,
          }),
        });
        resolvedTenantId = res.tenant.id;
      }
      await apiFetch("/api/leases", {
        method: "POST",
        body: JSON.stringify({
          unit_id: Number(unitId),
          tenant_id: resolvedTenantId,
          start_date: startDate,
          end_date: endDate,
          monthly_rent_rm: rentNum,
          service_charge_rm: Number(scRm) || 0,
        }),
      });
      await qc.invalidateQueries({ queryKey: ["tenants"] });
      await qc.invalidateQueries({ queryKey: ["leases"] });
      await qc.invalidateQueries({ queryKey: ["units"] });
      await qc.invalidateQueries({ queryKey: ["lease-alerts"] });
      await qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
      await qc.invalidateQueries({ queryKey: ["bi-dataset"] });
      onClose();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to execute lease.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="overlay-center" role="dialog" aria-modal="true" aria-label="Execute New Lease">
      <div className="modal">
        <div className="modal-header">
          <div>
            <h3 className="modal-title">Add Tenant &amp; New Lease</h3>
            <p className="page-subtitle">Register the tenant (PDPA-encrypted) and execute the lease — seeds the 6-step handover checklist &amp; standard 2.0x + 0.5x deposits.</p>
          </div>
          <button type="button" className="btn btn-ghost btn-sm" onClick={onClose} aria-label="Close">
            <X size={16} />
          </button>
        </div>

        {error && <div className="alert-banner">{error}</div>}

        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div>
            <div className="kpi-label" style={{ marginBottom: 8 }}>Tenant</div>
            <div className="field" style={{ marginBottom: 10 }}>
              <label>Tenant</label>
              <select className="select" value={tenantMode} onChange={(e) => setTenantMode(e.target.value as "new" | "existing")}>
                <option value="new">Register new tenant</option>
                <option value="existing">Use existing tenant</option>
              </select>
            </div>
            {tenantMode === "new" ? (
              <div className="form-grid">
                <div className="field"><label>Full Name</label><input className="input" value={tName} onChange={(e) => setTName(e.target.value)} required /></div>
                <div className="field"><label>Company</label><input className="input" value={tCompany} onChange={(e) => setTCompany(e.target.value)} /></div>
                <div className="field">
                  <label>Type</label>
                  <select className="select" value={tType} onChange={(e) => setTType(e.target.value)}>
                    <option value="corporate">Corporate</option>
                    <option value="individual">Individual</option>
                  </select>
                </div>
                <div className="field"><label>NRIC / SSM</label><input className="input" value={tIdNo} onChange={(e) => setTIdNo(e.target.value)} /></div>
                <div className="field"><label>Email</label><input className="input" value={tEmail} onChange={(e) => setTEmail(e.target.value)} /></div>
                <div className="field"><label>Phone</label><input className="input" value={tPhone} onChange={(e) => setTPhone(e.target.value)} /></div>
              </div>
            ) : (
              <div className="field">
                <label>Existing Tenant</label>
                <select className="select" value={tenantId} onChange={(e) => setTenantId(e.target.value)} required>
                  {tenants.map((t) => (
                    <option key={t.id} value={String(t.id)}>
                      {t.company_name ? `${t.company_name} (${t.full_name})` : t.full_name}
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>
          <div>
            <div className="kpi-label" style={{ marginBottom: 8 }}>Lease</div>
            <div className="form-grid">
            <div className="field">
              <label>Unit</label>
              <select className="select" value={unitId} onChange={(e) => setUnitId(e.target.value)} required>
                {units.map((u) => (
                  <option key={u.id} value={String(u.id)}>
                    {u.property_code} · {u.unit_code} ({u.occupancy_status})
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label>Start Date</label>
              <input type="date" className="input" value={startDate} onChange={(e) => setStartDate(e.target.value)} required />
            </div>
            <div className="field">
              <label>End Date</label>
              <input type="date" className="input" value={endDate} onChange={(e) => setEndDate(e.target.value)} required />
            </div>
            <div className="field">
              <label>Monthly Rent (RM)</label>
              <input type="number" step="0.01" min="1" className="input" value={rentRm} onChange={(e) => setRentRm(e.target.value)} required />
            </div>
            <div className="field">
              <label>Service Charge (RM)</label>
              <input type="number" step="0.01" min="0" className="input" value={scRm} onChange={(e) => setScRm(e.target.value)} />
            </div>
          </div>
        </div>

          <div className="kv-grid">
            <div>
              <div className="kv-label">Security Deposit (2.0x)</div>
              <div className="kv-val tabular">{formatRM(secPreview)}</div>
            </div>
            <div>
              <div className="kv-label">Utility Deposit (0.5x)</div>
              <div className="kv-val tabular">{formatRM(utilPreview)}</div>
            </div>
          </div>

          <div className="row-actions" style={{ justifyContent: "flex-end" }}>
            <button type="button" className="btn" onClick={onClose}>Cancel</button>
            <button type="submit" className="btn btn-primary" disabled={busy}>
              {busy ? "Saving..." : tenantMode === "new" ? "Create Tenant & Lease" : "Execute Lease"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
