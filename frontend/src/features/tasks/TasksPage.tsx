import { useMemo, useState, type DragEvent, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Calendar, CheckCircle2, ChevronLeft, ChevronRight, Clock, Columns3, List, Plus, Radio, Trash2 } from "lucide-react";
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
  days_remaining?: number | null;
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

type ViewMode = "kanban" | "week" | "list";

const STATUS_COLUMNS: Array<{ key: TaskItem["status"]; label: string }> = [
  { key: "backlog", label: "Backlog" },
  { key: "todo", label: "To Do" },
  { key: "in_progress", label: "In Progress" },
  { key: "review", label: "Review" },
  { key: "done", label: "Done" },
];

function priorityBadgeClass(prio: TaskItem["priority"]): string {
  if (prio === "high") return "badge badge-danger";
  if (prio === "low") return "badge badge-info";
  return "badge badge-warn";
}

function formatDueBadge(t: TaskItem): { text: string; cls: string } | null {
  if (t.status === "done" || !t.due_date) return null;
  if (typeof t.days_remaining === "number") {
    if (t.days_remaining < 0) {
      return { text: `Overdue ${Math.abs(t.days_remaining)}d`, cls: "badge badge-danger" };
    }
    if (t.days_remaining === 0) {
      return { text: "Due today", cls: "badge badge-warn" };
    }
    return { text: `In ${t.days_remaining}d`, cls: "badge badge-info" };
  }
  return t.is_overdue ? { text: "Overdue", cls: "badge badge-danger" } : null;
}

function getMondayOfWeek(offsetWeeks: number): Date {
  const now = new Date();
  const day = now.getDay();
  const diffToMon = (day === 0 ? -6 : 1 - day) + offsetWeeks * 7;
  const mon = new Date(now.getFullYear(), now.getMonth(), now.getDate() + diffToMon);
  return mon;
}

