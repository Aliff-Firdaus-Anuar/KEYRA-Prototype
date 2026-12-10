import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, X } from "lucide-react";
import { apiFetch, ApiError, formatRM, formatDateDMY } from "../../api/client";
import type { Lease, LifecycleAlerts, Owner, Tenant, Unit } from "../../types";
import { useAuth } from "../auth/AuthContext";
import { StatusBadge } from "../../components/StatusBadge";
import { LeaseDetailDrawer } from "./LeaseDetailDrawer";
import { CreateLeaseModal } from "./CreateLeaseModal";

export function TenanciesPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canEdit = ["super_admin", "pmo_manager", "leasing_officer"].includes(user?.role ?? "");

  const [tab, setTab] = useState<"leases" | "alerts" | "tenants" | "owners">("leases");
  const [selectedLeaseId, setSelectedLeaseId] = useState<number | null>(null);
  const [showCreateLease, setShowCreateLease] = useState(false);
  const [showAddTenant, setShowAddTenant] = useState(false);
  const [showAddOwner, setShowAddOwner] = useState(false);
  const [formError, setFormError] = useState("");

  // Tenant modal state
  const [tName, setTName] = useState("");
  const [tCompany, setTCompany] = useState("");
  const [tType, setTType] = useState("corporate");
  const [tIdNo, setTIdNo] = useState("");
  const [tEmail, setTEmail] = useState("");
  const [tPhone, setTPhone] = useState("");

  // Owner modal state
  const [oName, setOName] = useState("");
  const [oType, setOType] = useState("individual");
  const [oIdNo, setOIdNo] = useState("");
  const [oBank, setOBank] = useState("");
  const [oAcct, setOAcct] = useState("");

  const leasesQ = useQuery({
    queryKey: ["leases"],
    queryFn: () => apiFetch<{ leases: Lease[] }>("/api/leases"),
  });
  const alertsQ = useQuery({
    queryKey: ["lease-alerts"],
    queryFn: () => apiFetch<LifecycleAlerts>("/api/leases/alerts"),
  });
  const tenantsQ = useQuery({
    queryKey: ["tenants"],
    queryFn: () => apiFetch<{ tenants: Tenant[] }>("/api/tenants"),
  });
  const ownersQ = useQuery({
    queryKey: ["owners"],
    queryFn: () => apiFetch<{ owners: Owner[] }>("/api/owners"),
  });
  const unitsQ = useQuery({
    queryKey: ["units"],
    queryFn: () => apiFetch<{ units: Unit[] }>("/api/units"),
  });

  async function submitTenant(e: FormEvent) {
    e.preventDefault();
    setFormError("");
    try {
      await apiFetch("/api/tenants", {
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
      setTName("");
      setTCompany("");
      setTIdNo("");
      setShowAddTenant(false);
      await qc.invalidateQueries({ queryKey: ["tenants"] });
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Failed to register tenant.");
    }
  }

  async function submitOwner(e: FormEvent) {
    e.preventDefault();
    setFormError("");
    try {
      await apiFetch("/api/owners", {
        method: "POST",
        body: JSON.stringify({
          full_name: oName,
          entity_type: oType,
          id_number: oIdNo,
          bank_name: oBank,
          bank_account: oAcct,
        }),
      });
      setOName("");
      setOIdNo("");
      setOAcct("");
      setShowAddOwner(false);
      await qc.invalidateQueries({ queryKey: ["owners"] });
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Failed to register owner.");
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-kicker">Leasing & Escrow · Tenancy Lifecycle</div>
          <h1 className="page-title">Tenancy & Leasing Hub</h1>
          <p className="page-subtitle">Contracts, 6-step handovers, deposit ledgers, and PDPA-masked directories</p>
        </div>
        {canEdit && (
          <div className="row-actions">
            <button type="button" className="btn" onClick={() => { setFormError(""); setShowAddOwner(true); }}>
              <Plus size={15} /> Add Owner
            </button>
            <button type="button" className="btn" onClick={() => { setFormError(""); setShowAddTenant(true); }}>
              <Plus size={15} /> Add Tenant
            </button>
            <button type="button" className="btn btn-primary" onClick={() => setShowCreateLease(true)}>
              <Plus size={15} /> New Lease
            </button>
          </div>
        )}
      </div>

      <div className="tabs" role="tablist">
        <button type="button" className="tab-btn" role="tab" aria-selected={tab === "leases"} onClick={() => setTab("leases")}>
          Leases ({leasesQ.data?.leases.length ?? 0})
        </button>
        <button type="button" className="tab-btn" role="tab" aria-selected={tab === "alerts"} onClick={() => setTab("alerts")}>
          Lifecycle Alerts ({(alertsQ.data?.expiring_90d.length ?? 0) + (alertsQ.data?.refunds_due_30d.length ?? 0)})
        </button>
        <button type="button" className="tab-btn" role="tab" aria-selected={tab === "tenants"} onClick={() => setTab("tenants")}>
          Tenants ({tenantsQ.data?.tenants.length ?? 0})
        </button>
        <button type="button" className="tab-btn" role="tab" aria-selected={tab === "owners"} onClick={() => setTab("owners")}>
          Owners ({ownersQ.data?.owners.length ?? 0})
        </button>
      </div>

      {tab === "leases" && (
        <section className="panel">
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Lease No</th>
                  <th>Unit</th>
                  <th>Tenant</th>
                  <th>Term</th>
                  <th>Rent (RM)</th>
                  <th>Handover</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {leasesQ.data?.leases.map((l) => (
                  <tr key={l.id} className="clickable" onClick={() => setSelectedLeaseId(l.id)}>
                    <td className="mono">{l.lease_no}</td>
                    <td className="mono">{l.property_code} · {l.unit_code}</td>
                    <td>{l.tenant_company || l.tenant_name}</td>
                    <td className="tabular">{formatDateDMY(l.start_date)} → {formatDateDMY(l.end_date)}</td>
                    <td className="tabular">{formatRM(l.monthly_rent_rm)}</td>
                    <td className="tabular">{l.checklist_done ?? 0} / {l.checklist_total ?? 6}</td>
                    <td><StatusBadge status={l.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === "alerts" && (
        <section className="panel">
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Alert</th>
                  <th>Lease</th>
                  <th>Unit</th>
                  <th>Tenant</th>
                  <th>Deadline</th>
                </tr>
              </thead>
              <tbody>
                {alertsQ.data?.expiring_90d.map((a) => (
                  <tr key={`exp-${a.id}`} className="clickable" onClick={() => setSelectedLeaseId(a.id)}>
                    <td><span className="badge badge-warn">90d Renewal</span></td>
                    <td className="mono">{a.lease_no}</td>
                    <td className="mono">{a.property_code} · {a.unit_code}</td>
                    <td>{a.tenant_company || a.tenant_name}</td>
                    <td className="tabular">{formatDateDMY(a.end_date)} ({a.days_remaining}d left)</td>
                  </tr>
                ))}
                {alertsQ.data?.refunds_due_30d.map((r) => (
                  <tr key={`ref-${r.notice_id}`} className="clickable" onClick={() => setSelectedLeaseId(r.lease_id)}>
                    <td><span className="badge badge-danger">30d Deposit Refund</span></td>
                    <td className="mono">{r.lease_no}</td>
                    <td className="mono">{r.property_code} · {r.unit_code}</td>
                    <td>{r.tenant_name}</td>
                    <td className="tabular">Due {formatDateDMY(r.refund_due_date)} ({r.days_remaining ?? "—"}d)</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === "tenants" && (
        <section className="panel">
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr><th>Name</th><th>Company</th><th>Type</th><th>NRIC / SSM (Masked)</th><th>Contact</th><th>Active Leases</th></tr>
              </thead>
              <tbody>
                {tenantsQ.data?.tenants.map((t) => (
                  <tr key={t.id}>
                    <td style={{ fontWeight: 500 }}>{t.full_name}</td>
                    <td>{t.company_name || "—"}</td>
                    <td>{t.tenant_type}</td>
                    <td className="mono">{t.id_number_masked || "—"}</td>
                    <td>{t.phone || t.email || "—"}</td>
                    <td className="tabular">{t.active_leases ?? 0}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === "owners" && (
        <section className="panel">
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr><th>Owner</th><th>Type</th><th>NRIC / SSM (Masked)</th><th>Bank (Masked)</th><th>Units</th></tr>
              </thead>
              <tbody>
                {ownersQ.data?.owners.map((o) => (
                  <tr key={o.id}>
                    <td style={{ fontWeight: 500 }}>{o.full_name}</td>
                    <td>{o.entity_type}</td>
                    <td className="mono">{o.id_number_masked || "—"}</td>
                    <td className="mono">{o.bank_name ? `${o.bank_name} · ${o.bank_account_masked}` : "—"}</td>
                    <td className="tabular">{o.unit_count ?? 0}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {showAddTenant && (
        <div className="overlay-center" role="dialog" aria-modal="true" aria-label="Add Tenant">
          <div className="modal">
            <div className="modal-header">
              <h3 className="modal-title">Register Tenant (PDPA Encrypted)</h3>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowAddTenant(false)}><X size={16} /></button>
            </div>
            {formError && <div className="alert-banner">{formError}</div>}
            <form onSubmit={submitTenant} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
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
              <div className="row-actions" style={{ justifyContent: "flex-end" }}>
                <button type="button" className="btn" onClick={() => setShowAddTenant(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary">Save Tenant</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {showAddOwner && (
        <div className="overlay-center" role="dialog" aria-modal="true" aria-label="Add Owner">
          <div className="modal">
            <div className="modal-header">
              <h3 className="modal-title">Register Property Owner</h3>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowAddOwner(false)}><X size={16} /></button>
            </div>
            {formError && <div className="alert-banner">{formError}</div>}
            <form onSubmit={submitOwner} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div className="form-grid">
                <div className="field"><label>Full Name / Entity</label><input className="input" value={oName} onChange={(e) => setOName(e.target.value)} required /></div>
                <div className="field">
                  <label>Type</label>
                  <select className="select" value={oType} onChange={(e) => setOType(e.target.value)}>
                    <option value="individual">Individual</option>
                    <option value="corporate">Corporate</option>
                  </select>
                </div>
                <div className="field"><label>NRIC / SSM</label><input className="input" value={oIdNo} onChange={(e) => setOIdNo(e.target.value)} /></div>
                <div className="field"><label>Bank Name</label><input className="input" value={oBank} onChange={(e) => setOBank(e.target.value)} /></div>
                <div className="field"><label>Bank Account No</label><input className="input" value={oAcct} onChange={(e) => setOAcct(e.target.value)} /></div>
              </div>
              <div className="row-actions" style={{ justifyContent: "flex-end" }}>
                <button type="button" className="btn" onClick={() => setShowAddOwner(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary">Save Owner</button>
              </div>
            </form>
          </div>
        </div>
      )}

      <LeaseDetailDrawer leaseId={selectedLeaseId} onClose={() => setSelectedLeaseId(null)} />
      <CreateLeaseModal
        open={showCreateLease}
        units={unitsQ.data?.units ?? []}
        tenants={tenantsQ.data?.tenants ?? []}
        onClose={() => setShowCreateLease(false)}
      />
    </div>
  );
}
