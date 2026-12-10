import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { FolderOpen, Plus, Send, Share2, ShieldCheck, Trash2, UserPlus, Users } from "lucide-react";
import { apiFetch, ApiError, formatDateTimeDMY } from "../../api/client";
import { useAuth } from "../auth/AuthContext";

interface WorkspaceSummary {
  id: number;
  slug: string;
  name: string;
  department_code: string;
  description: string;
  skill_slug: string;
  visibility: string;
  member_count: number;
  post_count: number;
  my_access: string;
  can_manage: boolean;
  can_post: boolean;
  is_shared_invite: boolean;
}

interface WorkspaceMember {
  workspace_id: number;
  user_id: number;
  access_level: "owner" | "editor" | "viewer";
  email: string;
  name: string;
  role: string;
  department: string;
  job_title: string;
}

interface WorkspacePost {
  id: number;
  kind: "brief" | "decision" | "task" | "handoff";
  title: string;
  body: string;
  author_name: string | null;
  author_department: string | null;
  created_at: number;
}

interface WorkspaceDetailResponse {
  workspace: WorkspaceSummary;
  members: WorkspaceMember[];
  posts: WorkspacePost[];
  skill: { name: string; description: string } | null;
  vault_doc_count: number;
}

interface Colleague {
  id: number;
  email: string;
  name: string;
  role: string;
  department: string;
  job_title: string | null;
}

interface DepartmentOption {
  code: string;
  label: string;
}

const FALLBACK_DEPARTMENTS: DepartmentOption[] = [
  { code: "general", label: "General" },
  { code: "management", label: "Management" },
  { code: "pmo", label: "PMO" },
  { code: "leasing", label: "Leasing" },
  { code: "maintenance", label: "Maintenance" },
  { code: "finance", label: "Finance" },
  { code: "front_desk", label: "Front Desk" },
  { code: "hr", label: "Human Resources" },
  { code: "sales", label: "Sales" },
  { code: "it", label: "Information Technology" },
  { code: "project", label: "Project" },
];

