import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Eye, X } from "lucide-react";
import { apiFetch, ApiError, formatRM, formatDateDMY } from "../../api/client";
import type { DepositEntry, Lease, LeaseChecklistStep, LeaseNotice } from "../../types";
import { useAuth } from "../auth/AuthContext";
import { StatusBadge } from "../../components/StatusBadge";

interface LeaseDetailPayload {
  lease: Lease;
  checklists: LeaseChecklistStep[];
  deposits: DepositEntry[];
  deposit_balance: {
    security: number;
    utility: number;
    renovation: number;
    total_held_rm: number;
  };
  notices: LeaseNotice[];
}

export function LeaseDetailDrawer({ leaseId, onClose }: { leaseId: number | null; onClose: () => void }) {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canEditLeasing = ["super_admin", "pmo_manager", "leasing_officer"].includes(user?.role ?? "");
  const canRevealPii = ["super_admin", "pmo_manager", "leasing_officer", "finance_officer"].includes(user?.role ?? "");

  const [noticeType, setNoticeType] = useState("termination_60d");
  const [noticeDate, setNoticeDate] = useState(new Date().toISOString().slice(0, 10));
  const [effectiveDate, setEffectiveDate] = useState("");
  const [noticeNotes, setNoticeNotes] = useState("");
  const [noticeError, setNoticeError] = useState("");

  const [piiReason, setPiiReason] = useState("");
  const [revealedValue, setRevealedValue] = useState<string | null>(null);
  const [piiError, setPiiError] = useState("");

  const detailQ = useQuery({
    queryKey: ["lease-detail", leaseId],
    queryFn: () => apiFetch<LeaseDetailPayload>(`/api/leases/${leaseId}`),
    enabled: leaseId !== null,
  });

  if (leaseId === null) return null;

  async function toggleStep(step: LeaseChecklistStep) {
    if (!canEditLeasing || leaseId === null) return;
    await apiFetch(`/api/leases/${leaseId}/checklists/${step.id}`, {
      method: "PATCH",
      body: JSON.stringify({ is_done: !step.is_done }),
    });
    await qc.invalidateQueries({ queryKey: ["lease-detail", leaseId] });
    await qc.invalidateQueries({ queryKey: ["leases"] });
    await qc.invalidateQueries({ queryKey: ["lease-alerts"] });
    await qc.invalidateQueries({ queryKey: ["units"] });
    await qc.invalidateQueries({ queryKey: ["bi-dataset"] });
  }

  async function submitNotice(e: FormEvent) {
    e.preventDefault();
    if (leaseId === null) return;
    setNoticeError("");
    try {
      await apiFetch(`/api/leases/${leaseId}/notices`, {
        method: "POST",
        body: JSON.stringify({
          notice_type: noticeType,
          notice_date: noticeDate,
          effective_date: effectiveDate,
          notes: noticeNotes,
        }),
      });
      setNoticeNotes("");
      await qc.invalidateQueries({ queryKey: ["lease-detail", leaseId] });
      await qc.invalidateQueries({ queryKey: ["leases"] });
      await qc.invalidateQueries({ queryKey: ["lease-alerts"] });
      await qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
      await qc.invalidateQueries({ queryKey: ["units"] });
      await qc.invalidateQueries({ queryKey: ["bi-dataset"] });
    } catch (err) {
      setNoticeError(err instanceof ApiError ? err.message : "Failed to record notice.");
    }
  }

  async function handleRevealId() {
    if (!detailQ.data) return;
    setPiiError("");
    try {
      const res = await apiFetch<{ value: string }>("/api/pii/reveal", {
        method: "POST",
        body: JSON.stringify({
          resource_type: "tenant",
          resource_id: detailQ.data.lease.tenant_id,
          field: "id_number",
          reason: piiReason,
        }),
      });
      setRevealedValue(res.value || "(empty)");
    } catch (err) {
      setPiiError(err instanceof ApiError ? err.message : "Unable to reveal PII.");
    }
  }

  const d = detailQ.data;

  return (
    <div className="overlay" onClick={onClose}>
      <aside className="drawer" role="dialog" aria-modal="true" aria-label="Lease Details" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div>
            <div className="brand-eyebrow">Tenancy Lifecycle</div>
            <h2 className="modal-title" style={{ marginTop: 4 }}>
              {d ? `${d.lease.lease_no} · ${d.lease.unit_code}` : "Loading lease..."}
            </h2>
            {d && (
              <div className="row-actions" style={{ marginTop: "0.55rem" }}>
                <a className="btn btn-sm" href={`/api/reports/leases/${d.lease.id}/settlement.pdf?lang=en`} download>
                  <Download size={13} /> Settlement PDF (EN)
                </a>
                <a className="btn btn-sm" href={`/api/reports/leases/${d.lease.id}/settlement.pdf?lang=ms`} download>
                  <Download size={13} /> Penyata Deposit PDF (BM)
                </a>
              </div>
            )}
          </div>
          <button type="button" className="btn btn-ghost btn-sm" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>

        {d && (
          <>
            <div className="kv-grid">
              <div>
                <div className="kv-label">Status</div>
                <div className="kv-val"><StatusBadge status={d.lease.status} /></div>
              </div>
              <div>
                <div className="kv-label">Term</div>
                <div className="kv-val tabular">{formatDateDMY(d.lease.start_date)} → {formatDateDMY(d.lease.end_date)}</div>
              </div>
              <div>
                <div className="kv-label">Tenant</div>
                <div className="kv-val">{d.lease.tenant_company || d.lease.tenant_name}</div>
              </div>
              <div>
                <div className="kv-label">Monthly Rent + SC</div>
                <div className="kv-val tabular">
                  {formatRM(d.lease.monthly_rent_rm)} + {formatRM(d.lease.service_charge_rm)}
                </div>
              </div>
              <div style={{ gridColumn: "1 / -1" }}>
                <div className="kv-label">NRIC / SSM (PDPA Protected)</div>
                <div className="kv-val mono" style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                  <span>{revealedValue ?? (d.lease.tenant_id_masked || "—")}</span>
                  {canRevealPii && !revealedValue && (
                    <span className="row-actions" style={{ gap: 6 }}>
                      <input
                        className="input"
                        style={{ minHeight: 30, width: 170, fontSize: 12 }}
                        placeholder="Audit reason..."
                        value={piiReason}
                        onChange={(e) => setPiiReason(e.target.value)}
                      />
                      <button type="button" className="btn btn-sm" onClick={() => void handleRevealId()}>
                        <Eye size={13} /> Reveal
                      </button>
                    </span>
                  )}
                </div>
                {piiError && <div className="alert-banner" style={{ marginTop: 6 }}>{piiError}</div>}
              </div>
            </div>

            <section>
              <h3 style={{ margin: "0 0 8px", fontSize: 14 }}>
                6-Step Onboarding Handover ({d.checklists.filter((c) => c.is_done).length}/6)
              </h3>
              <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                {d.checklists.map((step) => (
                  <label
                    key={step.id}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      gap: 10,
                      padding: "8px 10px",
                      borderRadius: "var(--radius-sm)",
                      background: "var(--surface-2)",
                      border: "1px solid var(--border)",
                      cursor: canEditLeasing ? "pointer" : "default",
                    }}
                  >
                    <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <input
                        type="checkbox"
                        checked={Boolean(step.is_done)}
                        disabled={!canEditLeasing}
                        onChange={() => void toggleStep(step)}
                      />
                      <span>{step.step_order}. {step.title}</span>
                    </span>
                    <span className={`badge ${step.is_done ? "badge-ok" : "badge-muted"}`}>
                      {step.is_done ? "Done" : "Pending"}
                    </span>
                  </label>
                ))}
              </div>
            </section>

            <section>
              <h3 style={{ margin: "0 0 8px", fontSize: 14 }}>
                Deposit Ledger (Held: <span className="tabular">{formatRM(d.deposit_balance.total_held_rm)}</span>)
              </h3>
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr><th>Type</th><th>Entry</th><th>Amount</th><th>Note</th></tr>
                  </thead>
                  <tbody>
                    {d.deposits.map((dep) => (
                      <tr key={dep.id}>
                        <td style={{ textTransform: "capitalize" }}>{dep.deposit_type}</td>
                        <td>{dep.entry_type}</td>
                        <td className="tabular">{formatRM(dep.amount_rm)}</td>
                        <td style={{ color: "var(--muted)" }}>{dep.description}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            {canEditLeasing && (
              <section>
                <h3 style={{ margin: "0 0 8px", fontSize: 14 }}>Log Renewal / 60-Day Termination Notice</h3>
                {noticeError && <div className="alert-banner" style={{ marginBottom: 8 }}>{noticeError}</div>}
                <form onSubmit={submitNotice} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  <div className="form-grid">
                    <div className="field">
                      <label>Notice Type</label>
                      <select className="select" value={noticeType} onChange={(e) => setNoticeType(e.target.value)}>
                        <option value="termination_60d">60-Day Termination (30d Refund SLA)</option>
                        <option value="renewal_90d">90-Day Renewal Intent</option>
                        <option value="sublet_request">Sublet Approval Request</option>
                      </select>
                    </div>
                    <div className="field">
                      <label>Notice Date</label>
                      <input type="date" className="input" value={noticeDate} onChange={(e) => setNoticeDate(e.target.value)} required />
                    </div>
                    <div className="field">
                      <label>Effective / Move-Out Date</label>
                      <input type="date" className="input" value={effectiveDate} onChange={(e) => setEffectiveDate(e.target.value)} required />
                    </div>
                    <div className="field">
                      <label>Notes</label>
                      <input className="input" value={noticeNotes} onChange={(e) => setNoticeNotes(e.target.value)} placeholder="Written notice ref..." />
                    </div>
                  </div>
                  <button type="submit" className="btn btn-primary btn-sm" style={{ alignSelf: "flex-end" }}>
                    Record Notice
                  </button>
                </form>
              </section>
            )}

            {d.notices.length > 0 && (
              <section>
                <h3 style={{ margin: "0 0 8px", fontSize: 14 }}>Recorded Notices</h3>
                {d.notices.map((n) => (
                  <div key={n.id} className="kv-grid" style={{ marginBottom: 8 }}>
                    <div>
                      <div className="kv-label">Type</div>
                      <div className="kv-val">{n.notice_type}</div>
                    </div>
                    <div>
                      <div className="kv-label">Effective / Refund Due</div>
                      <div className="kv-val tabular">
                        {formatDateDMY(n.effective_date)} {n.refund_due_date ? `(Refund due ${formatDateDMY(n.refund_due_date)})` : ""}
                      </div>
                    </div>
                  </div>
                ))}
              </section>
            )}
          </>
        )}
      </aside>
    </div>
  );
}
