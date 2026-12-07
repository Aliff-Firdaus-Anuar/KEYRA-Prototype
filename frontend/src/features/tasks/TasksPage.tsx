import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Calendar, CheckCircle2, Clock, Plus, Trash2 } from "lucide-react";
import { apiFetch, ApiError } from "../../api/client";

interface TaskItem {
  id: number;
  title: string;
  description: string;
  category: string;
  priority: "high" | "normal" | "low";
  status: "backlog" | "todo" | "in_progress" | "review" | "done";
  due_date: string;
  unit_code: string;
  meeting_at: string;
  meeting_link: string;
  outlook_sync_state: string;
  is_overdue: boolean;
  has_meeting: boolean;
}

interface TasksResponse {
  tasks: TaskItem[];
  summary: {
    total: number;
    overdue_count: number;
    upcoming_meetings_count: number;
    m365: { configured: boolean; allowed_domain: string; mode: string };
  };
}

const STATUS_COLUMNS: Array<{ key: TaskItem["status"]; label: string }> = [
  { key: "backlog", label: "Backlog" },
  { key: "todo", label: "To Do" },
  { key: "in_progress", label: "In Progress" },
  { key: "review", label: "Review" },
  { key: "done", label: "Done" },
];

export function TasksPage() {
  const qc = useQueryClient();

  const [quickTitle, setQuickTitle] = useState("");
  const [meetingAt, setMeetingAt] = useState("");
  const [meetingLink, setMeetingLink] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const tasksQ = useQuery({
    queryKey: ["tasks-hub", statusFilter],
    queryFn: () => {
      const qs = statusFilter ? `?status=${encodeURIComponent(statusFilter)}` : "";
      return apiFetch<TasksResponse>(`/api/tasks${qs}`);
    },
  });

  async function createTask(e: FormEvent) {
    e.preventDefault();
    if (!quickTitle.trim()) return;
    setBusy(true);
    setError("");
    try {
      await apiFetch("/api/tasks", {
        method: "POST",
        body: JSON.stringify({
          title: quickTitle.trim(),
          meeting_at: meetingAt.trim(),
          meeting_link: meetingLink.trim(),
        }),
      });
      setQuickTitle("");
      setMeetingAt("");
      setMeetingLink("");
      await qc.invalidateQueries({ queryKey: ["tasks-hub"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to add task.");
    } finally {
      setBusy(false);
    }
  }

  async function moveTask(id: number, nextStatus: TaskItem["status"]) {
    setError("");
    try {
      await apiFetch(`/api/tasks/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus }),
      });
      await qc.invalidateQueries({ queryKey: ["tasks-hub"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Update failed.");
    }
  }

  async function removeTask(id: number) {
    setError("");
    try {
      await apiFetch(`/api/tasks/${id}`, { method: "DELETE" });
      await qc.invalidateQueries({ queryKey: ["tasks-hub"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Delete failed.");
    }
  }

  const data = tasksQ.data;
  const sum = data?.summary;
  const tasks = data?.tasks ?? [];

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-kicker">Shortcut NLP · Overdue Radar & Outlook / Teams Invite Export</div>
          <h1 className="page-title">Task Hub & Meeting Scheduler</h1>
          <p className="page-subtitle">
            Quick-add with inline shortcuts (#category !high @tomorrow unit:A-08-01), track overdue reminders, and
            export one-click .ics invites for Microsoft Outlook & Teams.
          </p>
        </div>

        <span className={sum?.m365.configured ? "badge badge-ok" : "badge badge-info"}>
          {sum?.m365.configured
            ? `Entra Live (${sum.m365.allowed_domain})`
            : `Outlook / Teams .ics Ready (${sum?.m365.allowed_domain ?? "glenmarieproperties.com"})`}
        </span>
      </div>

      {error && (
        <div
          className="panel"
          role="alert"
          style={{ marginBottom: "1rem", borderColor: "var(--danger-border)", color: "var(--danger)" }}
        >
          {error}
        </div>
      )}

      <div className="kpi-grid" style={{ marginBottom: "1.1rem" }}>
        <div className="kpi-card">
          <div className="kpi-label">Active Tasks</div>
          <div className="kpi-value tabular">{sum?.total ?? 0}</div>
          <div className="kpi-sub">Across Backlog to Done</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Overdue Reminders</div>
          <div className="kpi-value tabular" style={{ color: (sum?.overdue_count ?? 0) > 0 ? "var(--danger)" : "var(--ok)" }}>
            {sum?.overdue_count ?? 0}
          </div>
          <div className="kpi-sub">Flagged automatically past due date</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Scheduled Meetings</div>
          <div className="kpi-value tabular">{sum?.upcoming_meetings_count ?? 0}</div>
          <div className="kpi-sub">Ready for Outlook & Teams (.ics)</div>
        </div>
      </div>

      <section className="panel" style={{ marginBottom: "1.1rem" }} aria-label="Quick Add Task or Meeting">
        <h2 style={{ margin: "0 0 0.65rem", fontSize: "1rem" }}>Quick Add with Smart Shortcuts</h2>
        <form
          onSubmit={createTask}
          style={{
            display: "grid",
            gridTemplateColumns: "minmax(240px, 1.8fr) minmax(170px, 0.8fr) minmax(180px, 1fr) auto",
            gap: "0.6rem",
            alignItems: "end",
          }}
        >
          <label className="field" style={{ margin: 0 }}>
            <span className="field-label">Task or Meeting (#finance #maintenance !high @today unit:A-08-01)</span>
            <input
              type="text"
              value={quickTitle}
              onChange={(e) => setQuickTitle(e.target.value)}
              placeholder="e.g. Tenant renewal call #leasing !high @tomorrow unit:A-08-01"
              required
            />
          </label>

          <label className="field" style={{ margin: 0 }}>
            <span className="field-label">Meeting Date & Time (Optional)</span>
            <input type="datetime-local" value={meetingAt} onChange={(e) => setMeetingAt(e.target.value)} />
          </label>

          <label className="field" style={{ margin: 0 }}>
            <span className="field-label">Teams / Location Link</span>
            <input
              type="text"
              value={meetingLink}
              onChange={(e) => setMeetingLink(e.target.value)}
              placeholder="Teams URL or Room 14A"
            />
          </label>

          <button type="submit" className="btn btn-primary" disabled={busy}>
            <Plus size={15} /> Add Task
          </button>
        </form>
      </section>

      <section className="panel" aria-label="Task Board List">
        <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.85rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.45rem" }}>
            <CheckCircle2 size={17} style={{ color: "var(--primary)" }} />
            <h2 style={{ margin: 0, fontSize: "1rem" }}>Task & Meeting Queue</h2>
          </div>

          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem" }}>
            <button
              type="button"
              className={!statusFilter ? "btn btn-primary" : "btn btn-ghost"}
              style={{ padding: "0.3rem 0.65rem", fontSize: "0.78rem" }}
              onClick={() => setStatusFilter("")}
            >
              All
            </button>
            {STATUS_COLUMNS.map((c) => (
              <button
                key={c.key}
                type="button"
                className={statusFilter === c.key ? "btn btn-primary" : "btn btn-ghost"}
                style={{ padding: "0.3rem 0.65rem", fontSize: "0.78rem" }}
                onClick={() => setStatusFilter(c.key)}
              >
                {c.label}
              </button>
            ))}
          </div>
        </div>

        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Task</th>
                <th>Category</th>
                <th>Priority</th>
                <th>Due / Meeting</th>
                <th>Stage</th>
                <th>Calendar & Actions</th>
              </tr>
            </thead>
            <tbody>
              {tasks.map((t) => (
                <tr key={t.id}>
                  <td>
                    <div style={{ fontWeight: 600 }}>{t.title}</div>
                    {t.unit_code && (
                      <span className="badge badge-info mono" style={{ marginTop: "0.2rem" }}>
                        unit:{t.unit_code}
                      </span>
                    )}
                  </td>
                  <td className="mono">{t.category}</td>
                  <td>
                    <span className={t.priority === "high" ? "badge badge-danger" : t.priority === "low" ? "badge badge-info" : "badge badge-warn"}>
                      {t.priority}
                    </span>
                  </td>
                  <td className="mono tabular">
                    {t.is_overdue && (
                      <span className="badge badge-danger" style={{ marginRight: "0.35rem" }}>
                        <Clock size={11} /> Overdue
                      </span>
                    )}
                    {t.meeting_at || t.due_date || "No due date"}
                  </td>
                  <td>
                    <select
                      aria-label={`Stage for ${t.title}`}
                      value={t.status}
                      onChange={(e) => moveTask(t.id, e.target.value as TaskItem["status"])}
                    >
                      {STATUS_COLUMNS.map((c) => (
                        <option key={c.key} value={c.key}>
                          {c.label}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td>
                    <div className="row-actions">
                      <a
                        className="btn btn-secondary btn-sm"
                        href={`/api/tasks/${t.id}/invite.ics`}
                        download
                        title="Download Outlook / Microsoft Teams calendar invite"
                      >
                        <Calendar size={13} /> Outlook / Teams (.ics)
                      </a>
                      <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        aria-label={`Delete ${t.title}`}
                        onClick={() => removeTask(t.id)}
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
              {tasks.length === 0 && (
                <tr>
                  <td colSpan={6} style={{ color: "var(--muted)" }}>
                    No tasks in this view. Use the shortcut bar above to create one.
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
