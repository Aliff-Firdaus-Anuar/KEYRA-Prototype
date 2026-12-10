import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, CheckCircle2, ShieldAlert, UserCheck, Wrench } from "lucide-react";
import { formatDateDMY } from "../../api/client";

interface DefectReceipt {
  reference_no: string;
  unit_code: string;
  severity: string;
  sla_hours: number;
  status: string;
  message: string;
}

interface VisitorReceipt {
  reference_no: string;
  unit_code: string;
  visit_date: string;
  status: string;
  instructions: string;
}

export function TenantPortalPage() {
  const { unitCode: routeUnit } = useParams<{ unitCode?: string }>();
  const [tab, setTab] = useState<"defect" | "visitor">("defect");
  const [unitCode, setUnitCode] = useState((routeUnit || "").toUpperCase());

  // Defect state
  const [category, setCategory] = useState("plumbing");
  const [urgency, setUrgency] = useState("normal");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [reporterName, setReporterName] = useState("");
  const [reporterPhone, setReporterPhone] = useState("");
  const [photo, setPhoto] = useState<File | null>(null);
  const [defectReceipt, setDefectReceipt] = useState<DefectReceipt | null>(null);

  // Visitor state
  const [visitorName, setVisitorName] = useState("");
  const [vehiclePlate, setVehiclePlate] = useState("");
  const [visitDate, setVisitDate] = useState(new Date().toISOString().slice(0, 10));
  const [purpose, setPurpose] = useState("visitor");
  const [visitorReceipt, setVisitorReceipt] = useState<VisitorReceipt | null>(null);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submitDefect(e: FormEvent) {
    e.preventDefault();
    setError("");
    setDefectReceipt(null);
    setBusy(true);
    try {
      const form = new FormData();
      form.append("unit_code", unitCode.trim());
      form.append("category", category);
      form.append("urgency", urgency);
      form.append("title", title.trim());
      form.append("description", description.trim());
      form.append("reporter_name", reporterName.trim() || "Tenant");
      form.append("reporter_phone", reporterPhone.trim());
      if (photo) form.append("photo", photo);

      const res = await fetch("/api/public/report-defect", { method: "POST", body: form });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Unable to submit maintenance report.");
      setDefectReceipt(data as DefectReceipt);
      setTitle("");
      setDescription("");
      setPhoto(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Submission failed.");
    } finally {
      setBusy(false);
    }
  }

  async function submitVisitor(e: FormEvent) {
    e.preventDefault();
    setError("");
    setVisitorReceipt(null);
    setBusy(true);
    try {
      const res = await fetch("/api/public/visitor-prereg", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          unit_code: unitCode.trim(),
          visitor_name: visitorName.trim(),
          vehicle_plate: vehiclePlate.trim(),
          visit_date: visitDate,
          purpose,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Unable to register visitor.");
      setVisitorReceipt(data as VisitorReceipt);
      setVisitorName("");
      setVehiclePlate("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ position: "relative", minHeight: "100vh" }}>
      <div className="spatial-stage" aria-hidden="true">
        <div className="spatial-scrim" />
        <div className="spatial-grid" />
      </div>

      <main
        id="main-content"
        className="reveal-in"
        style={{ position: "relative", zIndex: 2, width: "min(100% - 2rem, 42rem)", margin: "0 auto", padding: "2rem 0 4rem" }}
      >
        <div style={{ marginBottom: "1rem", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <Link to="/" className="btn btn-sm btn-ghost" style={{ paddingLeft: 0 }}>
            <ArrowLeft size={14} /> KEYRA V3 Home
          </Link>
          <span className="status-pill">PAC Self-Service QR Portal</span>
        </div>

        <section className="panel" style={{ display: "flex", flexDirection: "column", gap: "1.1rem" }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "0.75rem" }}>
            <div>
              <div className="page-kicker">Tenant &amp; Visitor Intake (No Login Required)</div>
              <h1 className="page-title" style={{ fontSize: "1.85rem" }}>PAC Unit Portal</h1>
            </div>
            <img src="/brand/logo-mark.png" alt="KEYRA Mark" style={{ width: "2.2rem", height: "2.2rem", objectFit: "contain" }} />
          </div>

          <div className="tabs" role="tablist" style={{ marginBottom: 0 }}>
            <button
              type="button"
              role="tab"
              className="tab-btn"
              aria-selected={tab === "defect"}
              onClick={() => {
                setTab("defect");
                setError("");
              }}
            >
              <Wrench size={14} style={{ marginRight: "0.35rem", verticalAlign: "middle" }} />
              Report Defect
            </button>
            <button
              type="button"
              role="tab"
              className="tab-btn"
              aria-selected={tab === "visitor"}
              onClick={() => {
                setTab("visitor");
                setError("");
              }}
            >
              <UserCheck size={14} style={{ marginRight: "0.35rem", verticalAlign: "middle" }} />
              Pre-Register Visitor
            </button>
          </div>

          {error && <div className="alert-banner">{error}</div>}

          <div className="field">
            <label htmlFor="portal-unit">Unit Code</label>
            <input
              id="portal-unit"
              className="input mono"
              value={unitCode}
              onChange={(e) => setUnitCode(e.target.value.toUpperCase())}
              placeholder="Unit code from your tenancy agreement"
              required
            />
          </div>

          {tab === "defect" && (
            <>
              {defectReceipt && (
                <div className="ai-card" data-tone="ok">
                  <div className="row-actions">
                    <CheckCircle2 size={16} style={{ color: "var(--ok)" }} />
                    <strong className="mono">{defectReceipt.reference_no}</strong>
                    <span className="badge badge-info">{defectReceipt.severity.toUpperCase()} · {defectReceipt.sla_hours}h SLA</span>
                  </div>
                  <p style={{ margin: 0, fontSize: "0.86rem" }}>{defectReceipt.message}</p>
                </div>
              )}

              <form onSubmit={submitDefect} style={{ display: "flex", flexDirection: "column", gap: "0.85rem" }}>
                <div className="form-grid">
                  <div className="field">
                    <label htmlFor="portal-cat">Category</label>
                    <select id="portal-cat" className="select" value={category} onChange={(e) => setCategory(e.target.value)}>
                      <option value="plumbing">Plumbing / Water Leak</option>
                      <option value="electrical">Electrical / Power</option>
                      <option value="aircond">Aircond / HVAC</option>
                      <option value="lift">Lift / Access</option>
                      <option value="fire_safety">Fire Safety</option>
                      <option value="general">General Defect</option>
                    </select>
                  </div>
                  <div className="field">
                    <label htmlFor="portal-urg">Urgency</label>
                    <select id="portal-urg" className="select" value={urgency} onChange={(e) => setUrgency(e.target.value)}>
                      <option value="normal">Normal (3 Working Days)</option>
                      <option value="urgent">Urgent (24h SLA)</option>
                      <option value="emergency">Emergency (4h SLA)</option>
                    </select>
                  </div>
                </div>

                <div className="field">
                  <label htmlFor="portal-title">Issue Summary</label>
                  <input
                    id="portal-title"
                    className="input"
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    placeholder="e.g. Pantry sink pipe leaking"
                    required
                  />
                </div>

                <div className="field">
                  <label htmlFor="portal-desc">Details</label>
                  <textarea
                    id="portal-desc"
                    className="textarea"
                    rows={3}
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                    placeholder="Location inside unit & access notes..."
                  />
                </div>

                <div className="form-grid">
                  <div className="field">
                    <label htmlFor="portal-name">Your Name</label>
                    <input id="portal-name" className="input" value={reporterName} onChange={(e) => setReporterName(e.target.value)} placeholder="Contact person" />
                  </div>
                  <div className="field">
                    <label htmlFor="portal-phone">Phone / WhatsApp</label>
                    <input id="portal-phone" className="input" value={reporterPhone} onChange={(e) => setReporterPhone(e.target.value)} placeholder="01X-XXXXXXX" />
                  </div>
                </div>

                <div className="field">
                  <label htmlFor="portal-photo">Defect Photo (Optional · JPEG/PNG/WebP)</label>
                  <input id="portal-photo" type="file" accept=".jpg,.jpeg,.png,.webp" className="input" onChange={(e) => setPhoto(e.target.files?.[0] ?? null)} />
                </div>

                <button type="submit" className="btn btn-primary" disabled={busy}>
                  {busy ? "Submitting..." : "Submit Maintenance Request"}
                </button>
              </form>
            </>
          )}

          {tab === "visitor" && (
            <>
              {visitorReceipt && (
                <div className="ai-card" data-tone="ok">
                  <div className="row-actions">
                    <CheckCircle2 size={16} style={{ color: "var(--ok)" }} />
                    <strong className="mono">{visitorReceipt.reference_no}</strong>
                    <span className="badge badge-ok">{formatDateDMY(visitorReceipt.visit_date)}</span>
                  </div>
                  <p style={{ margin: 0, fontSize: "0.86rem" }}>{visitorReceipt.instructions}</p>
                </div>
              )}

              <form onSubmit={submitVisitor} style={{ display: "flex", flexDirection: "column", gap: "0.85rem" }}>
                <div className="field">
                  <label htmlFor="vis-name">Visitor / Contractor Full Name</label>
                  <input id="vis-name" className="input" value={visitorName} onChange={(e) => setVisitorName(e.target.value)} placeholder="e.g. Muhammad Hafiz" required />
                </div>
                <div className="form-grid">
                  <div className="field">
                    <label htmlFor="vis-plate">Vehicle Plate</label>
                    <input id="vis-plate" className="input mono" value={vehiclePlate} onChange={(e) => setVehiclePlate(e.target.value.toUpperCase())} placeholder="e.g. WXY 8812" />
                  </div>
                  <div className="field">
                    <label htmlFor="vis-date">Visit Date</label>
                    <input id="vis-date" type="date" className="input" value={visitDate} onChange={(e) => setVisitDate(e.target.value)} required />
                  </div>
                </div>
                <div className="field">
                  <label htmlFor="vis-purpose">Purpose</label>
                  <select id="vis-purpose" className="select" value={purpose} onChange={(e) => setPurpose(e.target.value)}>
                    <option value="visitor">Guest / Client Meeting</option>
                    <option value="delivery">Delivery / Loading Bay</option>
                    <option value="contractor">Approved Contractor / Service</option>
                    <option value="overnight">Temporary Overnight Pass (before 23:00)</option>
                  </select>
                </div>
                <button type="submit" className="btn btn-primary" disabled={busy}>
                  {busy ? "Registering..." : "Pre-Register Visitor Pass"}
                </button>
              </form>
            </>
          )}

          <div style={{ borderTop: "1px solid var(--border)", paddingTop: "0.75rem", display: "flex", gap: "0.5rem", fontSize: "0.78rem", color: "var(--muted)" }}>
            <ShieldAlert size={15} style={{ color: "var(--primary)", flexShrink: 0 }} />
            <span>
              Emergency 24h Hotline (burst pipe, power trip, lift entrapment): <strong className="mono">03-5500 0001</strong>.
            </span>
          </div>
        </section>
      </main>
    </div>
  );
}
