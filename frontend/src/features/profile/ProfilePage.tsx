import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Calendar, Mail, MapPin, Save, ShieldCheck, UserCheck } from "lucide-react";
import { apiFetch, ApiError } from "../../api/client";
import type { User } from "../../types";

interface OutlookSummaryResponse {
  mode: "graph_live" | "local_ics_ready";
  sso_configured: boolean;
  allowed_domain: string;
  unread_count: number | null;
  overdue_tasks: number;
  upcoming_meetings: number;
  calendar_events: Array<{
    subject: string;
    start: string;
    location: string;
    is_online: boolean;
  }>;
}

interface ProfileResponse {
  profile: User;
  activity: Array<{
    id: number;
    ts: number;
    action: string;
    resource_type: string;
    resource_id: string;
    detail_redacted: string;
    result: string;
    ip: string;
  }>;
  m365: { configured: boolean; allowed_domain: string; mode: string };
}

export function ProfilePage() {
  const qc = useQueryClient();

  const profQ = useQuery({
    queryKey: ["my-identity-profile"],
    queryFn: () => apiFetch<ProfileResponse>("/api/identity/me"),
  });

  const outlookQ = useQuery({
    queryKey: ["my-outlook-summary"],
    queryFn: () => apiFetch<OutlookSummaryResponse>("/api/identity/outlook-summary"),
  });

  const [fullName, setFullName] = useState("");
  const [department, setDepartment] = useState("general");
  const [jobTitle, setJobTitle] = useState("");
  const [officeLoc, setOfficeLoc] = useState("");
  const [phone, setPhone] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const p = profQ.data?.profile;
    if (p) {
      setFullName(p.name || "");
      setDepartment(p.department || "general");
      setJobTitle(p.job_title || "");
      setOfficeLoc(p.office_location || "");
      setPhone(p.phone || "");
    }
  }, [profQ.data]);

  async function handleSave(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setNotice("");
    setError("");
    try {
      await apiFetch("/api/identity/me", {
        method: "PATCH",
        body: JSON.stringify({
          name: fullName.trim(),
          department,
          job_title: jobTitle.trim(),
          office_location: officeLoc.trim(),
          phone: phone.trim(),
        }),
      });
      setNotice("Staff profile & department updated and recorded to Security Monitor.");
      await qc.invalidateQueries({ queryKey: ["my-identity-profile"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update profile.");
    } finally {
      setBusy(false);
    }
  }

  const p = profQ.data?.profile;
  const activity = profQ.data?.activity ?? [];
  const m365 = profQ.data?.m365;
  const outlook = outlookQ.data;

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-kicker">Glenmarie Corporate Directory · Auto-Detected Profile & Log</div>
          <h1 className="page-title">Staff Identity & Activity Profile</h1>
          <p className="page-subtitle">
            Verified @glenmarieproperties.com position, office location, Outlook/Teams sync readiness, and your personal
            24-hour system security trail.
          </p>
        </div>
        <span className={m365?.configured ? "badge badge-ok" : "badge badge-info"}>
          {m365?.configured ? "Microsoft Entra ID Linked" : `Domain Auto-Detect Active (@${m365?.allowed_domain ?? "glenmarieproperties.com"})`}
        </span>
      </div>

      {notice && (
        <div className="panel" style={{ marginBottom: "1rem", borderColor: "var(--ok-border)", color: "var(--ok)" }}>
          {notice}
        </div>
      )}
      {error && (
        <div
          className="panel"
          role="alert"
          style={{ marginBottom: "1rem", borderColor: "var(--danger-border)", color: "var(--danger)" }}
        >
          {error}
        </div>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: "1.1rem", marginBottom: "1.1rem" }}>
        <section className="panel" aria-label="Detected Corporate Identity">
          <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.9rem" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "0.55rem" }}>
              <UserCheck size={18} style={{ color: "var(--primary)" }} />
              <h2 style={{ margin: 0, fontSize: "1.08rem" }}>{p?.name ?? "Loading profile..."}</h2>
            </div>
            {p && <span className="badge badge-ok">{p.role === "super_admin" ? "Admin" : p.role.replace(/_/g, " ")}</span>}
          </div>

          <div className="kv-grid" style={{ gap: "1rem 1.75rem" }}>
            <div style={{ minWidth: 0 }}>
              <div className="kv-label">Corporate Email</div>
              <div
                className="kv-val mono"
                style={{ display: "flex", alignItems: "center", gap: "0.35rem", overflowWrap: "anywhere" }}
              >
                <Mail size={13} style={{ color: "var(--primary)", flexShrink: 0 }} />
                <span>{p?.email ?? "..."}</span>
              </div>
            </div>
            <div style={{ minWidth: 0 }}>
              <div className="kv-label">Department</div>
              <div className="kv-val mono" style={{ display: "flex", alignItems: "center", gap: "0.35rem" }}>
                <Building2 size={13} style={{ color: "var(--primary)", flexShrink: 0 }} />
                <span>{p?.department ?? "..."}</span>
              </div>
            </div>
            <div>
              <div className="kv-label">Position / Title</div>
              <div className="kv-val">{p?.job_title || "Not specified"}</div>
            </div>
            <div>
              <div className="kv-label">Office Location</div>
              <div className="kv-val" style={{ display: "flex", alignItems: "center", gap: "0.35rem" }}>
                <MapPin size={13} style={{ color: "var(--primary)" }} />
                {p?.office_location || "Glenmarie HQ"}
              </div>
            </div>
          </div>
        </section>

        <section className="panel" aria-label="Update Directory Details">
          <h2 style={{ margin: "0 0 0.75rem", fontSize: "1rem" }}>Edit Your Staff Profile &amp; Department</h2>
          <form onSubmit={handleSave} style={{ display: "flex", flexDirection: "column", gap: "0.65rem" }}>
            <label className="field" style={{ margin: 0 }}>
              <span className="field-label">Full Name</span>
              <input type="text" value={fullName} onChange={(e) => setFullName(e.target.value)} required minLength={2} />
            </label>
            <label className="field" style={{ margin: 0 }}>
              <span className="field-label">Department</span>
              <select value={department} onChange={(e) => setDepartment(e.target.value)}>
                <option value="general">General</option>
                <option value="management">Management</option>
                <option value="pmo">PMO</option>
                <option value="finance">Finance</option>
                <option value="leasing">Leasing</option>
                <option value="maintenance">Maintenance</option>
                <option value="hr">HR</option>
                <option value="sales">Sales</option>
                <option value="it">IT</option>
                <option value="project">Project</option>
                <option value="front_desk">Front Desk</option>
              </select>
            </label>
            <label className="field" style={{ margin: 0 }}>
              <span className="field-label">Position / Job Title</span>
              <input type="text" value={jobTitle} onChange={(e) => setJobTitle(e.target.value)} />
            </label>
            <label className="field" style={{ margin: 0 }}>
              <span className="field-label">Office Location</span>
              <input type="text" value={officeLoc} onChange={(e) => setOfficeLoc(e.target.value)} />
            </label>
            <label className="field" style={{ margin: 0 }}>
              <span className="field-label">Direct Extension / Phone</span>
              <input type="text" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="e.g. 03-5569 1088" />
            </label>
            <div style={{ display: "flex", justifyContent: "flex-end", marginTop: "0.25rem" }}>
              <button type="submit" className="btn btn-primary" disabled={busy}>
                <Save size={14} /> {busy ? "Saving..." : "Save Directory Card"}
              </button>
            </div>
          </form>
        </section>
      </div>

      <section className="panel" style={{ marginBottom: "1.1rem" }} aria-label="Outlook and Calendar Sync">
        <div className="row-actions" style={{ justifyContent: "space-between", flexWrap: "wrap", gap: "0.75rem", marginBottom: "0.8rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
            <Calendar size={17} style={{ color: "var(--primary)" }} />
            <h2 style={{ margin: 0, fontSize: "1.02rem" }}>Outlook &amp; Teams Calendar Sync</h2>
          </div>
          <div className="row-actions" style={{ gap: "0.45rem" }}>
            <span className={outlook?.mode === "graph_live" ? "badge badge-ok" : "badge badge-info"}>
              {outlook?.mode === "graph_live" ? "Microsoft Graph Live" : "Outlook / Teams .ics Local Sync"}
            </span>
            <Link to="/tasks" className="btn btn-secondary btn-sm">
              Open Task Hub
            </Link>
          </div>
        </div>

        <div className="kpi-grid" style={{ marginBottom: "0.85rem" }}>
          <div className="kpi-card">
            <div className="kpi-label">Inbox Unread</div>
            <div className="kpi-value tabular">
              {outlook?.unread_count !== null && outlook?.unread_count !== undefined ? outlook.unread_count : "Local"}
            </div>
            <div className="kpi-sub">
              {outlook?.mode === "graph_live" ? "Read-only count (zero mail body storage)" : "Sign in with M365 Entra SSO for live unread count"}
            </div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Overdue Tasks</div>
            <div className="kpi-value tabular" style={{ color: (outlook?.overdue_tasks ?? 0) > 0 ? "var(--danger)" : "var(--ok)" }}>
              {outlook?.overdue_tasks ?? 0}
            </div>
            <div className="kpi-sub">Synced from Task Hub calendar radar</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Upcoming Meetings</div>
            <div className="kpi-value tabular">{outlook?.upcoming_meetings ?? 0}</div>
            <div className="kpi-sub">Outlook &amp; Microsoft Teams schedule</div>
          </div>
        </div>

        {(outlook?.calendar_events ?? []).length > 0 ? (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "0.65rem" }}>
            {outlook!.calendar_events.map((ev, idx) => (
              <div
                key={`${ev.subject}-${idx}`}
                style={{
                  padding: "0.7rem 0.8rem",
                  borderRadius: "var(--radius-sm)",
                  border: "1px solid var(--border)",
                  background: "var(--bg-elevated)",
                }}
              >
                <div style={{ fontWeight: 600, fontSize: "0.86rem" }}>{ev.subject}</div>
                <div className="mono tabular" style={{ fontSize: "0.75rem", color: "var(--primary)", marginTop: "0.2rem" }}>
                  {ev.start || "Scheduled"}
                </div>
                <div style={{ fontSize: "0.75rem", color: "var(--muted)", marginTop: "0.18rem" }}>
                  {ev.location || (ev.is_online ? "Microsoft Teams" : "Glenmarie HQ")}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p style={{ margin: 0, fontSize: "0.85rem", color: "var(--muted)" }}>
            No upcoming meetings scheduled. Schedule a meeting or export .ics invites inside Task Hub.
          </p>
        )}
      </section>

      <section className="panel" aria-label="Personal Security & Activity Log">
        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.75rem" }}>
          <ShieldCheck size={17} style={{ color: "var(--primary)" }} />
          <h2 style={{ margin: 0, fontSize: "1.02rem" }}>My Personal Activity & System Monitor Log</h2>
        </div>

        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Time</th>
                <th>Action</th>
                <th>Resource</th>
                <th>Details</th>
                <th>Result</th>
                <th>IP</th>
              </tr>
            </thead>
            <tbody>
              {activity.map((ev) => (
                <tr key={ev.id}>
                  <td className="mono tabular">{new Date(ev.ts * 1000).toLocaleString()}</td>
                  <td className="mono">{ev.action}</td>
                  <td>
                    {ev.resource_type} {ev.resource_id}
                  </td>
                  <td style={{ color: "var(--muted)", fontSize: "0.84rem" }}>{ev.detail_redacted || "ok"}</td>
                  <td>
                    <span className={ev.result === "ok" ? "badge badge-ok" : "badge badge-danger"}>{ev.result}</span>
                  </td>
                  <td className="mono">{ev.ip || "127.0.0.1"}</td>
                </tr>
              ))}
              {activity.length === 0 && (
                <tr>
                  <td colSpan={6} style={{ color: "var(--muted)" }}>
                    No recent activity entries recorded for your account yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
