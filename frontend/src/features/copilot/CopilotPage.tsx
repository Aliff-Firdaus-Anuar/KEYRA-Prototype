import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity, Archive, ArchiveRestore, BarChart3, Bot, Building2, Camera, CheckSquare, ClipboardCheck,
  FileSearch, FileText, FolderOpen, GraduationCap, LayoutDashboard, LogOut, Moon,
  MoreHorizontal, PanelLeftClose, PanelLeftOpen, PlayCircle, Plus, Receipt, Search,
  Settings, Shield, SquarePen, Sun, Trash2, Upload, User as UserIcon, Users, Wrench,
} from "lucide-react";
import { apiFetch, ApiError } from "../../api/client";
import type { AiCard, ConversationSummary, CopilotPersona, KnowledgeDoc } from "../../types";
import { useAuth } from "../auth/AuthContext";
import { StatusBadge } from "../../components/StatusBadge";
import { InteractiveAiCards } from "../../components/InteractiveAiCards";
import { UserAvatar } from "../../components/UserAvatar";
import { CopilotPanel, type ChatTurn } from "./CopilotPanel";

const PERSONA_HELP: Record<CopilotPersona, string> = {
  executive: "Direct answer first, short executive highlights, no filler.",
  jarvis: "Calm, precise and polished — a crisp chief-of-staff briefing.",
  friendly_my: "Warm Malaysian office tone in English or Bahasa Melayu.",
};

const AGENT_MODE_HELP: Record<"auto" | "sop_only" | "data_tools", string> = {
  auto: "Searches approved policies and checks live property records, then answers from whichever is relevant.",
  sop_only: "Answers only from approved SOP documents, with citations. Best for official policy questions.",
  data_tools: "Uses live records and tools only — KPIs, arrears, unit status and tasks. No policy lookup.",
};

