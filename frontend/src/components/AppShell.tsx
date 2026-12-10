import { useEffect, useState, type ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  BarChart3,
  Bell,
  Bot,
  Building2,
  CheckCircle2,
  CheckSquare,
  ClipboardCheck,
  FileText,
  FolderOpen,
  GraduationCap,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  PlayCircle,
  Receipt,
  Settings2,
  Shield,
  Sparkles,
  Sun,
  Users,
  Wrench,
  X,
} from "lucide-react";
import { apiFetch } from "../api/client";
import type { DashboardSummary } from "../types";
import { useAuth } from "../features/auth/AuthContext";
import { CopilotPanel } from "../features/copilot/CopilotPanel";
import { AlertCenterDrawer, type AlertsFeedResponse } from "./AlertCenterDrawer";
import { UserAvatar } from "./UserAvatar";

export function AppShell({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const qc = useQueryClient();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [copilotOpen, setCopilotOpen] = useState(false);
  const [alertsOpen, setAlertsOpen] = useState(false);
  const [prefsOpen, setPrefsOpen] = useState(false);

  const [theme, setTheme] = useState<"dark" | "light">(() => {
    const cur = document.documentElement.getAttribute("data-theme");
    return cur === "light" ? "light" : "dark";
  });
  const [motion, setMotion] = useState<"on" | "off">(() => {
    const cur = document.documentElement.getAttribute("data-motion");
    return cur === "off" ? "off" : "on";
  });
  const [fontSize, setFontSize] = useState<string>(() => {
    return document.documentElement.getAttribute("data-size") || "2";
  });

  function applyTheme(next: "dark" | "light") {
    setTheme(next);
    document.documentElement.setAttribute("data-theme", next);
    try {
      localStorage.setItem("keyra_theme", next);
    } catch {
      /* ignore storage errors */
    }
  }

  function applyMotion(next: "on" | "off") {
    setMotion(next);
    document.documentElement.setAttribute("data-motion", next);
    try {
      localStorage.setItem("keyra_motion", next);
    } catch {
      /* ignore storage errors */
    }
  }

  function applySize(next: string) {
    setFontSize(next);
    document.documentElement.setAttribute("data-size", next);
    try {
      localStorage.setItem("keyra_size", next);
    } catch {
      /* ignore storage errors */
    }
  }

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCopilotOpen((v) => !v);
      } else if (e.key === "Escape") {
        setPrefsOpen(false);
        setCopilotOpen(false);
        setAlertsOpen(false);
        setMobileOpen(false);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    if (!user) return;
    const es = new EventSource("/api/events/stream");
    es.onmessage = () => {
      void qc.invalidateQueries({ queryKey: ["proactive-alerts"] });
      void qc.invalidateQueries({ queryKey: ["tasks-hub"] });
      void qc.invalidateQueries({ queryKey: ["system-ops-overview"] });
      void qc.invalidateQueries({ queryKey: ["war-room-missions"] });
      void qc.invalidateQueries({ queryKey: ["bi-dataset"] });
      void qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
      void qc.invalidateQueries({ queryKey: ["training-rag-status"] });
    };
    return () => es.close();
  }, [user, qc]);

  const healthQ = useQuery({
    queryKey: ["app-health"],
    queryFn: () => apiFetch<{ status: string; mode?: string }>("/api/health"),
    staleTime: 60_000,
  });
  const summaryQ = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: () => apiFetch<{ summary: DashboardSummary }>("/api/dashboard/summary"),
    staleTime: 20_000,
  });
  const alertsFeedQ = useQuery({
    queryKey: ["proactive-alerts"],
    queryFn: () => apiFetch<AlertsFeedResponse>("/api/alerts/feed"),
    staleTime: 30_000,
  });
  const pendingCount = summaryQ.data?.summary.pending_approvals_count ?? 0;
  const alertTotal = alertsFeedQ.data?.counts.total ?? pendingCount;
  const canSeeFinance = user?.role !== "maintenance_tech";
  const isAdmin = user?.role === "super_admin" || user?.role === "pmo_manager";

  const navGroups = [
    {
      label: "Command",
      items: [
        { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard, badge: 0, show: true },
        { to: "/analytics", label: "BI Analytics Studio", icon: BarChart3, badge: 0, show: canSeeFinance },
      ],
    },
    {
      label: "Portfolio & Leasing",
      items: [
        { to: "/properties", label: "Properties & Units", icon: Building2, badge: 0, show: true },
        { to: "/tenancies", label: "Tenancies & Leases", icon: FileText, badge: 0, show: true },
        { to: "/finance", label: "Finance & Arrears", icon: Receipt, badge: 0, show: canSeeFinance },
      ],
    },
    {
      label: "Operations & Governance",
      items: [
        { to: "/workspaces", label: "Dept Workspaces", icon: Users, badge: 0, show: true },
        { to: "/tasks", label: "Task Hub & Meetings", icon: CheckCircle2, badge: 0, show: true },
        { to: "/maintenance", label: "Maintenance & SLAs", icon: Wrench, badge: 0, show: true },
        { to: "/operations", label: "Operations Desk", icon: ClipboardCheck, badge: 0, show: true },
        { to: "/approvals", label: "Approval Inbox", icon: CheckSquare, badge: pendingCount, show: true },
        { to: "/vault", label: "Document Vault", icon: FolderOpen, badge: 0, show: true },
      ],
    },
    {
      label: "Intelligence",
      items: [
        { to: "/copilot", label: "KEYRA Copilot", icon: Sparkles, badge: 0, show: true },
        { to: "/training", label: "AI Training Studio", icon: GraduationCap, badge: 0, show: true },
        { to: "/war-room", label: "AI War Room", icon: Bot, badge: 0, show: isAdmin },
        { to: "/system-ops", label: "Security & AI Ops", icon: Activity, badge: 0, show: isAdmin },
        { to: "/intro", label: "KEYRA Showcase", icon: PlayCircle, badge: 0, show: true },
        { to: "/admin", label: "Admin Console", icon: Shield, badge: 0, show: isAdmin },
      ],
    },
  ];

  return (
    <>
      <div className="spatial-stage" aria-hidden="true">
        <video className="spatial-video" autoPlay muted loop playsInline preload="metadata">
          <source src="/brand/Chat_Background_KEYRA.mp4" type="video/mp4" />
        </video>
        <div className="spatial-scrim" />
        <div className="spatial-grid" />
      </div>

      <div className={`app-shell ${sidebarCollapsed ? "sidebar-collapsed" : ""}`}>
        <aside className={`sidebar ${mobileOpen ? "mobile-open" : ""}`}>
          <div className="brand-block">
            <div className="brand-mark-wrap">
              <img src="/brand/logo-mark.png" alt="PAC Glenmarie Logo" className="brand-logo-mark" />
              <div>
                <div className="brand-eyebrow">PAC</div>
                <div className="brand-title">KEYRA</div>
              </div>
            </div>
            {mobileOpen && (
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => setMobileOpen(false)}
                aria-label="Close navigation"
              >
                <X size={16} />
              </button>
            )}
          </div>

          <nav className="nav-list" aria-label="Workspace navigation">
            {navGroups.map((group) => {
              const visible = group.items.filter((i) => i.show);
              if (!visible.length) return null;
              return (
                <div key={group.label} className="nav-group">
                  <div className="nav-group-label">{group.label}</div>
                  {visible.map((item) => {
                    const Icon = item.icon;
                    return (
                      <NavLink
                        key={item.to}
                        to={item.to}
                        className="nav-link"
                        onClick={() => setMobileOpen(false)}
                      >
                        <Icon size={16} aria-hidden="true" />
                        <span style={{ flex: 1 }}>{item.label}</span>
                        {item.badge > 0 && <span className="badge badge-warn tabular">{item.badge}</span>}
                      </NavLink>
                    );
                  })}
                </div>
              );
            })}
          </nav>

          <div className="sidebar-footer">
            <div className="user-chip">
              <NavLink
                to="/profile"
                onClick={() => setMobileOpen(false)}
                title="View your profile"
                style={{ minWidth: 0, flex: 1, display: "flex", alignItems: "center", gap: "0.55rem" }}
              >
                <UserAvatar
                  userId={user?.id}
                  name={user?.name}
                  avatarUpdatedAt={user?.avatar_updated_at}
                  size={30}
                />
                <div style={{ minWidth: 0 }}>
                  <div className="user-name">{user?.name}</div>
                  <div className="user-role">{user?.role === "super_admin" ? "Admin" : user?.role.replace(/_/g, " ")} · Profile</div>
                </div>
              </NavLink>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => void logout()}
                aria-label="Sign out"
                title="Sign out"
              >
                <LogOut size={15} />
              </button>
            </div>
          </div>
        </aside>

        <div className="main-area">
          <header className="topbar">
            <div className="topbar-left">
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => {
                  if (typeof window !== "undefined" && window.innerWidth <= 980) {
                    setMobileOpen((v) => !v);
                  } else {
                    setSidebarCollapsed((v) => !v);
                  }
                }}
                aria-label="Toggle navigation menu"
                title="Toggle sidebar"
              >
                <Menu size={16} /> Menu
              </button>
              <span className="status-pill">
                <span className="pulse-dot" aria-hidden="true" />
                <span>{healthQ.data?.mode === "production" ? "Production Node" : "On-Premise Local Node"}</span>
              </span>
            </div>

            <div className="topbar-actions">
              <button
                type="button"
                className="cmd-trigger"
                onClick={() => setCopilotOpen(true)}
                aria-label="Open KEYRA Copilot Drawer"
              >
                <Sparkles size={14} aria-hidden="true" />
                <span>Ask KEYRA</span>
                <span className="kbd-hint">Ctrl+K</span>
              </button>

              <button
                type="button"
                className="btn btn-sm"
                onClick={() => setAlertsOpen(true)}
                aria-label={`Proactive Alert Center: ${alertTotal} alert(s)`}
                title="Proactive Alert Center"
              >
                <Bell size={15} />
                {alertTotal > 0 && <span className="badge badge-warn tabular">{alertTotal}</span>}
              </button>

              <button
                type="button"
                className="btn btn-sm"
                onClick={() => setPrefsOpen((v) => !v)}
                aria-label="Display settings"
                aria-expanded={prefsOpen}
                title="Display settings"
              >
                <Settings2 size={15} />
              </button>

              {prefsOpen && (
                <div className="settings-popover" role="dialog" aria-label="Display preferences">
                  <div className="modal-header" style={{ alignItems: "center" }}>
                    <strong style={{ fontSize: "0.86rem" }}>Display Preferences</strong>
                    <button
                      type="button"
                      className="btn btn-ghost btn-sm"
                      onClick={() => setPrefsOpen(false)}
                      aria-label="Close display preferences"
                    >
                      <X size={14} />
                    </button>
                  </div>

                  <div className="field">
                    <label>Surface Theme</label>
                    <div className="segmented">
                      <button
                        type="button"
                        aria-pressed={theme === "dark"}
                        onClick={() => applyTheme("dark")}
                      >
                        <Moon size={12} style={{ marginRight: "0.3rem", verticalAlign: "middle" }} />
                        Obsidian
                      </button>
                      <button
                        type="button"
                        aria-pressed={theme === "light"}
                        onClick={() => applyTheme("light")}
                      >
                        <Sun size={12} style={{ marginRight: "0.3rem", verticalAlign: "middle" }} />
                        Alabaster
                      </button>
                    </div>
                  </div>

                  <div className="field">
                    <label>Typography Scale</label>
                    <div className="segmented">
                      {[
                        { v: "1", l: "S" },
                        { v: "2", l: "M" },
                        { v: "3", l: "L" },
                        { v: "4", l: "XL" },
                      ].map((opt) => (
                        <button key={opt.v} type="button" aria-pressed={fontSize === opt.v} onClick={() => applySize(opt.v)}>
                          {opt.l}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="field">
                    <label>Ambient Motion</label>
                    <div className="segmented">
                      <button type="button" aria-pressed={motion === "on"} onClick={() => applyMotion("on")}>
                        Cinematic
                      </button>
                      <button type="button" aria-pressed={motion === "off"} onClick={() => applyMotion("off")}>
                        Calm / Off
                      </button>
                    </div>
                  </div>
                </div>
              )}
            </div>
          </header>

          <main id="main-content" className="page-wrap reveal-in">
            {children}
          </main>
        </div>

        {copilotOpen && (
          <div className="overlay" onClick={() => setCopilotOpen(false)}>
            <aside
              className="drawer"
              style={{ width: "min(520px, 100vw)" }}
              role="dialog"
              aria-modal="true"
              aria-label="KEYRA Copilot Drawer"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="modal-header">
                <div>
                  <div className="brand-eyebrow">PAC · KEYRA Copilot</div>
                  <h2 className="modal-title" style={{ marginTop: "0.2rem" }}>
                    Ask About Units, SLAs & SOPs
                  </h2>
                </div>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  onClick={() => setCopilotOpen(false)}
                  aria-label="Close Copilot Drawer"
                >
                  <X size={18} />
                </button>
              </div>
              <div style={{ flex: 1, minHeight: 0, display: "flex", flexDirection: "column" }}>
                <CopilotPanel conversationId={null} />
              </div>
            </aside>
          </div>
        )}

        <AlertCenterDrawer open={alertsOpen} onClose={() => setAlertsOpen(false)} />
      </div>
    </>
  );
}