export function WorkspacesPage() {
  const { user } = useAuth();
  const qc = useQueryClient();

  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [inviteUser, setInviteUser] = useState("");
  const [inviteLevel, setInviteLevel] = useState<"viewer" | "editor" | "owner">("editor");
  const [postKind, setPostKind] = useState<"brief" | "decision" | "task" | "handoff">("brief");
  const [postTitle, setPostTitle] = useState("");
  const [postBody, setPostBody] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [newWsName, setNewWsName] = useState("");
  const [newWsDept, setNewWsDept] = useState("");
  const [newWsDesc, setNewWsDesc] = useState("");
  const [newWsVisibility, setNewWsVisibility] = useState<"department" | "open">("department");

  const listQ = useQuery({
    queryKey: ["workspaces-list"],
    queryFn: () => apiFetch<{ workspaces: WorkspaceSummary[] }>("/api/workspaces"),
  });

  const deptOptionsQ = useQuery({
    queryKey: ["workspace-department-options"],
    queryFn: () => apiFetch<{ departments: DepartmentOption[] }>("/api/workspaces/department-options"),
  });
  const deptOptions = deptOptionsQ.data?.departments?.length ? deptOptionsQ.data.departments : FALLBACK_DEPARTMENTS;
  const effectiveDept = deptOptions.some((d) => d.code === newWsDept)
    ? newWsDept
    : deptOptions.some((d) => d.code === (user?.department ?? ""))
      ? (user?.department as string)
      : (deptOptions[0]?.code ?? "general");

  const colleaguesQ = useQuery({
    queryKey: ["workspace-colleagues"],
    queryFn: () => apiFetch<{ colleagues: Colleague[] }>("/api/workspaces/colleagues"),
    enabled: Boolean(user),
  });
  const colleagues = colleaguesQ.data?.colleagues ?? [];

  const workspaces = listQ.data?.workspaces ?? [];
  const activeId = selectedId ?? workspaces[0]?.id ?? null;

  const detailQ = useQuery({
    queryKey: ["workspace-detail", activeId],
    queryFn: () => apiFetch<WorkspaceDetailResponse>(`/api/workspaces/${activeId}`),
    enabled: activeId !== null,
  });

  async function handleCreateWorkspace(e: FormEvent) {
    e.preventDefault();
    if (!newWsName.trim()) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const res = await apiFetch<{ workspace: WorkspaceSummary }>("/api/workspaces", {
        method: "POST",
        body: JSON.stringify({
          name: newWsName.trim(),
          department_code: effectiveDept,
          description: newWsDesc.trim(),
          visibility: newWsVisibility,
        }),
      });
      setSelectedId(res.workspace.id);
      setNewWsName("");
      setNewWsDesc("");
      setNotice(`Workspace “${res.workspace.name}” created — your department can access it now.`);
      await qc.invalidateQueries({ queryKey: ["workspaces-list"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create workspace.");
    } finally {
      setBusy(false);
    }
  }

  async function handleInvite(e: FormEvent) {
    e.preventDefault();
    if (!activeId || !inviteUser.trim()) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await apiFetch(`/api/workspaces/${activeId}/invite`, {
        method: "POST",
        body: JSON.stringify({ email_or_username: inviteUser.trim(), access_level: inviteLevel }),
      });
      setNotice(`Shared workspace access granted (${inviteLevel}) and notification sent.`);
      setInviteUser("");
      await qc.invalidateQueries({ queryKey: ["workspace-detail", activeId] });
      await qc.invalidateQueries({ queryKey: ["workspaces-list"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to invite colleague.");
    } finally {
      setBusy(false);
    }
  }

  async function handleRevoke(targetUserId: number) {
    if (!activeId) return;
    setError("");
    setNotice("");
    try {
      await apiFetch(`/api/workspaces/${activeId}/members/${targetUserId}`, { method: "DELETE" });
      setNotice("Shared access revoked.");
      await qc.invalidateQueries({ queryKey: ["workspace-detail", activeId] });
      await qc.invalidateQueries({ queryKey: ["workspaces-list"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to remove member.");
    }
  }

  async function handlePost(e: FormEvent) {
    e.preventDefault();
    if (!activeId || !postTitle.trim()) return;
    setBusy(true);
    setError("");
    try {
      await apiFetch(`/api/workspaces/${activeId}/posts`, {
        method: "POST",
        body: JSON.stringify({ kind: postKind, title: postTitle.trim(), body: postBody.trim() }),
      });
      setPostTitle("");
      setPostBody("");
      await qc.invalidateQueries({ queryKey: ["workspace-detail", activeId] });
      await qc.invalidateQueries({ queryKey: ["workspaces-list"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to post update.");
    } finally {
      setBusy(false);
    }
  }

  const detail = detailQ.data;
  const activeWs = detail?.workspace;

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-kicker">Cross-Department Collaboration · Skill-Linked Governance</div>
          <h1 className="page-title">Department Workspaces</h1>
          <p className="page-subtitle">
            Dedicated operational workspaces for Finance, HR, Sales, IT, Project, and Property Ops with controlled
            colleague sharing and notifications.
          </p>
        </div>
        {activeWs && (
          <Link to="/vault" className="btn">
            <FolderOpen size={15} /> Open Vault ({detail?.vault_doc_count ?? 0} Docs)
          </Link>
        )}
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

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "minmax(250px, 0.34fr) minmax(0, 1fr)",
          gap: "1.1rem",
          alignItems: "start",
        }}
      >
        <aside className="panel" aria-label="Accessible Department Workspaces">
          <div className="kpi-label" style={{ marginBottom: "0.7rem" }}>
            Your Department & Shared Workspaces
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: "0.45rem" }}>
            {workspaces.map((ws) => {
              const selected = ws.id === activeId;
              return (
                <button
                  key={ws.id}
                  type="button"
                  onClick={() => {
                    setSelectedId(ws.id);
                    setError("");
                    setNotice("");
                  }}
                  style={{
                    textAlign: "left",
                    padding: "0.75rem 0.85rem",
                    borderRadius: "var(--radius-sm)",
                    border: selected ? "1px solid var(--border-brass)" : "1px solid var(--border)",
                    background: selected ? "var(--primary-soft)" : "var(--bg-elevated)",
                    cursor: "pointer",
                  }}
                >
                  <div className="row-actions" style={{ justifyContent: "space-between", gap: "0.4rem" }}>
                    <strong style={{ fontSize: "0.88rem", color: "var(--text-strong)" }}>{ws.name}</strong>
                    {ws.is_shared_invite && <span className="badge badge-info">Invited</span>}
                  </div>
                  <div className="kpi-sub tabular" style={{ marginTop: "0.25rem" }}>
                    <span className="mono">{ws.department_code}</span> · {ws.member_count} shared · {ws.post_count} posts
                  </div>
                </button>
              );
            })}
          </div>

          <div style={{ borderTop: "1px solid var(--border)", marginTop: "1rem", paddingTop: "0.85rem" }}>
            <div className="kpi-label" style={{ marginBottom: "0.6rem" }}>
              Create Your Workspace
            </div>
            <form onSubmit={handleCreateWorkspace} style={{ display: "flex", flexDirection: "column", gap: "0.55rem" }}>
              <label className="field" style={{ margin: 0 }}>
                <span className="field-label">Workspace Name</span>
                <input
                  type="text"
                  value={newWsName}
                  onChange={(e) => setNewWsName(e.target.value)}
                  required
                  maxLength={120}
                />
              </label>
              <label className="field" style={{ margin: 0 }}>
                <span className="field-label">Department</span>
                <select value={effectiveDept} onChange={(e) => setNewWsDept(e.target.value)}>
                  {deptOptions.map((d) => (
                    <option key={d.code} value={d.code}>
                      {d.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field" style={{ margin: 0 }}>
                <span className="field-label">Who can access</span>
                <select
                  value={newWsVisibility}
                  onChange={(e) => setNewWsVisibility(e.target.value as "department" | "open")}
                >
                  <option value="department">My department only</option>
                  <option value="open">All staff (open)</option>
                </select>
              </label>
              <label className="field" style={{ margin: 0 }}>
                <span className="field-label">Purpose</span>
                <textarea
                  value={newWsDesc}
                  onChange={(e) => setNewWsDesc(e.target.value)}
                  rows={2}
                  maxLength={500}
                />
              </label>
              <button type="submit" className="btn btn-primary" disabled={busy}>
                <Plus size={15} /> Create Workspace
              </button>
            </form>
          </div>
        </aside>

        <div style={{ display: "flex", flexDirection: "column", gap: "1.1rem" }}>
          {activeWs && (
            <>
              <section className="panel" aria-label="Workspace Charter">
                <div className="row-actions" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
                  <div>
                    <div className="row-actions" style={{ gap: "0.5rem" }}>
                      <span className="badge badge-info mono">{activeWs.department_code}</span>
                      {detail?.skill && (
                        <span className="badge badge-ok">
                          <ShieldCheck size={12} /> Skill: {detail.skill.name}
                        </span>
                      )}
                    </div>
                    <h2 style={{ margin: "0.5rem 0 0.25rem", fontSize: "1.2rem" }}>{activeWs.name}</h2>
                    <p style={{ margin: 0, color: "var(--muted)", fontSize: "0.9rem" }}>{activeWs.description}</p>
                  </div>
                </div>
              </section>

              <section className="panel" aria-label="Share and Invite Colleagues">
                <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.75rem" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                    <Share2 size={16} style={{ color: "var(--primary)" }} />
                    <h3 style={{ margin: 0, fontSize: "1rem" }}>Share Workspace & Colleague Access</h3>
                  </div>
                  <span className="kpi-sub">
                    <Users size={13} style={{ verticalAlign: "middle" }} /> {detail?.members.length ?? 0} invited members
                  </span>
                </div>

                {activeWs.can_manage && (
                  <form
                    onSubmit={handleInvite}
                    style={{
                      display: "grid",
                      gridTemplateColumns: "minmax(200px, 1.4fr) minmax(130px, 0.7fr) auto",
                      gap: "0.6rem",
                      marginBottom: "0.9rem",
                      alignItems: "end",
                    }}
                  >
                    <label className="field" style={{ margin: 0 }}>
                      <span className="field-label">Colleague</span>
                      <input
                        type="text"
                        list="workspace-colleagues"
                        value={inviteUser}
                        onChange={(e) => setInviteUser(e.target.value.replace(/@glenmarieproperties\.com$/i, ""))}
                        required
                      />
                      <datalist id="workspace-colleagues">
                        {colleagues.map((c) => (
                          <option key={c.id} value={c.email.replace(/@glenmarieproperties\.com$/i, "")}>
                            {c.name} · {c.department}
                            {c.job_title ? ` · ${c.job_title}` : ""}
                          </option>
                        ))}
                      </datalist>
                    </label>

                    <label className="field" style={{ margin: 0 }}>
                      <span className="field-label">Permission Level</span>
                      <select
                        value={inviteLevel}
                        onChange={(e) => setInviteLevel(e.target.value as "viewer" | "editor" | "owner")}
                      >
                        <option value="viewer">Viewer (Read Only)</option>
                        <option value="editor">Editor (Post & Update)</option>
                        <option value="owner">Owner (Can Share)</option>
                      </select>
                    </label>

                    <button type="submit" className="btn btn-primary" disabled={busy}>
                      <UserPlus size={15} /> Share & Invite
                    </button>
                  </form>
                )}

                <div className="table-wrap">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Colleague</th>
                        <th>Home Dept</th>
                        <th>Access</th>
                        <th>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(detail?.members ?? []).map((m) => (
                        <tr key={m.user_id}>
                          <td>
                            <strong>{m.name}</strong>
                            <div className="mono" style={{ fontSize: "0.75rem", color: "var(--muted)" }}>
                              {m.email}
                            </div>
                          </td>
                          <td className="mono">{m.department}</td>
                          <td>
                            <span className="badge badge-info">{m.access_level}</span>
                          </td>
                          <td>
                            {activeWs.can_manage && m.user_id !== user?.id ? (
                              <button
                                type="button"
                                className="btn btn-ghost btn-sm"
                                onClick={() => handleRevoke(m.user_id)}
                              >
                                <Trash2 size={13} /> Revoke
                              </button>
                            ) : (
                              <span style={{ color: "var(--muted)", fontSize: "0.78rem" }}>—</span>
                            )}
                          </td>
                        </tr>
                      ))}
                      {(detail?.members ?? []).length === 0 && (
                        <tr>
                          <td colSpan={4} style={{ color: "var(--muted)" }}>
                            No external department invites yet. All home-department members and PMO/Admin have native
                            access.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </section>

              <section className="panel" aria-label="Department Briefs and Handoffs">
                <h3 style={{ margin: "0 0 0.75rem", fontSize: "1rem" }}>Department Briefs & Cross-Team Handoffs</h3>
                {activeWs.can_post && (
                  <form
                    onSubmit={handlePost}
                    style={{
                      display: "grid",
                      gridTemplateColumns: "140px minmax(0, 1fr)",
                      gap: "0.6rem",
                      marginBottom: "1rem",
                    }}
                  >
                    <select
                      aria-label="Post type"
                      value={postKind}
                      onChange={(e) => setPostKind(e.target.value as "brief" | "decision" | "task" | "handoff")}
                    >
                      <option value="brief">Brief</option>
                      <option value="decision">Decision</option>
                      <option value="task">Action Item</option>
                      <option value="handoff">Cross-Dept Handoff</option>
                    </select>
                    <input
                      type="text"
                      value={postTitle}
                      onChange={(e) => setPostTitle(e.target.value)}
                      placeholder="Headline (e.g. Monthly Arrears Escalation Review)"
                      required
                    />
                    <textarea
                      value={postBody}
                      onChange={(e) => setPostBody(e.target.value)}
                      placeholder="Context, figures, or action handoff details..."
                      rows={2}
                      style={{ gridColumn: "1 / -1" }}
                    />
                    <div style={{ gridColumn: "1 / -1", display: "flex", justifyContent: "flex-end" }}>
                      <button type="submit" className="btn btn-primary" disabled={busy}>
                        <Send size={14} /> Publish to Workspace
                      </button>
                    </div>
                  </form>
                )}

                <div style={{ display: "flex", flexDirection: "column", gap: "0.65rem" }}>
                  {(detail?.posts ?? []).map((p) => (
                    <article
                      key={p.id}
                      style={{
                        padding: "0.85rem 1rem",
                        borderRadius: "var(--radius-sm)",
                        border: "1px solid var(--border)",
                        background: "var(--bg-elevated)",
                      }}
                    >
                      <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.3rem" }}>
                        <div className="row-actions" style={{ gap: "0.45rem" }}>
                          <span className="badge badge-warn">{p.kind}</span>
                          <strong>{p.title}</strong>
                        </div>
                        <span className="mono tabular" style={{ fontSize: "0.75rem", color: "var(--muted)" }}>
                          {formatDateTimeDMY(p.created_at)}
                        </span>
                      </div>
                      {p.body && <p style={{ margin: "0.3rem 0", fontSize: "0.88rem" }}>{p.body}</p>}
                      <div style={{ fontSize: "0.75rem", color: "var(--muted)" }}>
                        Posted by {p.author_name || "Colleague"} ({p.author_department || "staff"})
                      </div>
                    </article>
                  ))}
                  {(detail?.posts ?? []).length === 0 && (
                    <p style={{ margin: 0, color: "var(--muted)" }}>
                      No workspace updates posted yet. Publish the first operational brief or handoff above.
                    </p>
                  )}
                </div>
              </section>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
