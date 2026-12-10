import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Plus, X } from "lucide-react";
import { apiFetch, ApiError, formatRM, formatDateDMY } from "../../api/client";
import type { Facility, FacilityBooking, ParkingPass, Property, RenovationPermit, Unit } from "../../types";
import { useAuth } from "../auth/AuthContext";
import { StatusBadge } from "../../components/StatusBadge";

const NEXT_PERMIT_STEP: Record<string, string | null> = {
  submitted: "docs_verified",
  docs_verified: "deposit_paid",
  deposit_paid: "approved",
  approved: "in_progress",
  in_progress: "completed",
  completed: null,
};

export function OperationsPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const isManager = ["super_admin", "pmo_manager"].includes(user?.role ?? "");
  const canOps = ["super_admin", "pmo_manager", "front_desk"].includes(user?.role ?? "");

  const [tab, setTab] = useState<"permits" | "bookings" | "parking" | "visitors">("permits");
  const [error, setError] = useState("");
  const [showPermitModal, setShowPermitModal] = useState(false);
  const [showBookingModal, setShowBookingModal] = useState(false);
  const [showPassModal, setShowPassModal] = useState(false);

  // Permit form
  const [pUnitId, setPUnitId] = useState("");
  const [pContractor, setPContractor] = useState("");
  const [pIc, setPIc] = useState("");
  const [pScope, setPScope] = useState("");
  const [pStart, setPStart] = useState(new Date().toISOString().slice(0, 10));
  const [pEnd, setPEnd] = useState(new Date(Date.now() + 14 * 86400_000).toISOString().slice(0, 10));

  // Booking form
  const [bFacId, setBFacId] = useState("");
  const [bUnitId, setBUnitId] = useState("");
  const [bName, setBName] = useState("");
  const [bStart, setBStart] = useState("");
  const [bEnd, setBEnd] = useState("");
  const [bVisitors, setBVisitors] = useState("0");

  // Pass form
  const [psPropId, setPsPropId] = useState("");
  const [psUnitId, setPsUnitId] = useState("");
  const [psType, setPsType] = useState("season_reserved");
  const [psHolder, setPsHolder] = useState("");
  const [psPlate, setPsPlate] = useState("");
  const [psUid, setPsUid] = useState("");
  const [psKwh, setPsKwh] = useState("20");

  const propsQ = useQuery({ queryKey: ["properties"], queryFn: () => apiFetch<{ properties: Property[] }>("/api/properties") });
  const unitsQ = useQuery({ queryKey: ["units"], queryFn: () => apiFetch<{ units: Unit[] }>("/api/units") });
  const permitsQ = useQuery({ queryKey: ["ops-permits"], queryFn: () => apiFetch<{ permits: RenovationPermit[] }>("/api/operations/permits") });
  const facQ = useQuery({ queryKey: ["ops-facilities"], queryFn: () => apiFetch<{ facilities: Facility[] }>("/api/operations/facilities") });
  const bookingsQ = useQuery({ queryKey: ["ops-bookings"], queryFn: () => apiFetch<{ bookings: FacilityBooking[] }>("/api/operations/bookings") });
  const passesQ = useQuery({ queryKey: ["ops-passes"], queryFn: () => apiFetch<{ passes: ParkingPass[] }>("/api/operations/passes") });
  const visitorsQ = useQuery({
    queryKey: ["ops-visitors"],
    queryFn: () =>
      apiFetch<{
        visitors: Array<{
          id: number;
          reference_no: string;
          property_code: string;
          unit_code: string;
          visitor_name: string;
          vehicle_plate: string;
          visit_date: string;
          purpose: string;
          status: string;
        }>;
      }>("/api/operations/visitors"),
    enabled: canOps,
  });

  async function updateVisitorStatus(visitorId: number, status: string) {
    setError("");
    try {
      await apiFetch(`/api/operations/visitors/${visitorId}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      await qc.invalidateQueries({ queryKey: ["ops-visitors"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update visitor status.");
    }
  }

  async function advancePermit(p: RenovationPermit) {
    const next = NEXT_PERMIT_STEP[p.step_status];
    if (!next) return;
    setError("");
    try {
      await apiFetch(`/api/operations/permits/${p.id}/step`, {
        method: "PATCH",
        body: JSON.stringify({ step_status: next }),
      });
      await qc.invalidateQueries({ queryKey: ["ops-permits"] });
      await qc.invalidateQueries({ queryKey: ["units"] });
      await qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to advance permit.");
    }
  }

  async function logViolation(p: RenovationPermit) {
    setError("");
    try {
      await apiFetch(`/api/operations/permits/${p.id}/violation`, {
        method: "POST",
        body: JSON.stringify({ reason: "Hacking outside permitted hours / debris" }),
      });
      await qc.invalidateQueries({ queryKey: ["ops-permits"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to log violation.");
    }
  }

  async function submitPermit(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      await apiFetch("/api/operations/permits", {
        method: "POST",
        body: JSON.stringify({
          unit_id: Number(pUnitId || unitsQ.data?.units[0]?.id),
          contractor_name: pContractor,
          contractor_ic: pIc,
          scope_summary: pScope,
          start_date: pStart,
          end_date: pEnd,
        }),
      });
      setPContractor("");
      setPIc("");
      setPScope("");
      setShowPermitModal(false);
      await qc.invalidateQueries({ queryKey: ["ops-permits"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to submit permit.");
    }
  }

  async function submitBooking(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      await apiFetch("/api/operations/bookings", {
        method: "POST",
        body: JSON.stringify({
          facility_id: Number(bFacId || facQ.data?.facilities[0]?.id),
          unit_id: bUnitId ? Number(bUnitId) : null,
          booked_by_name: bName,
          start_at: bStart,
          end_at: bEnd,
          visitor_pass_count: Number(bVisitors) || 0,
        }),
      });
      setBName("");
      setShowBookingModal(false);
      await qc.invalidateQueries({ queryKey: ["ops-bookings"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Booking failed.");
    }
  }

  async function submitPass(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      await apiFetch("/api/operations/passes", {
        method: "POST",
        body: JSON.stringify({
          property_id: Number(psPropId || propsQ.data?.properties[0]?.id),
          unit_id: psUnitId ? Number(psUnitId) : null,
          pass_type: psType,
          holder_name: psHolder,
          vehicle_plate: psPlate,
          card_uid: psUid,
          kwh_used: psType === "ev_log" ? Number(psKwh) || 0 : 0,
        }),
      });
      setPsHolder("");
      setPsPlate("");
      setPsUid("");
      setShowPassModal(false);
      await qc.invalidateQueries({ queryKey: ["ops-passes"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to issue pass.");
    }
  }

  async function reportLost(passId: number) {
    setError("");
    try {
      await apiFetch(`/api/operations/passes/${passId}/report-lost`, { method: "POST" });
      await qc.invalidateQueries({ queryKey: ["ops-passes"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to mark pass lost.");
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-kicker">Property Operations · Concierge & Access</div>
          <h1 className="page-title">Operations Desk</h1>
          <p className="page-subtitle">Renovation fit-out permits (6-step), conflict-free facility bookings, and parking/RFID/EV passes</p>
        </div>
        {canOps && (
          <div className="row-actions">
            {tab === "permits" && (
              <button type="button" className="btn btn-primary" onClick={() => { setError(""); setPUnitId(String(unitsQ.data?.units[0]?.id ?? "")); setShowPermitModal(true); }}>
                <Plus size={15} /> New Fit-Out Permit
              </button>
            )}
            {tab === "bookings" && (
              <button type="button" className="btn btn-primary" onClick={() => { setError(""); setBFacId(String(facQ.data?.facilities[0]?.id ?? "")); setShowBookingModal(true); }}>
                <Plus size={15} /> Book Facility
              </button>
            )}
            {tab === "parking" && (
              <button type="button" className="btn btn-primary" onClick={() => { setError(""); setPsPropId(String(propsQ.data?.properties[0]?.id ?? "")); setShowPassModal(true); }}>
                <Plus size={15} /> Issue Pass / EV Log
              </button>
            )}
          </div>
        )}
      </div>

      {error && <div className="alert-banner" style={{ marginBottom: 16 }}>{error}</div>}

      <div className="tabs" role="tablist">
        <button type="button" className="tab-btn" role="tab" aria-selected={tab === "permits"} onClick={() => setTab("permits")}>
          Renovation Permits ({permitsQ.data?.permits.length ?? 0})
        </button>
        <button type="button" className="tab-btn" role="tab" aria-selected={tab === "bookings"} onClick={() => setTab("bookings")}>
          Facility Bookings ({bookingsQ.data?.bookings.length ?? 0})
        </button>
        <button type="button" className="tab-btn" role="tab" aria-selected={tab === "parking"} onClick={() => setTab("parking")}>
          Parking, RFID & EV ({passesQ.data?.passes.length ?? 0})
        </button>
        {canOps && (
          <button type="button" className="tab-btn" role="tab" aria-selected={tab === "visitors"} onClick={() => setTab("visitors")}>
            Visitor Pre-Regs ({visitorsQ.data?.visitors.length ?? 0})
          </button>
        )}
      </div>

      {tab === "permits" && (
        <section className="panel">
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr><th>Permit</th><th>Unit</th><th>Contractor</th><th>Dates</th><th>Deposit / Fee / Penalty</th><th>Step</th><th>Actions</th></tr>
              </thead>
              <tbody>
                {permitsQ.data?.permits.map((p) => {
                  const nextStep = NEXT_PERMIT_STEP[p.step_status];
                  const canAdvance = nextStep && (isManager || (canOps && !["approved", "in_progress"].includes(nextStep)));
                  return (
                    <tr key={p.id}>
                      <td className="mono">{p.permit_no}</td>
                      <td className="mono">{p.property_code} · {p.unit_code}</td>
                      <td>
                        <div style={{ fontWeight: 500 }}>{p.contractor_name}</div>
                        <div style={{ fontSize: 11, color: "var(--muted)" }}>{p.scope_summary}</div>
                      </td>
                      <td className="tabular">{formatDateDMY(p.start_date)} → {formatDateDMY(p.end_date)}</td>
                      <td className="tabular">
                        {formatRM(p.deposit_rm)} / {formatRM(p.admin_fee_rm)} /{" "}
                        <span style={{ color: p.penalty_rm > 0 ? "var(--danger)" : "var(--muted)" }}>
                          {formatRM(p.penalty_rm)}
                        </span>
                      </td>
                      <td><StatusBadge status={p.step_status} /></td>
                      <td>
                        <div className="row-actions">
                          {canAdvance && (
                            <button type="button" className="btn btn-sm" onClick={() => void advancePermit(p)}>
                              Advance → {nextStep}
                            </button>
                          )}
                          {isManager && p.step_status !== "completed" && (
                            <button type="button" className="btn btn-danger btn-sm" onClick={() => void logViolation(p)}>
                              <AlertTriangle size={12} /> +RM500
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === "bookings" && (
        <section className="panel">
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr><th>Booking</th><th>Facility</th><th>Booked By</th><th>Window</th><th>Visitors</th><th>Fee + Deposit</th><th>Status</th></tr>
              </thead>
              <tbody>
                {bookingsQ.data?.bookings.map((b) => (
                  <tr key={b.id}>
                    <td className="mono">{b.booking_no}</td>
                    <td>{b.facility_name} ({b.property_code})</td>
                    <td>{b.booked_by_name} {b.unit_code ? `· ${b.unit_code}` : ""}</td>
                    <td className="tabular">{b.start_at.replace("T", " ")} → {b.end_at.slice(11)}</td>
                    <td className="tabular">{b.visitor_pass_count}</td>
                    <td className="tabular">{formatRM(b.fee_rm)} + {formatRM(b.deposit_rm)}</td>
                    <td><StatusBadge status={b.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === "parking" && (
        <section className="panel">
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr><th>Type</th><th>Holder / Unit</th><th>Plate / Card UID</th><th>Monthly / One-Time</th><th>Status</th><th>Action</th></tr>
              </thead>
              <tbody>
                {passesQ.data?.passes.map((ps) => (
                  <tr key={ps.id}>
                    <td className="mono">{ps.pass_type}</td>
                    <td>{ps.holder_name} {ps.unit_code ? `· ${ps.unit_code}` : ""}</td>
                    <td className="mono">{ps.vehicle_plate || "—"} / {ps.card_uid || "—"}</td>
                    <td className="tabular">{formatRM(ps.monthly_fee_rm)} / {formatRM(ps.one_time_fee_rm)}</td>
                    <td><StatusBadge status={ps.status} /></td>
                    <td>
                      {canOps && ps.status === "active" && ps.pass_type !== "ev_log" && (
                        <button type="button" className="btn btn-danger btn-sm" onClick={() => void reportLost(ps.id)}>
                          Report Lost (+RM30)
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === "visitors" && canOps && (
        <section className="panel">
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr><th>Ref</th><th>Unit</th><th>Visitor / Contractor</th><th>Plate</th><th>Visit Date</th><th>Purpose</th><th>Status</th><th>Action</th></tr>
              </thead>
              <tbody>
                {visitorsQ.data?.visitors.length ? (
                  visitorsQ.data.visitors.map((v) => (
                    <tr key={v.id}>
                      <td className="mono">{v.reference_no}</td>
                      <td className="mono">{v.property_code} · {v.unit_code}</td>
                      <td>{v.visitor_name}</td>
                      <td className="mono">{v.vehicle_plate || "—"}</td>
                      <td className="tabular">{formatDateDMY(v.visit_date)}</td>
                      <td style={{ textTransform: "capitalize" }}>{v.purpose}</td>
                      <td><StatusBadge status={v.status} /></td>
                      <td>
                        <div className="row-actions" style={{ gap: "0.35rem" }}>
                          {v.status === "expected" && (
                            <button type="button" className="btn btn-primary btn-sm" onClick={() => void updateVisitorStatus(v.id, "checked_in")}>
                              Check In
                            </button>
                          )}
                          {v.status === "checked_in" && (
                            <button type="button" className="btn btn-sm" onClick={() => void updateVisitorStatus(v.id, "checked_out")}>
                              Check Out
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan={8} style={{ color: "var(--muted)" }}>
                      No pre-registered visitors yet. Share /portal links from Unit 360° or the home page.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {showPermitModal && (
        <div className="overlay-center" role="dialog" aria-modal="true" aria-label="New Renovation Permit">
          <div className="modal">
            <div className="modal-header">
              <div>
                <h3 className="modal-title">Apply Renovation / Fit-Out Permit</h3>
                <p className="page-subtitle">Server enforces RM 3,000.00 refundable deposit + RM 200.00 admin fee.</p>
              </div>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowPermitModal(false)}><X size={16} /></button>
            </div>
            <form onSubmit={submitPermit} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div className="form-grid">
                <div className="field">
                  <label>Unit</label>
                  <select className="select" value={pUnitId} onChange={(e) => setPUnitId(e.target.value)} required>
                    {unitsQ.data?.units.map((u) => (
                      <option key={u.id} value={String(u.id)}>{u.property_code} · {u.unit_code}</option>
                    ))}
                  </select>
                </div>
                <div className="field"><label>Contractor Name</label><input className="input" value={pContractor} onChange={(e) => setPContractor(e.target.value)} required /></div>
                <div className="field"><label>Supervisor NRIC (Masked)</label><input className="input" value={pIc} onChange={(e) => setPIc(e.target.value)} /></div>
                <div className="field"><label>Start Date</label><input type="date" className="input" value={pStart} onChange={(e) => setPStart(e.target.value)} required /></div>
                <div className="field"><label>End Date</label><input type="date" className="input" value={pEnd} onChange={(e) => setPEnd(e.target.value)} required /></div>
              </div>
              <div className="field"><label>Work Scope</label><input className="input" value={pScope} onChange={(e) => setPScope(e.target.value)} required /></div>
              <div className="row-actions" style={{ justifyContent: "flex-end" }}>
                <button type="button" className="btn" onClick={() => setShowPermitModal(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary">Submit Permit</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {showBookingModal && (
        <div className="overlay-center" role="dialog" aria-modal="true" aria-label="Book Facility">
          <div className="modal">
            <div className="modal-header">
              <h3 className="modal-title">Book Facility (Overlap Checked)</h3>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowBookingModal(false)}><X size={16} /></button>
            </div>
            <form onSubmit={submitBooking} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div className="form-grid">
                <div className="field">
                  <label>Facility</label>
                  <select className="select" value={bFacId} onChange={(e) => setBFacId(e.target.value)} required>
                    {facQ.data?.facilities.map((f) => (
                      <option key={f.id} value={String(f.id)}>{f.name} ({formatRM(f.hourly_rate_rm)}/hr)</option>
                    ))}
                  </select>
                </div>
                <div className="field">
                  <label>Unit (optional)</label>
                  <select className="select" value={bUnitId} onChange={(e) => setBUnitId(e.target.value)}>
                    <option value="">External / Walk-In</option>
                    {unitsQ.data?.units.map((u) => (
                      <option key={u.id} value={String(u.id)}>{u.property_code} · {u.unit_code}</option>
                    ))}
                  </select>
                </div>
                <div className="field"><label>Booked By</label><input className="input" value={bName} onChange={(e) => setBName(e.target.value)} required /></div>
                <div className="field"><label>Visitor Passes</label><input type="number" min="0" className="input" value={bVisitors} onChange={(e) => setBVisitors(e.target.value)} /></div>
                <div className="field"><label>Start (YYYY-MM-DDTHH:MM)</label><input type="datetime-local" className="input" value={bStart} onChange={(e) => setBStart(e.target.value)} required /></div>
                <div className="field"><label>End (YYYY-MM-DDTHH:MM)</label><input type="datetime-local" className="input" value={bEnd} onChange={(e) => setBEnd(e.target.value)} required /></div>
              </div>
              <div className="row-actions" style={{ justifyContent: "flex-end" }}>
                <button type="button" className="btn" onClick={() => setShowBookingModal(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary">Confirm Booking</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {showPassModal && (
        <div className="overlay-center" role="dialog" aria-modal="true" aria-label="Issue Pass">
          <div className="modal">
            <div className="modal-header">
              <h3 className="modal-title">Issue Parking / Access Pass / EV Log</h3>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowPassModal(false)}><X size={16} /></button>
            </div>
            <form onSubmit={submitPass} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div className="form-grid">
                <div className="field">
                  <label>Property</label>
                  <select className="select" value={psPropId} onChange={(e) => setPsPropId(e.target.value)} required>
                    {propsQ.data?.properties.map((p) => (
                      <option key={p.id} value={String(p.id)}>{p.code}</option>
                    ))}
                  </select>
                </div>
                <div className="field">
                  <label>Unit (optional)</label>
                  <select className="select" value={psUnitId} onChange={(e) => setPsUnitId(e.target.value)}>
                    <option value="">None</option>
                    {unitsQ.data?.units.map((u) => (
                      <option key={u.id} value={String(u.id)}>{u.unit_code}</option>
                    ))}
                  </select>
                </div>
                <div className="field">
                  <label>Pass Type (Fixed Tariff)</label>
                  <select className="select" value={psType} onChange={(e) => setPsType(e.target.value)}>
                    <option value="season_reserved">Season Reserved (RM220/mo)</option>
                    <option value="season_floating">Season Floating (RM120/mo)</option>
                    <option value="season_motorcycle">Motorcycle Season (RM80/mo)</option>
                    <option value="rfid_tag">RFID Tag (RM60 once)</option>
                    <option value="access_card">Access Card (RM50 once)</option>
                    <option value="ev_log">EV Charging 11kW (RM1.20/kWh)</option>
                  </select>
                </div>
                <div className="field"><label>Holder Name</label><input className="input" value={psHolder} onChange={(e) => setPsHolder(e.target.value)} required /></div>
                <div className="field"><label>Vehicle Plate</label><input className="input" value={psPlate} onChange={(e) => setPsPlate(e.target.value)} /></div>
                <div className="field"><label>Card / RFID UID</label><input className="input" value={psUid} onChange={(e) => setPsUid(e.target.value)} /></div>
                {psType === "ev_log" && (
                  <div className="field"><label>Energy Used (kWh)</label><input type="number" step="0.1" min="0.1" className="input" value={psKwh} onChange={(e) => setPsKwh(e.target.value)} /></div>
                )}
              </div>
              <div className="row-actions" style={{ justifyContent: "flex-end" }}>
                <button type="button" className="btn" onClick={() => setShowPassModal(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary">Issue</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