function toIsoDate(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export function TasksPage() {
  const qc = useQueryClient();

  const [viewMode, setViewMode] = useState<ViewMode>("kanban");
  const [weekOffset, setWeekOffset] = useState(0);
  const [quickTitle, setQuickTitle] = useState("");
  const [meetingAt, setMeetingAt] = useState("");
  const [meetingLink, setMeetingLink] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [dragTaskId, setDragTaskId] = useState<number | null>(null);
  const [dropCol, setDropCol] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const effectiveFilter = viewMode === "list" ? statusFilter : "";
  const queryKey = ["tasks-hub", effectiveFilter] as const;

  const tasksQ = useQuery({
    queryKey,
    queryFn: () => {
      const qs = effectiveFilter ? `?status=${encodeURIComponent(effectiveFilter)}` : "";
      return apiFetch<TasksResponse>(`/api/tasks${qs}`);
    },
  });

  const weekDays = useMemo(() => {
    const monday = getMondayOfWeek(weekOffset);
    const todayIso = toIsoDate(new Date());
    return Array.from({ length: 7 }, (_, i) => {
      const d = new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() + i);
      const iso = toIsoDate(d);
      return {
        iso,
        label: d.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" }),
        isToday: iso === todayIso,
      };
    });
  }, [weekOffset]);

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

  async function patchTaskOptimistic(id: number, patch: Partial<Pick<TaskItem, "status" | "due_date">>) {
    setError("");
    const previous = qc.getQueryData<TasksResponse>(queryKey);
    const todayIso = toIsoDate(new Date());

    qc.setQueryData<TasksResponse>(queryKey, (cur) => {
      if (!cur) return cur;
      return {
        ...cur,
        tasks: cur.tasks.map((item) => {
          if (item.id !== id) return item;
          const nextDue = patch.due_date !== undefined ? patch.due_date : item.due_date;
          const nextStatus = patch.status !== undefined ? patch.status : item.status;
          let daysRemaining = item.days_remaining ?? null;
          if (patch.due_date !== undefined && nextDue) {
            const ms = Date.parse(nextDue) - Date.parse(todayIso);
            daysRemaining = Math.round(ms / 86_400_000);
          }
          const isOverdue = Boolean(daysRemaining !== null && daysRemaining < 0 && nextStatus !== "done");
          return { ...item, ...patch, is_overdue: isOverdue, days_remaining: daysRemaining };
        }),
      };
    });

    try {
      await apiFetch(`/api/tasks/${id}`, {
        method: "PATCH",
        body: JSON.stringify(patch),
      });
      await qc.invalidateQueries({ queryKey: ["tasks-hub"] });
    } catch (err) {
      if (previous) qc.setQueryData(queryKey, previous);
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

  function handleDragStart(e: DragEvent<HTMLElement>, id: number) {
    setDragTaskId(id);
    e.dataTransfer.setData("text/plain", String(id));
    e.dataTransfer.effectAllowed = "move";
  }

  function resolveDraggedId(e: DragEvent<HTMLElement>): number | null {
    const raw = Number(e.dataTransfer.getData("text/plain"));
    if (Number.isFinite(raw) && raw > 0) return raw;
    return dragTaskId;
  }

  function handleColumnDrop(e: DragEvent<HTMLElement>, nextStatus: TaskItem["status"]) {
    e.preventDefault();
    setDropCol(null);
    const id = resolveDraggedId(e);
    setDragTaskId(null);
    if (!id) return;
    const current = tasks.find((t) => t.id === id);
    if (!current || current.status === nextStatus) return;
    void patchTaskOptimistic(id, { status: nextStatus });
  }

  function handleDayDrop(e: DragEvent<HTMLElement>, isoDay: string) {
    e.preventDefault();
    setDropCol(null);
    const id = resolveDraggedId(e);
    setDragTaskId(null);
    if (!id) return;
    const current = tasks.find((t) => t.id === id);
    if (!current || current.due_date === isoDay) return;
    void patchTaskOptimistic(id, { due_date: isoDay });
  }

  const data = tasksQ.data;
  const sum = data?.summary;
  const tasks = data?.tasks ?? [];

  const unscheduledTasks = useMemo(() => {
    const daySet = new Set(weekDays.map((d) => d.iso));
    return tasks.filter((t) => {
      const targetDay = (t.meeting_at ? t.meeting_at.slice(0, 10) : t.due_date) || "";
      return !daySet.has(targetDay);
    });
  }, [tasks, weekDays]);

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-kicker">Shortcut NLP · Kanban Board, Week Calendar & Live SSE Sync</div>
          <h1 className="page-title">Task Hub & Meeting Scheduler</h1>
          <p className="page-subtitle">
            Quick-add with inline shortcuts (#category !high @tomorrow unit:A-08-01), drag cards across Kanban
            stages or Week Calendar days, and export one-click .ics invites for Microsoft Outlook & Teams.
          </p>
        </div>

        <div className="row-actions" style={{ flexWrap: "wrap", gap: "0.45rem" }}>
          <span className="badge badge-ok" title="Server-Sent Events cross-tab sync active">
            <Radio size={12} /> Live SSE Sync
          </span>
          <span className={sum?.m365.configured ? "badge badge-ok" : "badge badge-info"}>
            {sum?.m365.configured
              ? `Entra Live (${sum.m365.allowed_domain})`
              : `Outlook / Teams .ics Ready (${sum?.m365.allowed_domain ?? "glenmarieproperties.com"})`}
          </span>
        </div>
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
          <div className="kpi-sub">Calendar-day overdue detection</div>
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

      <section className="panel" aria-label="Task Workspace Views">
        <div className="row-actions" style={{ justifyContent: "space-between", flexWrap: "wrap", gap: "0.75rem", marginBottom: "0.95rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.45rem" }}>
            <CheckCircle2 size={17} style={{ color: "var(--primary)" }} />
            <h2 style={{ margin: 0, fontSize: "1rem" }}>Task & Meeting Workspace</h2>
          </div>

          <div className="segmented" role="group" aria-label="Task View Mode" style={{ maxWidth: "24rem" }}>
            <button type="button" aria-pressed={viewMode === "kanban"} onClick={() => setViewMode("kanban")}>
              <Columns3 size={13} style={{ marginRight: "0.3rem", verticalAlign: "middle" }} />
              Kanban Board
            </button>
            <button type="button" aria-pressed={viewMode === "week"} onClick={() => setViewMode("week")}>
              <Calendar size={13} style={{ marginRight: "0.3rem", verticalAlign: "middle" }} />
              Week Calendar
            </button>
            <button type="button" aria-pressed={viewMode === "list"} onClick={() => setViewMode("list")}>
              <List size={13} style={{ marginRight: "0.3rem", verticalAlign: "middle" }} />
              List Triage
            </button>
          </div>
        </div>

        {viewMode === "kanban" && (
          <div className="task-kanban-grid" role="region" aria-label="Kanban Board">
            {STATUS_COLUMNS.map((col) => {
              const colTasks = tasks.filter((t) => t.status === col.key);
              const isDrop = dropCol === col.key;
              return (
                <div
                  key={col.key}
                  className={`task-kanban-col ${isDrop ? "is-drop-target" : ""}`}
                  onDragOver={(e) => {
                    e.preventDefault();
                    if (dropCol !== col.key) setDropCol(col.key);
                  }}
                  onDragLeave={() => {
                    if (dropCol === col.key) setDropCol(null);
                  }}
                  onDrop={(e) => handleColumnDrop(e, col.key)}
                >
                  <div className="kanban-col-head">
                    <span>{col.label}</span>
                    <span className="badge badge-info tabular">{colTasks.length}</span>
                  </div>

                  {colTasks.map((t) => {
                    const dueBadge = formatDueBadge(t);
                    return (
                      <article
                        key={t.id}
                        draggable
                        onDragStart={(e) => handleDragStart(e, t.id)}
                        onDragEnd={() => {
                          setDragTaskId(null);
                          setDropCol(null);
                        }}
                        className={`task-card ${dragTaskId === t.id ? "is-dragging" : ""}`}
                      >
                        <div className="row-actions" style={{ justifyContent: "space-between", gap: "0.35rem" }}>
                          <span className={priorityBadgeClass(t.priority)}>{t.priority}</span>
                          <span className="mono" style={{ fontSize: "0.72rem", color: "var(--muted)" }}>
                            #{t.category}
                          </span>
                        </div>

                        <div style={{ fontWeight: 600, fontSize: "0.86rem", lineHeight: 1.38 }}>{t.title}</div>

                        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.3rem" }}>
                          {t.unit_code && <span className="badge badge-info mono">unit:{t.unit_code}</span>}
                          {dueBadge && (
                            <span className={dueBadge.cls}>
                              <Clock size={10} /> {dueBadge.text}
                            </span>
                          )}
                        </div>

                        {(t.meeting_at || t.due_date) && (
                          <div className="mono tabular" style={{ fontSize: "0.73rem", color: "var(--muted)" }}>
                            {t.meeting_at || t.due_date}
                          </div>
                        )}

                        <select
                          aria-label={`Stage for ${t.title}`}
                          value={t.status}
                          onChange={(e) => void patchTaskOptimistic(t.id, { status: e.target.value as TaskItem["status"] })}
                          style={{ fontSize: "0.76rem", padding: "0.28rem 0.45rem" }}
                        >
                          {STATUS_COLUMNS.map((c) => (
                            <option key={c.key} value={c.key}>
                              {c.label}
                            </option>
                          ))}
                        </select>

                        <div className="row-actions" style={{ justifyContent: "space-between" }}>
                          <a
                            className="btn btn-secondary btn-sm"
                            href={`/api/tasks/${t.id}/invite.ics`}
                            download
                            title="Download Outlook / Microsoft Teams calendar invite"
                          >
                            <Calendar size={12} /> .ics
                          </a>
                          <button
                            type="button"
                            className="btn btn-ghost btn-sm"
                            aria-label={`Delete ${t.title}`}
                            onClick={() => removeTask(t.id)}
                          >
                            <Trash2 size={12} />
                          </button>
                        </div>
                      </article>
                    );
                  })}

                  {colTasks.length === 0 && (
                    <div style={{ fontSize: "0.78rem", color: "var(--muted)", padding: "0.4rem 0.2rem" }}>
                      Drop task here
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}

        {viewMode === "week" && (
          <div>
            <div className="row-actions" style={{ justifyContent: "space-between", flexWrap: "wrap", gap: "0.5rem", marginBottom: "0.75rem" }}>
              <span className="kpi-sub">
                Drag any card onto a day column to reschedule its due date automatically.
              </span>
              <div className="row-actions" style={{ gap: "0.35rem" }}>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => setWeekOffset((w) => w - 1)}>
                  <ChevronLeft size={13} /> Prev
                </button>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => setWeekOffset(0)}>
                  This Week
                </button>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => setWeekOffset((w) => w + 1)}>
                  Next <ChevronRight size={13} />
                </button>
              </div>
            </div>

            <div className="week-cal-grid" role="region" aria-label="Week Calendar">
              {weekDays.map((day) => {
                const dayTasks = tasks.filter((t) => {
                  const target = (t.meeting_at ? t.meeting_at.slice(0, 10) : t.due_date) || "";
                  return target === day.iso;
                });
                const isDrop = dropCol === day.iso;
                return (
                  <div
                    key={day.iso}
                    className={`week-day-col ${day.isToday ? "is-today" : ""} ${isDrop ? "is-drop-target" : ""}`}
                    onDragOver={(e) => {
                      e.preventDefault();
                      if (dropCol !== day.iso) setDropCol(day.iso);
                    }}
                    onDragLeave={() => {
                      if (dropCol === day.iso) setDropCol(null);
                    }}
                    onDrop={(e) => handleDayDrop(e, day.iso)}
                  >
                    <div className="kanban-col-head">
                      <span>{day.label}</span>
                      {day.isToday && <span className="badge badge-ok">Today</span>}
                    </div>

                    {dayTasks.map((t) => (
                      <article
                        key={t.id}
                        draggable
                        onDragStart={(e) => handleDragStart(e, t.id)}
                        onDragEnd={() => {
                          setDragTaskId(null);
                          setDropCol(null);
                        }}
                        className={`task-card ${dragTaskId === t.id ? "is-dragging" : ""}`}
                      >
                        <div style={{ fontWeight: 600, fontSize: "0.82rem" }}>{t.title}</div>
                        <div className="row-actions" style={{ justifyContent: "space-between" }}>
                          <span className={priorityBadgeClass(t.priority)}>{t.priority}</span>
                          <a className="btn btn-ghost btn-sm" href={`/api/tasks/${t.id}/invite.ics`} download>
                            <Calendar size={11} />
                          </a>
                        </div>
                      </article>
                    ))}
                  </div>
                );
              })}
            </div>

            {unscheduledTasks.length > 0 && (
              <div style={{ marginTop: "0.9rem", paddingTop: "0.75rem", borderTop: "1px solid var(--border)" }}>
                <div className="kpi-label" style={{ marginBottom: "0.5rem" }}>
                  Outside This Week / Unscheduled ({unscheduledTasks.length})
                </div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.55rem" }}>
                  {unscheduledTasks.map((t) => (
                    <div
                      key={t.id}
                      draggable
                      onDragStart={(e) => handleDragStart(e, t.id)}
                      onDragEnd={() => {
                        setDragTaskId(null);
                        setDropCol(null);
                      }}
                      className="task-card"
                      style={{ minWidth: "210px", maxWidth: "270px" }}
                    >
                      <div style={{ fontWeight: 600, fontSize: "0.82rem" }}>{t.title}</div>
                      <div className="mono" style={{ fontSize: "0.72rem", color: "var(--muted)" }}>
                        {t.due_date || "Drag to a day column above"}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {viewMode === "list" && (
          <>
            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem", marginBottom: "0.85rem" }}>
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
                  {tasks.map((t) => {
                    const dueBadge = formatDueBadge(t);
                    return (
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
                          <span className={priorityBadgeClass(t.priority)}>{t.priority}</span>
                        </td>
                        <td className="mono tabular">
                          {dueBadge && (
                            <span className={dueBadge.cls} style={{ marginRight: "0.35rem" }}>
                              <Clock size={11} /> {dueBadge.text}
                            </span>
                          )}
                          {t.meeting_at || t.due_date || "No due date"}
                        </td>
                        <td>
                          <select
                            aria-label={`Stage for ${t.title}`}
                            value={t.status}
                            onChange={(e) => void patchTaskOptimistic(t.id, { status: e.target.value as TaskItem["status"] })}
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
                    );
                  })}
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
          </>
        )}
      </section>
    </div>
  );
}
