import { useEffect, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Mail, MapPin, Save, ShieldCheck, UserCheck } from "lucide-react";
import { apiFetch, ApiError } from "../../api/client";
import type { User } from "../../types";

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

  const [jobTitle, setJobTitle] = useState("");
  const [officeLoc, setOfficeLoc] = useState("");
  const [phone, setPhone] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const p = profQ.data?.profile;
    if (p) {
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
          job_title: jobTitle.trim(),
          office_location: officeLoc.trim(),
          phone: phone.trim(),
        }),
      });
      setNotice("Staff directory card updated and recorded to Security Monitor.");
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
            {p && <span className="badge badge-ok">{p.role}</span>}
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
          <h2 style={{ margin: "0 0 0.75rem", fontSize: "1rem" }}>Update Office & Contact Details</h2>
          <form onSubmit={handleSave} style={{ display: "flex", flexDirection: "column", gap: "0.65rem" }}>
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
