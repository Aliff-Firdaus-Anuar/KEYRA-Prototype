import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Plus, X } from "lucide-react";
import { apiFetch, ApiError, formatRM, formatDateDMY } from "../../api/client";
import type { DashboardSummary, Invoice, Unit } from "../../types";
import { useAuth } from "../auth/AuthContext";
import { ProportionalBar } from "../../components/DataViz";
import { StatusBadge } from "../../components/StatusBadge";

interface ArrearsPayload {
  summary: DashboardSummary;
  overdue_invoices: Invoice[];
}

export function FinancePage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const isFinance = ["super_admin", "finance_officer"].includes(user?.role ?? "");
  const canDownloadBoardPack = ["super_admin", "pmo_manager", "finance_officer"].includes(user?.role ?? "");

  const [tab, setTab] = useState<"invoices" | "arrears">("invoices");
  const [statusFilter, setStatusFilter] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Modals
  const [showNewInv, setShowNewInv] = useState(false);
  const [showMonthly, setShowMonthly] = useState(false);
  const [payInvoice, setPayInvoice] = useState<Invoice | null>(null);

  // New invoice form
  const [invUnitId, setInvUnitId] = useState("");
  const [invType, setInvType] = useState("service_charge");
  const [invDue, setInvDue] = useState(new Date().toISOString().slice(0, 10));
  const [invSub, setInvSub] = useState("850");
  const [invNotes, setInvNotes] = useState("");

  // Monthly billing
  const [billingPeriod, setBillingPeriod] = useState(new Date().toISOString().slice(0, 7));

  // Payment modal
  const [payAmt, setPayAmt] = useState("");
  const [payMethod, setPayMethod] = useState("bank_transfer");
  const [payRef, setPayRef] = useState("");
  const [payIdempKey, setPayIdempKey] = useState("");

  const unitsQ = useQuery({ queryKey: ["units"], queryFn: () => apiFetch<{ units: Unit[] }>("/api/units") });
  const invQ = useQuery({
    queryKey: ["finance-invoices", statusFilter],
    queryFn: () => {
      const p = new URLSearchParams();
      if (statusFilter) p.set("status", statusFilter);
      return apiFetch<{ invoices: Invoice[] }>(`/api/finance/invoices?${p.toString()}`);
    },
  });
  const arrearsQ = useQuery({
    queryKey: ["finance-arrears"],
    queryFn: () => apiFetch<ArrearsPayload>("/api/finance/arrears"),
  });

  async function refreshAll() {
    await qc.invalidateQueries({ queryKey: ["finance-invoices"] });
    await qc.invalidateQueries({ queryKey: ["finance-arrears"] });
    await qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
  }

  async function submitInvoice(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      await apiFetch("/api/finance/invoices", {
        method: "POST",
        body: JSON.stringify({
          unit_id: Number(invUnitId || unitsQ.data?.units[0]?.id),
          charge_type: invType,
          due_date: invDue,
          subtotal_rm: Number(invSub),
          notes: invNotes,
        }),
      });
      setInvNotes("");
      setShowNewInv(false);
      await refreshAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create invoice.");
    }
  }

  async function runMonthlyBilling(e: FormEvent) {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      const res = await apiFetch<{ billing_period: string; created_count: number; skipped_count: number }>(
        "/api/finance/invoices/generate-monthly",
        {
          method: "POST",
          body: JSON.stringify({ billing_period: billingPeriod }),
        },
      );
      setNotice(`Generated ${res.created_count} rent invoices for ${res.billing_period} (${res.skipped_count} already billed).`);
      setShowMonthly(false);
      await refreshAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Monthly generation failed.");
    }
  }

  async function submitPayment(e: FormEvent) {
    e.preventDefault();
    if (!payInvoice) return;
    setError("");
    try {
      await apiFetch(`/api/finance/invoices/${payInvoice.id}/payments`, {
        method: "POST",
        body: JSON.stringify({
          amount_rm: Number(payAmt),
          method: payMethod,
          reference_no: payRef,
          idempotency_key: payIdempKey,
        }),
      });
      setPayInvoice(null);
      setPayRef("");
      await refreshAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Payment failed.");
    }
  }

  async function applyInterest(invId: number) {
    setError("");
    try {
      await apiFetch(`/api/finance/invoices/${invId}/late-interest`, {
        method: "POST",
        body: JSON.stringify({ rate_pct: 1.5 }),
      });
      await refreshAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to apply late interest.");
    }
  }

  const aging = arrearsQ.data?.summary.arrears_aging ?? {};

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-kicker">Finance & Escrow · Billing Ledger</div>
          <h1 className="page-title">Finance Ledger & Arrears</h1>
          <p className="page-subtitle">Monthly billing, idempotent receipts, 30/60/90+ day arrears aging, and board packs</p>
        </div>
        <div className="row-actions">
          {canDownloadBoardPack && (
            <a className="btn" href="/api/reports/board-pack.xlsx" download>
              <Download size={15} /> Board Pack (.xlsx)
            </a>
          )}
          {isFinance && (
            <>
              <button type="button" className="btn" onClick={() => { setError(""); setShowMonthly(true); }}>
                Generate Monthly Rent
              </button>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => {
                  setError("");
                  setInvUnitId(String(unitsQ.data?.units[0]?.id ?? ""));
                  setShowNewInv(true);
                }}
              >
                <Plus size={15} /> New Invoice
              </button>
            </>
          )}
        </div>
      </div>

      {error && <div className="alert-banner" style={{ marginBottom: 16 }}>{error}</div>}
      {notice && <div className="alert-banner alert-ok" style={{ marginBottom: 16 }}>{notice}</div>}

      <section className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">Collection Rate</div>
          <div className="kpi-value">{arrearsQ.data ? `${(arrearsQ.data.summary.collection_rate_pct ?? 100).toFixed(1)}%` : "—"}</div>
          <div className="kpi-sub tabular">{formatRM(arrearsQ.data?.summary.total_collected_rm ?? 0)} collected</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">1–30 Days Overdue</div>
          <div className="kpi-value">{formatRM(aging.days_1_30 ?? 0)}</div>
          <div className="kpi-sub">Early reminder window</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">31–60 Days Overdue</div>
          <div className="kpi-value" style={{ color: "var(--warn)" }}>{formatRM(aging.days_31_60 ?? 0)}</div>
          <div className="kpi-sub">PMO follow-up required</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">61–90+ Days Overdue</div>
          <div className="kpi-value" style={{ color: "var(--danger)" }}>
            {formatRM((aging.days_61_90 ?? 0) + (aging.days_90_plus ?? 0))}
          </div>
          <div className="kpi-sub tabular">90+d: {formatRM(aging.days_90_plus ?? 0)}</div>
        </div>
      </section>

      <section className="panel" style={{ marginBottom: "1.15rem" }}>
        <div className="kpi-label" style={{ marginBottom: "0.55rem" }}>Portfolio Arrears Aging Mix</div>
        <ProportionalBar
          title="Finance Arrears Aging"
          emptyLabel="Zero overdue arrears across portfolio"
          segments={[
            { label: "1-30d", value: aging.days_1_30 ?? 0, displayValue: formatRM(aging.days_1_30 ?? 0), color: "var(--accent)" },
            { label: "31-60d", value: aging.days_31_60 ?? 0, displayValue: formatRM(aging.days_31_60 ?? 0), color: "var(--warn)" },
            { label: "61-90d", value: aging.days_61_90 ?? 0, displayValue: formatRM(aging.days_61_90 ?? 0), color: "var(--primary)" },
            { label: "90+d", value: aging.days_90_plus ?? 0, displayValue: formatRM(aging.days_90_plus ?? 0), color: "var(--danger)" },
          ]}
        />
      </section>

      <div className="tabs" role="tablist">
        <button type="button" className="tab-btn" role="tab" aria-selected={tab === "invoices"} onClick={() => setTab("invoices")}>
          Invoices ({invQ.data?.invoices.length ?? 0})
        </button>
        <button type="button" className="tab-btn" role="tab" aria-selected={tab === "arrears"} onClick={() => setTab("arrears")}>
          Arrears Aging ({arrearsQ.data?.overdue_invoices.length ?? 0})
        </button>
      </div>

      {tab === "invoices" && (
        <>
          <div className="panel" style={{ marginBottom: 16 }}>
            <select className="select" style={{ maxWidth: 200 }} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="">All Statuses</option>
              <option value="unpaid">Unpaid</option>
              <option value="partial">Partial</option>
              <option value="paid">Paid</option>
              <option value="void">Void</option>
            </select>
          </div>
          <section className="panel">
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr><th>Invoice</th><th>Unit</th><th>Tenant</th><th>Type</th><th>Due Date</th><th>Total</th><th>Paid</th><th>Balance</th><th>Status</th><th>Action</th></tr>
                </thead>
                <tbody>
                  {invQ.data?.invoices.map((inv) => (
                    <tr key={inv.id}>
                      <td className="mono">{inv.invoice_no}</td>
                      <td className="mono">{inv.property_code} · {inv.unit_code}</td>
                      <td>{inv.tenant_company || inv.tenant_name || "—"}</td>
                      <td style={{ textTransform: "capitalize" }}>{inv.charge_type.replace("_", " ")}</td>
                      <td className="tabular">{formatDateDMY(inv.due_date)}</td>
                      <td className="tabular">{formatRM(inv.total_rm)}</td>
                      <td className="tabular">{formatRM(inv.paid_rm)}</td>
                      <td className="tabular" style={{ fontWeight: 600 }}>{formatRM(inv.balance_rm ?? 0)}</td>
                      <td><StatusBadge status={inv.status} /></td>
                      <td>
                        <div className="row-actions" style={{ gap: "0.35rem" }}>
                          <a className="btn btn-sm" href={`/api/reports/invoices/${inv.id}/pdf`} download title="Download Official PDF">
                            <Download size={12} /> PDF
                          </a>
                          {isFinance && inv.status !== "paid" && inv.status !== "void" && (
                            <button
                              type="button"
                              className="btn btn-primary btn-sm"
                              onClick={() => {
                                setError("");
                                setPayInvoice(inv);
                                setPayAmt(String(inv.balance_rm ?? inv.total_rm));
                                setPayIdempKey(crypto.randomUUID());
                              }}
                            >
                              Record Payment
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}

      {tab === "arrears" && (
        <section className="panel">
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr><th>Invoice</th><th>Unit</th><th>Tenant</th><th>Due Date</th><th>Days Overdue</th><th>Bucket</th><th>Balance</th><th>Actions</th></tr>
              </thead>
              <tbody>
                {arrearsQ.data?.overdue_invoices.map((inv) => (
                  <tr key={inv.id}>
                    <td className="mono">{inv.invoice_no}</td>
                    <td className="mono">{inv.property_code} · {inv.unit_code}</td>
                    <td>{inv.tenant_company || inv.tenant_name || "—"}</td>
                    <td className="tabular">{formatDateDMY(inv.due_date)}</td>
                    <td className="tabular">{inv.days_overdue}d</td>
                    <td>
                      <span className={`badge ${(inv.days_overdue ?? 0) > 60 ? "badge-danger" : "badge-warn"}`}>
                        {inv.bucket}
                      </span>
                    </td>
                    <td className="tabular" style={{ fontWeight: 600 }}>{formatRM(inv.balance_rm ?? 0)}</td>
                    <td>
                      {isFinance && (
                        <div className="row-actions">
                          <button type="button" className="btn btn-sm" onClick={() => void applyInterest(inv.id)}>
                            +1.5% Interest
                          </button>
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            onClick={() => {
                              setPayInvoice(inv);
                              setPayAmt(String(inv.balance_rm ?? 0));
                              setPayIdempKey(crypto.randomUUID());
                            }}
                          >
                            Pay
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

      {showNewInv && (
        <div className="overlay-center" role="dialog" aria-modal="true" aria-label="Create Invoice">
          <div className="modal">
            <div className="modal-header">
              <h3 className="modal-title">Create Invoice</h3>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowNewInv(false)}><X size={16} /></button>
            </div>
            <form onSubmit={submitInvoice} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div className="form-grid">
                <div className="field">
                  <label>Unit</label>
                  <select className="select" value={invUnitId} onChange={(e) => setInvUnitId(e.target.value)} required>
                    {unitsQ.data?.units.map((u) => (
                      <option key={u.id} value={String(u.id)}>{u.property_code} · {u.unit_code}</option>
                    ))}
                  </select>
                </div>
                <div className="field">
                  <label>Charge Type</label>
                  <select className="select" value={invType} onChange={(e) => setInvType(e.target.value)}>
                    <option value="rent">Rent</option>
                    <option value="service_charge">Service Charge</option>
                    <option value="utility">Utility</option>
                    <option value="renovation_fee">Renovation Fee</option>
                    <option value="facility">Facility</option>
                    <option value="penalty">Penalty</option>
                  </select>
                </div>
                <div className="field"><label>Due Date</label><input type="date" className="input" value={invDue} onChange={(e) => setInvDue(e.target.value)} required /></div>
                <div className="field"><label>Amount (RM)</label><input type="number" step="0.01" min="0.01" className="input" value={invSub} onChange={(e) => setInvSub(e.target.value)} required /></div>
              </div>
              <div className="field"><label>Notes</label><input className="input" value={invNotes} onChange={(e) => setInvNotes(e.target.value)} /></div>
              <div className="row-actions" style={{ justifyContent: "flex-end" }}>
                <button type="button" className="btn" onClick={() => setShowNewInv(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary">Create Invoice</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {showMonthly && (
        <div className="overlay-center" role="dialog" aria-modal="true" aria-label="Generate Monthly Rent">
          <div className="modal">
            <div className="modal-header">
              <h3 className="modal-title">Generate Monthly Rent Invoices</h3>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowMonthly(false)}><X size={16} /></button>
            </div>
            <p className="page-subtitle" style={{ margin: 0 }}>
              Idempotently bills all active leases for the selected month (already-billed leases are skipped).
            </p>
            <form onSubmit={runMonthlyBilling} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div className="field">
                <label>Billing Period (YYYY-MM)</label>
                <input type="month" className="input" value={billingPeriod} onChange={(e) => setBillingPeriod(e.target.value)} required />
              </div>
              <div className="row-actions" style={{ justifyContent: "flex-end" }}>
                <button type="button" className="btn" onClick={() => setShowMonthly(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary">Generate Invoices</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {payInvoice && (
        <div className="overlay-center" role="dialog" aria-modal="true" aria-label="Record Payment">
          <div className="modal">
            <div className="modal-header">
              <h3 className="modal-title">Record Payment — {payInvoice.invoice_no}</h3>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setPayInvoice(null)}><X size={16} /></button>
            </div>
            <form onSubmit={submitPayment} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div className="form-grid">
                <div className="field"><label>Amount (RM)</label><input type="number" step="0.01" min="0.01" className="input" value={payAmt} onChange={(e) => setPayAmt(e.target.value)} required /></div>
                <div className="field">
                  <label>Method</label>
                  <select className="select" value={payMethod} onChange={(e) => setPayMethod(e.target.value)}>
                    <option value="bank_transfer">Bank Transfer</option>
                    <option value="fpx">FPX</option>
                    <option value="cheque">Cheque</option>
                    <option value="cash">Cash</option>
                    <option value="contra_deposit">Contra Deposit</option>
                  </select>
                </div>
              </div>
              <div className="field"><label>Bank / Receipt Reference</label><input className="input" value={payRef} onChange={(e) => setPayRef(e.target.value)} placeholder="e.g. MBB-882190" /></div>
              <div className="row-actions" style={{ justifyContent: "flex-end" }}>
                <button type="button" className="btn" onClick={() => setPayInvoice(null)}>Cancel</button>
                <button type="submit" className="btn btn-primary">Confirm Payment</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