export function CopilotPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const isDocManager = ["super_admin", "pmo_manager"].includes(user?.role ?? "");
  const canSeeAdminOps = user?.role === "super_admin" || user?.role === "pmo_manager";
  const canSeeFinance = user?.role !== "maintenance_tech";

  const [tab, setTab] = useState<"chat" | "tools" | "kb">("chat");
  const [railOpen, setRailOpen] = useState<boolean>(() => (typeof window !== "undefined" ? window.innerWidth >= 900 : true));
  const [searchOpen, setSearchOpen] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [threadSearch, setThreadSearch] = useState("");
  const [showArchived, setShowArchived] = useState(false);
  const [selectedConvId, setSelectedConvId] = useState<number | null>(null);
  const [panelKey, setPanelKey] = useState(0);
  const [error, setError] = useState("");

  const [persona, setPersona] = useState<CopilotPersona>("executive");
  const [agentMode, setAgentMode] = useState<"auto" | "sop_only" | "data_tools">("auto");
  const [selectedModel, setSelectedModel] = useState<string>("");
  const [voiceLang, setVoiceLang] = useState<"en-MY" | "ms-MY">("en-MY");
  const [theme, setTheme] = useState<"dark" | "light">(() => {
    return document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
  });

  // Lease extractor & photo triage
  const [leaseDraft, setLeaseDraft] = useState<Record<string, unknown> | null>(null);
  const [triageCard, setTriageCard] = useState<AiCard | null>(null);
  const [photoNote, setPhotoNote] = useState("");

  // Doc upload
  const [docFile, setDocFile] = useState<File | null>(null);
  const [docTier, setDocTier] = useState("general");
  const [docDept, setDocDept] = useState("general");

  const convQ = useQuery({
    queryKey: ["copilot-convs", showArchived],
    queryFn: () => apiFetch<{ conversations: ConversationSummary[] }>(`/api/copilot/conversations?archived=${showArchived}`),
  });
  const convDetailQ = useQuery({
    queryKey: ["copilot-conv-detail", selectedConvId],
    queryFn: () => apiFetch<{ messages: ChatTurn[] }>(`/api/copilot/conversations/${selectedConvId}`),
    enabled: selectedConvId !== null,
  });
  const docsQ = useQuery({
    queryKey: ["kb-docs"],
    queryFn: () => apiFetch<{ documents: KnowledgeDoc[] }>("/api/documents"),
  });

  function toggleTheme(next: "dark" | "light") {
    setTheme(next);
    document.documentElement.setAttribute("data-theme", next);
    try {
      localStorage.setItem("keyra_theme", next);
    } catch {
      /* ignore storage errors */
    }
  }

  function startNewChat() {
    setTab("chat");
    setSelectedConvId(null);
    setPanelKey((k) => k + 1);
  }

  async function archiveThread(cid: number, archive: boolean) {
    setError("");
    try {
      await apiFetch(`/api/copilot/conversations/${cid}/${archive ? "archive" : "unarchive"}`, { method: "POST" });
      if (archive && selectedConvId === cid) {
        setSelectedConvId(null);
        setPanelKey((k) => k + 1);
      }
      await qc.invalidateQueries({ queryKey: ["copilot-convs"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update conversation archive.");
    }
  }

  async function deleteThread(cid: number) {
    setError("");
    try {
      await apiFetch(`/api/copilot/conversations/${cid}`, { method: "DELETE" });
      if (selectedConvId === cid) {
        setSelectedConvId(null);
        setPanelKey((k) => k + 1);
      }
      await qc.invalidateQueries({ queryKey: ["copilot-convs"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to remove conversation.");
    }
  }

  async function runLeaseExtract(file: File | undefined) {
    if (!file) return;
    setError("");
    const form = new FormData();
    form.append("file", file);
    try {
      const res = await apiFetch<{ draft: Record<string, unknown> }>("/api/copilot/extract-lease", {
        method: "POST",
        body: form,
      });
      setLeaseDraft(res.draft);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Lease extraction failed.");
    }
  }

  async function runPhotoTriage(file: File | undefined) {
    if (!file) return;
    setError("");
    const form = new FormData();
    form.append("file", file);
    form.append("note", photoNote);
    try {
      const res = await apiFetch<{ card: AiCard }>("/api/copilot/triage-photo", {
        method: "POST",
        body: form,
      });
      setTriageCard(res.card);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Photo triage failed.");
    }
  }

  async function uploadDoc(e: FormEvent) {
    e.preventDefault();
    if (!docFile) return;
    setError("");
    const form = new FormData();
    form.append("file", docFile);
    form.append("access_tier", docTier);
    form.append("department", docDept);
    try {
      await apiFetch("/api/documents", { method: "POST", body: form });
      setDocFile(null);
      await qc.invalidateQueries({ queryKey: ["kb-docs"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Document upload failed.");
    }
  }

  const filteredConvs = (convQ.data?.conversations ?? []).filter((c) =>
    !threadSearch.trim() ? true : c.title.toLowerCase().includes(threadSearch.trim().toLowerCase()),
  );

  return (
    <div className={`copilot-fs-shell ${railOpen ? "" : "rail-collapsed"}`}>
      <div className="copilot-fs-backdrop" aria-hidden="true">
        <video className="spatial-video" autoPlay muted loop playsInline preload="metadata">
          <source src="/brand/Chat_Background_KEYRA.mp4" type="video/mp4" />
        </video>
        <div className="copilot-fs-glow" />
      </div>

      {railOpen && (
        <aside className="copilot-rail" aria-label="KEYRA Chat Sidebar">
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "0.15rem 0.25rem 0.35rem" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
              <img src="/brand/logo-mark.png" alt="PAC Glenmarie Logo" style={{ width: 22, height: 22, objectFit: "contain" }} />
              <strong style={{ fontSize: "1.02rem", color: "var(--text-strong)", fontWeight: 600 }}>PAC · KEYRA</strong>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: "0.15rem" }}>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                aria-label="Toggle thread search"
                onClick={() => setSearchOpen((v) => !v)}
              >
                <Search size={15} />
              </button>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                aria-label="Collapse Copilot sidebar"
                onClick={() => setRailOpen(false)}
              >
                <PanelLeftClose size={15} />
              </button>
            </div>
          </div>

          {searchOpen && (
            <div style={{ padding: "0 0.15rem 0.25rem" }}>
              <input
                className="input"
                aria-label="Search conversations"
                placeholder="Search threads..."
                value={threadSearch}
                onChange={(e) => setThreadSearch(e.target.value)}
                autoFocus
                style={{ minHeight: 32, fontSize: "0.82rem" }}
              />
            </div>
          )}

          <nav style={{ display: "flex", flexDirection: "column", gap: "0.15rem" }} aria-label="Copilot Studio Views">
            <button
              type="button"
              className={`btn btn-sm ${tab === "chat" && selectedConvId === null ? "btn-secondary" : "btn-ghost"}`}
              style={{ justifyContent: "flex-start" }}
              onClick={startNewChat}
            >
              <SquarePen size={14} /> New chat
            </button>
            <button
              type="button"
              className={`btn btn-sm ${tab === "kb" ? "btn-secondary" : "btn-ghost"}`}
              style={{ justifyContent: "space-between" }}
              onClick={() => setTab("kb")}
            >
              <span style={{ display: "inline-flex", alignItems: "center", gap: "0.45rem" }}>
                <FolderOpen size={14} /> Library
              </span>
              <span className="badge badge-info tabular">{docsQ.data?.documents.length ?? 0}</span>
            </button>
            <button
              type="button"
              className={`btn btn-sm ${tab === "tools" ? "btn-secondary" : "btn-ghost"}`}
              style={{ justifyContent: "flex-start" }}
              onClick={() => setTab("tools")}
            >
              <FileSearch size={14} /> Lease &amp; Photo Lab
            </button>
            <button type="button" className="btn btn-ghost btn-sm" style={{ justifyContent: "flex-start" }} onClick={() => navigate("/tasks")}>
              <CheckSquare size={14} /> Tasks
            </button>
            {canSeeFinance && (
              <button type="button" className="btn btn-ghost btn-sm" style={{ justifyContent: "flex-start" }} onClick={() => navigate("/analytics")}>
                <BarChart3 size={14} /> BI Studio
              </button>
            )}
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              style={{ justifyContent: "flex-start" }}
              aria-expanded={moreOpen}
              onClick={() => setMoreOpen((v) => !v)}
            >
              <MoreHorizontal size={14} /> {moreOpen ? "Less" : "More"}
            </button>

            {moreOpen && (
              <div style={{ display: "flex", flexDirection: "column", gap: "0.12rem", paddingLeft: "0.65rem", borderLeft: "1px solid var(--border)", marginLeft: "0.55rem", maxHeight: 220, overflowY: "auto" }}>
                <button type="button" className="btn btn-ghost btn-sm" style={{ justifyContent: "flex-start" }} onClick={() => navigate("/dashboard")}>
                  <LayoutDashboard size={13} /> Dashboard
                </button>
                <button type="button" className="btn btn-ghost btn-sm" style={{ justifyContent: "flex-start" }} onClick={() => navigate("/properties")}>
                  <Building2 size={13} /> Properties &amp; Units
                </button>
                <button type="button" className="btn btn-ghost btn-sm" style={{ justifyContent: "flex-start" }} onClick={() => navigate("/tenancies")}>
                  <FileText size={13} /> Tenancies &amp; Leases
                </button>
                {canSeeFinance && (
                  <button type="button" className="btn btn-ghost btn-sm" style={{ justifyContent: "flex-start" }} onClick={() => navigate("/finance")}>
                    <Receipt size={13} /> Finance &amp; Arrears
                  </button>
                )}
                <button type="button" className="btn btn-ghost btn-sm" style={{ justifyContent: "flex-start" }} onClick={() => navigate("/maintenance")}>
                  <Wrench size={13} /> Maintenance &amp; SLAs
                </button>
                <button type="button" className="btn btn-ghost btn-sm" style={{ justifyContent: "flex-start" }} onClick={() => navigate("/operations")}>
                  <ClipboardCheck size={13} /> Operations Desk
                </button>
                <button type="button" className="btn btn-ghost btn-sm" style={{ justifyContent: "flex-start" }} onClick={() => navigate("/approvals")}>
                  <CheckSquare size={13} /> Approval Inbox
                </button>
                <button type="button" className="btn btn-ghost btn-sm" style={{ justifyContent: "flex-start" }} onClick={() => navigate("/vault")}>
                  <FolderOpen size={13} /> Document Vault
                </button>
                <button type="button" className="btn btn-ghost btn-sm" style={{ justifyContent: "flex-start" }} onClick={() => navigate("/training")}>
                  <GraduationCap size={13} /> AI Training Studio
                </button>
                <button type="button" className="btn btn-ghost btn-sm" style={{ justifyContent: "flex-start" }} onClick={() => navigate("/intro")}>
                  <PlayCircle size={13} /> KEYRA Showcase
                </button>
                {canSeeAdminOps && (
                  <>
                    <button type="button" className="btn btn-ghost btn-sm" style={{ justifyContent: "flex-start" }} onClick={() => navigate("/war-room")}>
                      <Bot size={13} /> AI War Room
                    </button>
                    <button type="button" className="btn btn-ghost btn-sm" style={{ justifyContent: "flex-start" }} onClick={() => navigate("/system-ops")}>
                      <Activity size={13} /> Security &amp; AI Ops
                    </button>
                    <button type="button" className="btn btn-ghost btn-sm" style={{ justifyContent: "flex-start" }} onClick={() => navigate("/admin")}>
                      <Shield size={13} /> Admin Console
                    </button>
                  </>
                )}
              </div>
            )}
          </nav>

          <div style={{ marginTop: "0.35rem", padding: "0 0.25rem" }}>
            <div className="kv-label" style={{ marginBottom: "0.2rem" }}>Workspaces</div>
            <button type="button" className="btn btn-ghost btn-sm" style={{ width: "100%", justifyContent: "flex-start" }} onClick={() => navigate("/workspaces")}>
              <Plus size={14} /> Dept Workspaces
            </button>
          </div>

          <div style={{ padding: "0.25rem 0.25rem 0", display: "flex", alignItems: "center", justifyContent: "space-between", gap: "0.3rem" }}>
            <div style={{ display: "inline-flex", gap: "0.2rem" }}>
              <button
                type="button"
                className={`btn btn-sm ${!showArchived ? "btn-primary" : "btn-ghost"}`}
                style={{ padding: "0.12rem 0.45rem", fontSize: "0.7rem" }}
                onClick={() => setShowArchived(false)}
              >
                Active
              </button>
              <button
                type="button"
                className={`btn btn-sm ${showArchived ? "btn-primary" : "btn-ghost"}`}
                style={{ padding: "0.12rem 0.45rem", fontSize: "0.7rem" }}
                onClick={() => setShowArchived(true)}
              >
                Archived
              </button>
            </div>
            <button type="button" className="btn btn-ghost btn-sm" aria-label="Filter threads" onClick={() => setSearchOpen((v) => !v)} style={{ padding: "0.1rem 0.3rem" }}>
              <Users size={12} style={{ color: "var(--muted)" }} />
            </button>
          </div>
          {showArchived && (
            <div style={{ fontSize: "0.68rem", color: "var(--muted)", padding: "0.15rem 0.3rem" }}>
              Inactive chats auto-archive (7d) &amp; auto-delete after 14 days.
            </div>
          )}
          <div style={{ flex: 1, overflowY: "auto", display: "flex", flexDirection: "column", gap: "0.18rem", minHeight: 0 }}>
            {filteredConvs.length ? (
              filteredConvs.map((c) => (
                <div key={c.id} className="row-actions" style={{ gap: "0.15rem", alignItems: "center" }}>
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    style={{
                      flex: 1,
                      minWidth: 0,
                      justifyContent: "flex-start",
                      textAlign: "left",
                      background: selectedConvId === c.id && tab === "chat" ? "rgba(255,255,255,0.09)" : undefined,
                      color: selectedConvId === c.id && tab === "chat" ? "var(--text-strong)" : undefined,
                    }}
                    onClick={() => {
                      setTab("chat");
                      setSelectedConvId(c.id);
                      setPanelKey((k) => k + 1);
                    }}
                  >
                    <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", fontSize: "0.82rem" }}>{c.title}</span>
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    aria-label={showArchived ? `Restore thread ${c.title}` : `Archive thread ${c.title}`}
                    title={showArchived ? "Restore from Archive" : "Archive chat"}
                    onClick={() => void archiveThread(c.id, !showArchived)}
                    style={{ flexShrink: 0, padding: "0.2rem" }}
                  >
                    {showArchived ? <ArchiveRestore size={12} /> : <Archive size={12} />}
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    aria-label={`Delete thread ${c.title}`}
                    onClick={() => void deleteThread(c.id)}
                    style={{ flexShrink: 0, padding: "0.2rem" }}
                  >
                    <Trash2 size={12} />
                  </button>
                </div>
              ))
            ) : (
              <div style={{ fontSize: "0.78rem", color: "var(--muted)", padding: "0.25rem 0.35rem" }}>
                {showArchived ? "No archived chats." : "No conversations yet."}
              </div>
            )}
          </div>

          <div style={{ position: "relative", borderTop: "1px solid var(--border)", paddingTop: "0.5rem" }}>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              style={{ width: "100%", justifyContent: "space-between", padding: "0.35rem 0.45rem", height: "auto" }}
              onClick={() => setSettingsOpen((v) => !v)}
              aria-expanded={settingsOpen}
              aria-label="Open Copilot account and settings"
            >
              <span style={{ display: "inline-flex", alignItems: "center", gap: "0.5rem", minWidth: 0 }}>
                <span
                  style={{
                    width: 26,
                    height: 26,
                    display: "grid",
                    placeItems: "center",
                    flexShrink: 0,
                  }}
                >
                  <UserAvatar
                    userId={user?.id}
                    name={user?.name}
                    avatarUpdatedAt={user?.avatar_updated_at}
                    size={26}
                  />
                </span>
                <span style={{ display: "flex", flexDirection: "column", alignItems: "flex-start", minWidth: 0 }}>
                  <strong style={{ fontSize: "0.78rem", color: "var(--text-strong)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", maxWidth: 150 }}>
                    {user?.name || "Staff"}
                  </strong>
                  <span className="mono" style={{ fontSize: "0.68rem", color: "var(--muted)" }}>
                    {user?.role === "super_admin" ? "Admin" : user?.role?.replace(/_/g, " ") || "staff"}
                  </span>
                </span>
              </span>
              <Settings size={14} style={{ color: "var(--muted)" }} />
            </button>

            {settingsOpen && (
              <div
                className="copilot-popover"
                role="dialog"
                aria-label="Copilot Preferences"
                style={{
                  position: "absolute",
                  bottom: "calc(100% + 8px)",
                  left: 0,
                  right: 0,
                  zIndex: 40,
                  padding: "0.75rem",
                  display: "flex",
                  flexDirection: "column",
                  gap: "0.55rem",
                }}
              >
                <div>
                  <div style={{ fontSize: "0.74rem", fontWeight: 700, color: "var(--primary)", letterSpacing: "0.04em", textTransform: "uppercase" }}>
                    Copilot Preferences
                  </div>
                  <p className="copilot-setting-note">Choose how KEYRA answers. Changes apply to new replies in this session.</p>
                </div>
                <label className="copilot-setting-field">
                  <span className="copilot-setting-label">Reply style (persona)</span>
                  <select
                    className="select"
                    value={persona}
                    onChange={(e) => setPersona(e.target.value as CopilotPersona)}
                    aria-describedby="copilot-persona-help"
                  >
                    <option value="executive">Executive Advisor</option>
                    <option value="jarvis">J.A.R.V.I.S.</option>
                    <option value="friendly_my">Friendly MY (EN/BM)</option>
                  </select>
                  <span id="copilot-persona-help" className="copilot-setting-help">
                    {PERSONA_HELP[persona]}
                  </span>
                </label>
                <label className="copilot-setting-field">
                  <span className="copilot-setting-label">Answer source (agent mode)</span>
                  <select
                    className="select"
                    value={agentMode}
                    onChange={(e) => setAgentMode(e.target.value as "auto" | "sop_only" | "data_tools")}
                    aria-describedby="copilot-agent-help"
                  >
                    <option value="auto">Auto — policies + live data (recommended)</option>
                    <option value="sop_only">Policy documents only</option>
                    <option value="data_tools">Live data only</option>
                  </select>
                  <span id="copilot-agent-help" className="copilot-setting-help">
                    {AGENT_MODE_HELP[agentMode]}
                  </span>
                </label>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "0.4rem" }}>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => setVoiceLang((v) => (v === "en-MY" ? "ms-MY" : "en-MY"))}
                  >
                    Voice: {voiceLang}
                  </button>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => toggleTheme(theme === "dark" ? "light" : "dark")}
                  >
                    {theme === "dark" ? <Sun size={13} /> : <Moon size={13} />} {theme === "dark" ? "Light" : "Dark"}
                  </button>
                </div>
                <div style={{ borderTop: "1px solid var(--border)", paddingTop: "0.45rem", display: "flex", flexDirection: "column", gap: "0.2rem" }}>
                  <button type="button" className="btn btn-ghost btn-sm" style={{ justifyContent: "flex-start" }} onClick={() => navigate("/profile")}>
                    <UserIcon size={13} /> Profile
                  </button>
                  {canSeeAdminOps && (
                    <>
                      <button type="button" className="btn btn-ghost btn-sm" style={{ justifyContent: "flex-start" }} onClick={() => navigate("/system-ops")}>
                        <Activity size={13} /> Security &amp; AI Ops (24h)
                      </button>
                      <button type="button" className="btn btn-ghost btn-sm" style={{ justifyContent: "flex-start" }} onClick={() => navigate("/admin")}>
                        <Shield size={13} /> Admin &amp; Appoint Admin
                      </button>
                    </>
                  )}
                  <button type="button" className="btn btn-ghost btn-sm" style={{ justifyContent: "flex-start", color: "var(--danger)" }} onClick={() => void logout()}>
                    <LogOut size={13} /> Sign out
                  </button>
                </div>
              </div>
            )}
          </div>
        </aside>
      )}

      <main className="copilot-main-canvas">
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "0.5rem", marginBottom: "0.35rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.45rem" }}>
            {!railOpen && (
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                aria-label="Expand Copilot sidebar"
                onClick={() => setRailOpen(true)}
              >
                <PanelLeftOpen size={15} /> Sidebar
              </button>
            )}
            <span className="badge badge-ok mono" style={{ fontSize: "0.72rem" }}>On-Premise Local Node</span>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "0.45rem" }}>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              style={{ borderRadius: "999px" }}
              onClick={() => navigate("/dashboard")}
            >
              <LayoutDashboard size={13} /> Full Workspace
            </button>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              aria-label="Start new chat"
              title="New chat"
              onClick={startNewChat}
            >
              <SquarePen size={15} />
            </button>
          </div>
        </div>

        {error && <div className="alert-banner" style={{ marginBottom: 10 }}>{error}</div>}

        {tab === "chat" && (
          <div style={{ flex: 1, minHeight: 0, display: "flex", flexDirection: "column" }}>
            <CopilotPanel
              key={panelKey}
              fullscreenHero
              conversationId={selectedConvId}
              initialTurns={selectedConvId !== null ? convDetailQ.data?.messages : undefined}
              persona={persona}
              onPersonaChange={setPersona}
              agentMode={agentMode}
              onAgentModeChange={setAgentMode}
              selectedModel={selectedModel}
              onModelChange={setSelectedModel}
              voiceLang={voiceLang}
              onVoiceLangChange={setVoiceLang}
              onOpenToolsTab={() => setTab("tools")}
              onOpenKbTab={() => setTab("kb")}
              onConversationCreated={(cid) => {
                setSelectedConvId(cid);
                void qc.invalidateQueries({ queryKey: ["copilot-convs"] });
              }}
            />
          </div>
        )}

        {tab === "tools" && (
          <div className="form-grid" style={{ overflowY: "auto", paddingRight: "0.2rem", maxWidth: 960, margin: "0 auto", width: "100%" }}>
            <section className="panel">
              <h2 style={{ margin: "0 0 8px", fontSize: 16 }}>
                <FileSearch size={16} style={{ marginRight: 6, verticalAlign: "middle" }} />
                PDF / Text Lease Extractor (Level 2)
              </h2>
              <p className="page-subtitle" style={{ marginBottom: 12 }}>
                Upload a tenancy agreement (.pdf / .txt / .docx) to extract structured lease terms for review.
              </p>
              <input
                type="file"
                accept=".pdf,.txt,.docx"
                className="input"
                onChange={(e) => void runLeaseExtract(e.target.files?.[0])}
              />
              {leaseDraft && (
                <pre style={{ marginTop: 12, padding: 12, background: "var(--bg)", borderRadius: "var(--radius-sm)", overflowX: "auto", fontSize: 12 }}>
                  {JSON.stringify(leaseDraft, null, 2)}
                </pre>
              )}
            </section>

            <section className="panel">
              <h2 style={{ margin: "0 0 8px", fontSize: 16 }}>
                <Camera size={16} style={{ marginRight: 6, verticalAlign: "middle" }} />
                Defect Photo Triage (VLM)
              </h2>
              <p className="page-subtitle" style={{ marginBottom: 12 }}>
                Upload a JPEG/PNG/WebP defect photo to classify SLA severity and draft a work order.
              </p>
              <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                <input
                  className="input"
                  placeholder="Optional inspection note (e.g. water leak ceiling A-12-03)"
                  value={photoNote}
                  onChange={(e) => setPhotoNote(e.target.value)}
                />
                <input
                  type="file"
                  accept=".jpg,.jpeg,.png,.webp"
                  className="input"
                  onChange={(e) => void runPhotoTriage(e.target.files?.[0])}
                />
              </div>
              {triageCard && <InteractiveAiCards cards={[triageCard]} />}
            </section>
          </div>
        )}

        {tab === "kb" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 16, overflowY: "auto", paddingRight: "0.2rem", maxWidth: 960, margin: "0 auto", width: "100%" }}>
            {isDocManager && (
              <section className="panel">
                <h2 style={{ margin: "0 0 10px", fontSize: 16 }}>Upload &amp; Index SOP Document</h2>
                <form onSubmit={uploadDoc} className="row-actions">
                  <input
                    type="file"
                    accept=".txt,.md,.pdf,.docx,.pptx,.xlsx,.csv"
                    className="input"
                    style={{ maxWidth: 280 }}
                    onChange={(e) => setDocFile(e.target.files?.[0] ?? null)}
                    required
                  />
                  <select className="select" style={{ maxWidth: 190 }} value={docTier} onChange={(e) => setDocTier(e.target.value)}>
                    <option value="general">Public (All Staff)</option>
                    <option value="department">Department Scoped</option>
                    {user?.role === "super_admin" && <option value="admin_confidential">Private (Admin Approval)</option>}
                  </select>
                  <select className="select" style={{ maxWidth: 160 }} value={docDept} onChange={(e) => setDocDept(e.target.value)}>
                    <option value="general">General</option>
                    <option value="leasing">Leasing</option>
                    <option value="maintenance">Maintenance</option>
                    <option value="pmo">PMO</option>
                    <option value="finance">Finance</option>
                    <option value="front_desk">Front Desk</option>
                    <option value="management">Management</option>
                  </select>
                  <button type="submit" className="btn btn-primary" disabled={!docFile}>
                    <Upload size={15} /> Upload &amp; Index
                  </button>
                </form>
              </section>
            )}

            <section className="panel">
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr><th>Filename</th><th>Access Tier</th><th>Department</th><th>Chunks</th><th>Indexed</th></tr>
                  </thead>
                  <tbody>
                    {docsQ.data?.documents.map((d) => (
                      <tr key={d.id}>
                        <td className="mono">{d.filename}</td>
                        <td><StatusBadge status={d.access_tier === "admin_confidential" ? "maintenance" : "active"} /></td>
                        <td>{d.department}</td>
                        <td className="tabular">{d.chunk_count ?? 0}</td>
                        <td className="tabular">{new Date(d.indexed_at * 1000).toLocaleDateString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </div>
        )}
      </main>
    </div>
  );
}
