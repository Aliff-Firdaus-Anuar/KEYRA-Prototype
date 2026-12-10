import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Building2,
  Calendar,
  Camera,
  Mail,
  MapPin,
  Phone,
  Save,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { apiFetch, ApiError } from "../../api/client";
import type { User } from "../../types";
import { useAuth } from "../auth/AuthContext";
import { UserAvatar } from "../../components/UserAvatar";

interface CalendarSummaryResponse {
  summary: { overdue_count: number; upcoming_meetings_count: number };
  tasks: Array<{
    id: number;
    title: string;
    meeting_at?: string;
    meeting_link?: string;
    status: string;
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
}

const DEPARTMENT_LABELS: Record<string, string> = {
  general: "General",
  management: "Management",
  pmo: "PMO",
  leasing: "Leasing",
  maintenance: "Maintenance",
  finance: "Finance",
  hr: "Human Resources",
  sales: "Sales",
  it: "IT",
  project: "Project",
  front_desk: "Front Desk",
};

const ROLE_LABELS: Record<string, string> = {
  super_admin: "Super Admin",
  pmo_manager: "PMO Manager",
  leasing_officer: "Leasing Officer",
  maintenance_tech: "Maintenance Tech",
  finance_officer: "Finance Officer",
  front_desk: "Front Desk",
};

const AVATAR_TYPES = ["image/jpeg", "image/png", "image/webp"];
const MAX_AVATAR_MB = 4;
const OFFICE_LOCATIONS = [
  "Wisma DRB-Hicom - Level 1",
  "Wisma DRB-Hicom - Level 2",
  "Wisma DRB-Hicom - Level 3",
  "Wisma DRB-Hicom - Level 4",
  "Wisma DRB-Hicom - Level 5",
  "Wisma DRB-Hicom - Level 6",
];

function departmentLabel(value?: string | null): string {
  return DEPARTMENT_LABELS[value || ""] || "Not set";
}

function roleLabel(value?: string | null): string {
  return ROLE_LABELS[value || ""] || (value ? value.replace(/_/g, " ") : "Staff");
}

function formatDate(value?: number | null): string {
  if (!value) return "Not recorded";
  return new Date(value * 1000).toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export function ProfilePage() {
  const qc = useQueryClient();
  const { user, refreshMe } = useAuth();
  const isSuperAdmin = user?.role === "super_admin";

  const profQ = useQuery({
    queryKey: ["my-identity-profile"],
    queryFn: () => apiFetch<ProfileResponse>("/api/identity/me"),
  });

  const calendarQ = useQuery({
    queryKey: ["my-calendar-summary"],
    queryFn: () => apiFetch<CalendarSummaryResponse>("/api/tasks"),
  });

  const [fullName, setFullName] = useState("");
  const [department, setDepartment] = useState("general");
  const [jobTitle, setJobTitle] = useState("");
  const [officeLoc, setOfficeLoc] = useState("");
  const [phone, setPhone] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const [avatarBusy, setAvatarBusy] = useState(false);
  const [avatarError, setAvatarError] = useState("");
  const fileInputRef = useRef<HTMLInputElement>(null);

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

  const p = profQ.data?.profile;
  const activity = profQ.data?.activity ?? [];
  const calendar = calendarQ.data;
  const upcomingMeetings = (calendar?.tasks ?? []).filter((t) => t.meeting_at && t.status !== "done");

  const completion = p
    ? [p.name, p.department, p.job_title, p.office_location, p.phone, p.avatar_updated_at].filter(Boolean).length
    : 0;
  const completionPct = Math.round((completion / 6) * 100);
  const nextMissing = !p?.avatar_updated_at
    ? "Add a profile photo"
    : !p?.job_title
      ? "Add your job title"
      : !p?.phone
        ? "Add your office extension"
        : !p?.office_location
          ? "Add your office location"
          : "Complete your department details";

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
      setNotice("Profile updated. Your department and contact details are now current.");
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["my-identity-profile"] }),
        refreshMe(),
      ]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update profile.");
    } finally {
      setBusy(false);
    }
  }

  async function handleAvatarFile(file?: File) {
    if (!file) return;
    setAvatarError("");
    setNotice("");

    const typeLooksValid = AVATAR_TYPES.includes(file.type) || /\.(jpe?g|png|webp)$/i.test(file.name);
    if (!typeLooksValid) {
      setAvatarError("Use a JPEG, PNG or WebP image.");
      return;
    }
    if (file.size > MAX_AVATAR_MB * 1024 * 1024) {
      setAvatarError(`That image is larger than ${MAX_AVATAR_MB} MB. Please choose a smaller one.`);
      return;
    }

    setAvatarBusy(true);
    try {
      const form = new FormData();
      form.append("file", file);
      await apiFetch("/api/identity/me/avatar", { method: "POST", body: form });
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["my-identity-profile"] }),
        refreshMe(),
      ]);
      setNotice("Profile photo updated.");
    } catch (err) {
      setAvatarError(err instanceof ApiError ? err.message : "Could not upload that photo.");
    } finally {
      setAvatarBusy(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  async function handleRemoveAvatar() {
    if (!window.confirm("Remove your profile photo and go back to initials?")) return;
    setAvatarBusy(true);
    setAvatarError("");
    setNotice("");
    try {
      await apiFetch("/api/identity/me/avatar", { method: "DELETE" });
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["my-identity-profile"] }),
        refreshMe(),
      ]);
      setNotice("Profile photo removed.");
    } catch (err) {
      setAvatarError(err instanceof ApiError ? err.message : "Could not remove that photo.");
    } finally {
      setAvatarBusy(false);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-kicker">Your account</div>
          <h1 className="page-title">Profile</h1>
          <p className="page-subtitle">
            Your photo, department and contact details — plus the activity recorded on your PAC account.
          </p>
        </div>
        <span className="badge badge-info">PAC directory · @glenmarieproperties.com · local account</span>
      </div>

      {notice && <div className="alert-banner alert-ok" style={{ marginBottom: "1rem" }}>{notice}</div>}
      {error && <div className="alert-banner" role="alert" style={{ marginBottom: "1rem" }}>{error}</div>}

      <section className="panel profile-hero" aria-label="Profile summary">
        <div className="profile-photo-block">
          <UserAvatar
            userId={p?.id}
            name={p?.name}
            avatarUpdatedAt={p?.avatar_updated_at}
            size={112}
          />
          {isSuperAdmin && (
            <>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => fileInputRef.current?.click()}
                disabled={avatarBusy}
              >
                <Camera size={13} /> {avatarBusy ? "Uploading..." : p?.avatar_updated_at ? "Change photo" : "Add photo"}
              </button>
              {p?.avatar_updated_at && (
                <button
                  type="button"
                  className="btn btn-ghost btn-sm profile-photo-remove"
                  onClick={() => void handleRemoveAvatar()}
                  disabled={avatarBusy}
                >
                  <Trash2 size={12} /> Remove
                </button>
              )}
              <input
                ref={fileInputRef}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                hidden
                onChange={(e) => void handleAvatarFile(e.target.files?.[0])}
              />
            </>
          )}
          <p className="profile-photo-hint">
            {isSuperAdmin
              ? "Use a clear, professional photo · JPEG, PNG or WebP · 4 MB max"
              : "Photo changes are managed by the Super Admin."}
          </p>
          {avatarError && <p className="profile-photo-error" role="alert">{avatarError}</p>}
        </div>

        <div className="profile-summary">
          <div className="profile-heading">
            <h2>{p?.name ?? "Loading profile..."}</h2>
            {p && <span className="badge badge-ok">{roleLabel(p.role)}</span>}
            {p && <span className="badge badge-muted">{p.status}</span>}
          </div>
          <div className="profile-meta">
            <Mail size={14} />
            <span className="mono">{p?.email ?? "..."}</span>
          </div>
          <div className="profile-meta">
            <Building2 size={14} />
            <span>
              {departmentLabel(p?.department)} · {p?.job_title || "Job title not set"}
            </span>
          </div>
          <div className="profile-meta">
            <MapPin size={14} />
            <span>{p?.office_location || "Office location not set"}</span>
          </div>
          <div className="profile-meta">
            <Phone size={14} />
            <span>{p?.phone || "Extension not set"}</span>
          </div>
        </div>

        <div className="profile-completion">
          <div className="profile-completion-head">
            <span>Profile completeness</span>
            <strong>{completion}/6</strong>
          </div>
          <div
            className="profile-meter"
            role="progressbar"
            aria-label="Profile completeness"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={completionPct}
          >
            <span style={{ width: `${completionPct}%` }} />
          </div>
          <p>
            {completion === 6
              ? "Everything is complete. Colleagues can see who you are and how to reach you."
              : `${nextMissing} so colleagues can reach the right person.`}
          </p>
        </div>
      </section>

      <div className="profile-grid">
        <section className="panel" aria-label="Edit profile">
          <div className="profile-section-head">
            <h2>Edit profile</h2>
            <p>Keep your department and contact details current so approvals and alerts reach you.</p>
          </div>
          <form onSubmit={handleSave} className="profile-form">
            <label className="field" style={{ margin: 0 }}>
              <span className="field-label">Full name</span>
              <input type="text" value={fullName} onChange={(e) => setFullName(e.target.value)} required minLength={2} />
            </label>
            <label className="field" style={{ margin: 0 }}>
              <span className="field-label">Department</span>
              <select value={department} onChange={(e) => setDepartment(e.target.value)}>
                {Object.entries(DEPARTMENT_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>{label}</option>
                ))}
              </select>
            </label>
            <label className="field" style={{ margin: 0 }}>
              <span className="field-label">Job title</span>
              <input type="text" value={jobTitle} onChange={(e) => setJobTitle(e.target.value)} placeholder="e.g. Senior Leasing Executive" />
            </label>
            <label className="field" style={{ margin: 0 }}>
              <span className="field-label">Office location</span>
              <select value={officeLoc} onChange={(e) => setOfficeLoc(e.target.value)}>
                <option value="">Select your floor</option>
                {officeLoc && !OFFICE_LOCATIONS.includes(officeLoc) && (
                  <option value={officeLoc}>{officeLoc} (current)</option>
                )}
                {OFFICE_LOCATIONS.map((loc) => (
                  <option key={loc} value={loc}>{loc}</option>
                ))}
              </select>
            </label>
            <label className="field" style={{ margin: 0 }}>
              <span className="field-label">Direct extension / phone</span>
              <input type="text" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="e.g. 03-5569 1088" />
            </label>
            <div className="profile-form-actions">
              <span className="profile-form-hint">Changes are recorded in your security log.</span>
              <button type="submit" className="btn btn-primary" disabled={busy}>
                <Save size={14} /> {busy ? "Saving..." : "Save changes"}
              </button>
            </div>
          </form>
        </section>

        <section className="panel profile-account" aria-label="Account details">
          <div className="profile-section-head">
            <h2>Account</h2>
            <p>Directory identity and sign-in information.</p>
          </div>
          <dl className="profile-facts">
            <div><dt>Email</dt><dd className="mono">{p?.email ?? "..."}</dd></div>
            <div><dt>Role</dt><dd>{p ? roleLabel(p.role) : "..."}</dd></div>
            <div><dt>Department</dt><dd>{departmentLabel(p?.department)}</dd></div>
            <div><dt>Member since</dt><dd>{formatDate(p?.created_at)}</dd></div>
            <div><dt>Last sign-in</dt><dd>{formatDate(p?.last_login)}</dd></div>
            <div>
              <dt>Sign-in method</dt>
              <dd><span className="badge badge-info">Local PAC password</span></dd>
            </div>
          </dl>
          <div className="profile-security-note">
            <ShieldCheck size={16} />
            <p>Your profile changes appear in the activity log below. Passwords are never displayed here.</p>
          </div>
        </section>
      </div>

      <section className="panel profile-section" aria-label="Calendar and Task Radar">
        <div className="profile-section-head profile-section-head--row">
          <div>
            <h2>Calendar &amp; task radar</h2>
            <p>Local Task Hub schedule only. Export a generic .ics file from any task to add it to a calendar app.</p>
          </div>
          <div className="row-actions" style={{ gap: "0.45rem" }}>
            <span className="badge badge-info">Local .ics ready</span>
            <Link to="/tasks" className="btn btn-secondary btn-sm">Open Task Hub</Link>
          </div>
        </div>

        <div
          className="kpi-grid"
          style={{ gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", marginBottom: "0.85rem" }}
        >
          <div className="kpi-card">
            <div className="kpi-label">Overdue tasks</div>
            <div className="kpi-value tabular" style={{ color: (calendar?.summary.overdue_count ?? 0) > 0 ? "var(--danger)" : "var(--ok)" }}>
              {calendar?.summary.overdue_count ?? 0}
            </div>
            <div className="kpi-sub">From the local Task Hub</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Upcoming meetings</div>
            <div className="kpi-value tabular">{calendar?.summary.upcoming_meetings_count ?? 0}</div>
            <div className="kpi-sub">Scheduled in the local Task Hub</div>
          </div>
        </div>

        {upcomingMeetings.length > 0 ? (
          <div className="profile-events">
            {upcomingMeetings.map((ev) => (
              <div key={ev.id} className="profile-event">
                <div className="profile-event-subject">{ev.title}</div>
                <div className="mono tabular profile-event-time">{ev.meeting_at || "Scheduled"}</div>
                <div className="profile-event-location">{ev.meeting_link || "PAC HQ"}</div>
              </div>
            ))}
          </div>
        ) : (
          <p className="profile-empty">No upcoming meetings. Schedule one or export an .ics invite in Task Hub.</p>
        )}
      </section>

      <section className="panel profile-section" aria-label="Personal activity log">
        <div className="profile-section-head profile-section-head--row">
          <div>
            <h2>My activity</h2>
            <p>The last 30 actions recorded against your account.</p>
          </div>
          <span className="badge badge-muted"><Calendar size={12} /> 30-day view</span>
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
                  <td className="mono">{ev.action.replace(/_/g, " ")}</td>
                  <td>{ev.resource_type} {ev.resource_id}</td>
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
