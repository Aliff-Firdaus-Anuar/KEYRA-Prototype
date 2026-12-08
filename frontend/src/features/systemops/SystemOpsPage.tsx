import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Bot, CheckCircle2, Cpu, DatabaseBackup, FilterX, Play, Radio, RefreshCw, ShieldAlert, ShieldCheck } from "lucide-react";
import { apiFetch, ApiError } from "../../api/client";
import { useAuth } from "../auth/AuthContext";
import { ClusteredColumnChart, InteractiveDonutChart, LiveAreaTimelineChart } from "../../components/DataViz";
import type { AuditEvent } from "../../types";

interface SkillEntry {
  slug: string;
  name: string;
  category: string;
  description: string;
  has_scripts: boolean;
}

interface SystemOpsOverview {
  skills: SkillEntry[];
  skills_count: number;
  security_24h: {
    threat_level: "normal" | "elevated" | "critical";
    total_events_24h: number;
    failed_logins_24h: number;
    rbac_denials_24h: number;
    admin_actions_24h: number;
    active_sessions_count: number;
    recent_events: AuditEvent[];
  };
  rag_stats: {
    documents_total: number;
    chunks_total: number;
    by_department: Array<{ department: string; count: number }>;
  };
  backup_scheduler: {
    enabled: boolean;
    interval_seconds: number;
    keep_hourly: number;
    keep_daily: number;
    keep_weekly: number;
    last_run_at: number | null;
    next_run_at: number | null;
    last_backup_filename: string | null;
    total_snapshots: number;
  };
  recent_agent_runs: Array<{
    id: number;
    user_email: string;
    intent: string;
    model: string;
    latency_ms: number;
    status: string;
    created_at: number;
  }>;
  ollama: {
    online: boolean;
    chat_model: string;
    embed_model: string;
  };
  automation?: {
    enabled: boolean;
    interval_seconds: number;
    last_run_at: number | null;
    next_run_at: number | null;
    runs_total: number;
    outlook_mode: string;
    outlook_configured: boolean;
    last_summary?: {
      sla_escalations_created: number;
      lease_tasks_created: number;
      overdue_tasks: number;
      outlook_mode: string;
    } | null;
  };
  telemetry_24h?: {
    hourly: Array<{
      hour_label: string;
      total_events: number;
      alert_events: number;
      ai_queries: number;
      avg_latency_ms: number;
    }>;
    action_breakdown_24h: Array<{ action: string; count: number }>;
    ai_intent_breakdown_24h: Array<{ intent: string; count: number; avg_latency_ms: number }>;
  };
}

interface AuditCheckResult {
  overall: "pass" | "warn" | "fail";
  checked_at: number;
  checks: Array<{ key: string; label: string; status: "pass" | "warn" | "fail"; detail: string }>;
}

interface PentestReport {
  overall: "pass" | "fail";
  total: number;
  passed: number;
  pass_rate: number;
  duration_ms: number;
  checks: Array<{ id: string; title: string; passed: boolean; detail: string }>;
}

const CATEGORIES = ["All", "Governance & Audit", "Department", "Design & UX", "Analytics & Export", "Engineering & Ops"];

export function SystemOpsPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const isSuper = user?.role === "super_admin";

  const [skillCategory, setSkillCategory] = useState("All");
  const [actionFilter, setActionFilter] = useState<string | null>(null);
  const [auditReport, setAuditReport] = useState<AuditCheckResult | null>(null);
  const [pentestReport, setPentestReport] = useState<PentestReport | null>(null);
  const [auditing, setAuditing] = useState(false);
  const [pentesting, setPentesting] = useState(false);
  const [autoBusy, setAutoBusy] = useState(false);
  const [backupNotice, setBackupNotice] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  const overviewQ = useQuery({
    queryKey: ["system-ops-overview"],
    queryFn: () => apiFetch<SystemOpsOverview>("/api/system-ops/overview"),
    refetchInterval: 15_000,
  });

  async function runLiveAudit() {
    setAuditing(true);
    setErrorMsg("");
    try {
      const res = await apiFetch<AuditCheckResult>("/api/system-ops/run-audit", { method: "POST" });
      setAuditReport(res);
      await qc.invalidateQueries({ queryKey: ["system-ops-overview"] });
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Live audit failed.");
    } finally {
      setAuditing(false);
    }
  }

  async function runPentestAudit() {
    setPentesting(true);
    setErrorMsg("");
    setBackupNotice("");
    try {
      const res = await apiFetch<PentestReport>("/api/system-ops/run-pentest", { method: "POST" });
      setPentestReport(res);
      setBackupNotice(`Pentest & Zero-Leak Audit: ${res.passed}/${res.total} checks passed (${res.duration_ms}ms).`);
      await qc.invalidateQueries({ queryKey: ["system-ops-overview"] });
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Pentest audit failed.");
    } finally {
      setPentesting(false);
    }
  }

  async function runAutomationNow() {
    setAutoBusy(true);
    setErrorMsg("");
    setBackupNotice("");
    try {
      const res = await apiFetch<{ summary: { sla_escalations_created: number; lease_tasks_created: number; outlook_mode: string } }>(
        "/api/system-ops/automation/run",
        { method: "POST" },
      );
      setBackupNotice(
        `Automation cycle complete: ${res.summary.sla_escalations_created} SLA task(s), ${res.summary.lease_tasks_created} Lease/Refund task(s) (Outlook: ${res.summary.outlook_mode}).`,
      );
      await qc.invalidateQueries({ queryKey: ["system-ops-overview"] });
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Automation run failed.");
    } finally {
      setAutoBusy(false);
    }
  }

  async function toggleAutomation(nextEnabled: boolean) {
    setAutoBusy(true);
    setErrorMsg("");
    try {
      await apiFetch("/api/system-ops/automation/toggle", {
        method: "PATCH",
        body: JSON.stringify({ enabled: nextEnabled }),
      });
      await qc.invalidateQueries({ queryKey: ["system-ops-overview"] });
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Could not toggle automation.");
    } finally {
      setAutoBusy(false);
    }
  }

  async function triggerHourlyBackup() {
    setBackupNotice("");
    setErrorMsg("");
    try {
      const res = await apiFetch<{ backup: { filename: string; sha256: string } }>("/api/admin/backups", {
        method: "POST",
      });
      setBackupNotice(`Snapshot created: ${res.backup.filename} (SHA-256: ${res.backup.sha256.slice(0, 14)}...)`);
      await qc.invalidateQueries({ queryKey: ["system-ops-overview"] });
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Backup failed.");
    }
  }

  const data = overviewQ.data;
  const sec = data?.security_24h;
  const tel = data?.telemetry_24h;
  const bkp = data?.backup_scheduler;
  const skills = (data?.skills ?? []).filter(
    (s) => skillCategory === "All" || s.category === skillCategory,
  );
  const filteredEvents = (sec?.recent_events ?? []).filter(
    (ev) => !actionFilter || ev.action === actionFilter,
  );
  const syncedTime = overviewQ.dataUpdatedAt
    ? new Date(overviewQ.dataUpdatedAt).toLocaleTimeString()
    : "Connecting...";
  const donutPalette = ["var(--primary)", "var(--accent)", "var(--ok)", "var(--warn)", "var(--danger)", "var(--muted)"];
  const hourly = tel?.hourly ?? [];
  const totalAi24h = hourly.reduce((acc, h) => acc + h.ai_queries, 0);

  const threatBadge =
    sec?.threat_level === "critical"
      ? "badge badge-danger"
      : sec?.threat_level === "elevated"
        ? "badge badge-warn"
        : "badge badge-ok";

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-kicker">24-Hour Security Telemetry, Installed Skills & Backup Guardian</div>
          <h1 className="page-title">Security & AI Operations Monitor</h1>
          <p className="page-subtitle">
            Live 24-hour intrusion & session telemetry, hourly SHA-256 backup scheduling, installed department & audit
            skills, and background agent traces.
          </p>
        </div>

        <div className="row-actions" style={{ flexWrap: "wrap", gap: "0.45rem" }}>
          <span className="badge badge-ok" title="Server-Sent Events real-time telemetry stream">
            <Radio size={12} /> Live 24h Real-Time SSE
          </span>
          <span className="badge badge-info mono tabular">Synced {syncedTime}</span>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => overviewQ.refetch()}
            disabled={overviewQ.isFetching}
          >
            <RefreshCw size={15} /> Refresh Feed
          </button>
          <button type="button" className="btn btn-primary" onClick={runLiveAudit} disabled={auditing}>
            <ShieldCheck size={15} /> {auditing ? "Running Audit..." : "Run Integrity & Security Audit"}
          </button>
          {isSuper && (
            <button type="button" className="btn btn-secondary" onClick={runPentestAudit} disabled={pentesting}>
              <ShieldAlert size={15} /> {pentesting ? "Running Pentest..." : "Run Pentest & Zero-Leak Audit"}
            </button>
          )}
        </div>
      </div>

      {errorMsg && (
        <div
          className="panel"
          role="alert"
          style={{ marginBottom: "1rem", borderColor: "var(--danger-border)", color: "var(--danger)" }}
        >
          {errorMsg}
        </div>
      )}
      {backupNotice && (
        <div className="panel" style={{ marginBottom: "1rem", borderColor: "var(--ok-border)", color: "var(--ok)" }}>
          {backupNotice}
        </div>
      )}

      {auditReport && (
        <section className="panel" style={{ marginBottom: "1.1rem", borderColor: "var(--border-brass)" }}>
          <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.65rem" }}>
            <strong>Live System Audit Results</strong>
            <span className={auditReport.overall === "pass" ? "badge badge-ok" : "badge badge-warn"}>
              Overall: {auditReport.overall.toUpperCase()}
            </span>
          </div>
          <div className="kpi-grid">
            {auditReport.checks.map((c) => (
              <div key={c.key} className="kpi-card">
                <div className="row-actions" style={{ justifyContent: "space-between" }}>
                  <span className="kpi-label">{c.label}</span>
                  <span className={c.status === "pass" ? "badge badge-ok" : "badge badge-warn"}>{c.status}</span>
                </div>
                <div className="kpi-sub" style={{ marginTop: "0.45rem" }}>
                  {c.detail}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {pentestReport && (
        <section className="panel" style={{ marginBottom: "1.1rem", borderColor: pentestReport.overall === "pass" ? "var(--ok-border)" : "var(--danger-border)" }}>
          <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.65rem" }}>
            <strong>OWASP Top 10 &amp; Zero-Leak Penetration Test Scorecard</strong>
            <span className={pentestReport.overall === "pass" ? "badge badge-ok" : "badge badge-danger"}>
              {pentestReport.passed}/{pentestReport.total} Passed ({pentestReport.duration_ms}ms)
            </span>
          </div>
          <div className="kpi-grid">
            {pentestReport.checks.map((c) => (
              <div key={c.id} className="kpi-card">
                <div className="row-actions" style={{ justifyContent: "space-between" }}>
                  <span className="kpi-label">{c.title}</span>
                  <span className={c.passed ? "badge badge-ok" : "badge badge-danger"}>{c.passed ? "PASS" : "FAIL"}</span>
                </div>
                <div className="kpi-sub" style={{ marginTop: "0.45rem" }}>{c.detail}</div>
              </div>
            ))}
          </div>
        </section>
      )}

      <div className="kpi-grid" style={{ marginBottom: "1.1rem" }}>
        <div className="kpi-card">
          <div className="kpi-label">24h Threat Status</div>
          <div className="kpi-value" style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
            <span className={threatBadge}>{sec?.threat_level?.toUpperCase() ?? "LOADING"}</span>
          </div>
          <div className="kpi-sub tabular">
            {sec ? `${sec.failed_logins_24h} failed logins · ${sec.active_sessions_count} active sessions` : "Checking..."}
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">Hourly Backup Guardian</div>
          <div className="kpi-value tabular">{bkp ? `${bkp.total_snapshots} Snapshots` : "—"}</div>
          <div className="kpi-sub">
            {bkp?.enabled ? "Scheduler Active (Every 1h · 24h/7d/4w)" : "Manual Snapshot Mode"}
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">Installed AI Skills</div>
          <div className="kpi-value tabular">{data?.skills_count ?? 0}</div>
          <div className="kpi-sub">Governance, Dept Ops, Export & Anti-Slop</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">Local AI Engine & Vault</div>
          <div className="kpi-value tabular">
            {data?.rag_stats.documents_total ?? 0} Docs · {data?.rag_stats.chunks_total ?? 0} Chunks
          </div>
          <div className="kpi-sub">
            Ollama ({data?.ollama.chat_model ?? "gemma4"}): {data?.ollama.online ? "Online" : "Deterministic Fallback"}
          </div>
        </div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(340px, 1fr))", gap: "1.1rem", marginBottom: "1.1rem" }}>
        <section className="panel" aria-label="24-Hour Security Event Timeline">
          <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.75rem" }}>
            <h2 style={{ margin: 0, fontSize: "1rem" }}>24-Hour Security &amp; Intrusion Pulse</h2>
            <span className="kpi-sub">Hourly SSE stream</span>
          </div>
          <LiveAreaTimelineChart
            labels={hourly.map((h) => h.hour_label)}
            series={[
              { key: "events", label: "Audit Events", color: "var(--accent)", values: hourly.map((h) => h.total_events) },
              { key: "alerts", label: "Failed / Blocked", color: "var(--danger)", values: hourly.map((h) => h.alert_events) },
            ]}
          />
        </section>

        <section className="panel" aria-label="24-Hour AI Copilot Activity">
          <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.75rem" }}>
            <h2 style={{ margin: 0, fontSize: "1rem" }}>24-Hour AI Copilot Queries &amp; Latency</h2>
            <span className="badge badge-info tabular">{totalAi24h} runs / 24h</span>
          </div>
          <LiveAreaTimelineChart
            labels={hourly.map((h) => h.hour_label)}
            series={[
              { key: "ai", label: "AI Queries", color: "var(--primary)", values: hourly.map((h) => h.ai_queries) },
            ]}
          />
        </section>

        <section className="panel" aria-label="24-Hour Audit Action Breakdown">
          <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.75rem" }}>
            <h2 style={{ margin: 0, fontSize: "1rem" }}>24h Audit Action Mix (Click to Filter)</h2>
            {actionFilter && (
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setActionFilter(null)}>
                <FilterX size={12} /> Clear ({actionFilter})
              </button>
            )}
          </div>
          <InteractiveDonutChart
            centerValue={String(sec?.total_events_24h ?? 0)}
            centerLabel="24h Events"
            selectedKey={actionFilter}
            onSelect={(k) => setActionFilter((prev) => (prev === k ? null : k))}
            slices={(tel?.action_breakdown_24h ?? []).map((a, idx) => ({
              key: a.action,
              label: a.action,
              value: a.count,
              color: donutPalette[idx % donutPalette.length],
            }))}
          />
        </section>

        <section className="panel" aria-label="Vault Documents & AI Intents">
          <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.75rem" }}>
            <h2 style={{ margin: 0, fontSize: "1rem" }}>Vault Coverage by Department</h2>
            <span className="kpi-sub">Indexed Markdown + Intents</span>
          </div>
          <ClusteredColumnChart
            primaryLabel="Vault Documents"
            primaryColor="var(--ok)"
            items={(data?.rag_stats.by_department ?? []).slice(0, 6).map((d) => ({
              key: d.department,
              label: d.department,
              primary: d.count,
              primaryText: String(d.count),
            }))}
          />
        </section>
      </div>

      <section className="panel" style={{ marginBottom: "1.1rem" }} aria-label="24-Hour Security Event Feed">
        <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.85rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
            <ShieldAlert size={17} style={{ color: "var(--primary)" }} />
            <h2 style={{ margin: 0, fontSize: "1.02rem" }}>24-Hour Live Security & Audit Stream (Auto-refreshes 15s)</h2>
          </div>
          <div className="row-actions">
            <span className="badge badge-info tabular">24h Events: {sec?.total_events_24h ?? 0}</span>
            <span className="badge badge-warn tabular">RBAC Denials: {sec?.rbac_denials_24h ?? 0}</span>
            <span className="badge badge-ok tabular">Admin Actions: {sec?.admin_actions_24h ?? 0}</span>
          </div>
        </div>

        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Timestamp</th>
                <th>Actor</th>
                <th>Action</th>
                <th>Resource</th>
                <th>Result</th>
                <th>IP</th>
              </tr>
            </thead>
            <tbody>
              {filteredEvents.slice(0, 18).map((ev) => (
                <tr key={ev.id}>
                  <td className="mono tabular">{new Date(ev.ts * 1000).toLocaleString()}</td>
                  <td>{ev.actor_email || "system"}</td>
                  <td className="mono">{ev.action}</td>
                  <td>
                    {ev.resource_type} {ev.resource_id}
                  </td>
                  <td>
                    <span className={ev.result === "ok" ? "badge badge-ok" : "badge badge-danger"}>{ev.result}</span>
                  </td>
                  <td className="mono">{ev.ip || "127.0.0.1"}</td>
                </tr>
              ))}
              {sec && filteredEvents.length === 0 && (
                <tr>
                  <td colSpan={6} style={{ color: "var(--muted)" }}>
                    No audit events recorded yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel" style={{ marginBottom: "1.1rem" }} aria-label="24/7 Automation Watchdog and Outlook Sync">
        <div className="row-actions" style={{ justifyContent: "space-between", flexWrap: "wrap", gap: "0.65rem", marginBottom: "0.75rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
            <Bot size={17} style={{ color: "var(--primary)" }} />
            <h2 style={{ margin: 0, fontSize: "1.02rem" }}>24/7 SLA &amp; Lease Watchdog + Outlook Sync</h2>
            <span className={data?.automation?.enabled ? "badge badge-ok" : "badge badge-warn"}>
              {data?.automation?.enabled ? "Active 24/7" : "Paused"}
            </span>
            <span className="badge badge-info mono">
              {data?.automation?.outlook_configured ? "M365 Graph Live" : "Outlook .ics + Domain Ready"}
            </span>
          </div>
          <div className="row-actions" style={{ gap: "0.45rem" }}>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => void runAutomationNow()} disabled={autoBusy}>
              <Play size={13} /> {autoBusy ? "Running..." : "Run Cycle Now"}
            </button>
            {isSuper && (
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                disabled={autoBusy}
                onClick={() => void toggleAutomation(!(data?.automation?.enabled ?? true))}
              >
                {data?.automation?.enabled ? "Pause Watchdog" : "Resume Watchdog"}
              </button>
            )}
          </div>
        </div>
        <p className="kpi-sub" style={{ margin: 0 }}>
          Interval: every <strong>{Math.round((data?.automation?.interval_seconds ?? 900) / 60)} min</strong> · Cycles completed:{" "}
          <strong className="tabular">{data?.automation?.runs_total ?? 0}</strong> · Last run:{" "}
          {data?.automation?.last_run_at ? new Date(data.automation.last_run_at * 1000).toLocaleTimeString() : "Pending first cycle"}
          {data?.automation?.last_summary
            ? ` · Latest: ${data.automation.last_summary.sla_escalations_created} SLA + ${data.automation.last_summary.lease_tasks_created} Lease/Refund task(s), ${data.automation.last_summary.overdue_tasks} overdue open.`
            : "."}
        </p>
      </section>

      <section className="panel" style={{ marginBottom: "1.1rem" }} aria-label="Hourly Backup & Recovery">
        <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.75rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
            <DatabaseBackup size={17} style={{ color: "var(--primary)" }} />
            <h2 style={{ margin: 0, fontSize: "1.02rem" }}>Hourly Online SQLite Backup & GFS Retention</h2>
          </div>
          {isSuper && (
            <button type="button" className="btn btn-primary" onClick={triggerHourlyBackup}>
              Create Verified Snapshot Now
            </button>
          )}
        </div>
        <p className="kpi-sub" style={{ margin: 0 }}>
          Policy: Keep <strong>{bkp?.keep_hourly ?? 24}</strong> hourly, <strong>{bkp?.keep_daily ?? 7}</strong> daily,
          and <strong>{bkp?.keep_weekly ?? 4}</strong> weekly snapshots verified via SHA-256. Next automated snapshot:{" "}
          {bkp?.next_run_at ? new Date(bkp.next_run_at * 1000).toLocaleTimeString() : "On active server schedule"}.
        </p>
      </section>

      <section className="panel" style={{ marginBottom: "1.1rem" }} aria-label="Installed Skills Registry">
        <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.85rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
            <Cpu size={17} style={{ color: "var(--primary)" }} />
            <h2 style={{ margin: 0, fontSize: "1.02rem" }}>Installed System, Audit & Department Skills</h2>
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem" }}>
            {CATEGORIES.map((cat) => (
              <button
                key={cat}
                type="button"
                className={skillCategory === cat ? "btn btn-primary" : "btn btn-ghost"}
                style={{ padding: "0.32rem 0.65rem", fontSize: "0.78rem" }}
                onClick={() => setSkillCategory(cat)}
              >
                {cat}
              </button>
            ))}
          </div>
        </div>

        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Skill</th>
                <th>Category</th>
                <th>Scope & Guardrails</th>
                <th>Scripts</th>
              </tr>
            </thead>
            <tbody>
              {skills.map((s) => (
                <tr key={s.slug}>
                  <td>
                    <div style={{ display: "flex", alignItems: "center", gap: "0.45rem" }}>
                      <CheckCircle2 size={14} style={{ color: "var(--ok)", flexShrink: 0 }} />
                      <strong className="mono">{s.name}</strong>
                    </div>
                  </td>
                  <td>
                    <span className="badge badge-info">{s.category}</span>
                  </td>
                  <td style={{ color: "var(--muted)", fontSize: "0.85rem" }}>{s.description}</td>
                  <td className="mono">{s.has_scripts ? "Yes" : "Rules"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel" aria-label="Recent Background AI Activity">
        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.75rem" }}>
          <Activity size={17} style={{ color: "var(--primary)" }} />
          <h2 style={{ margin: 0, fontSize: "1.02rem" }}>Recent AI Agent Executions</h2>
        </div>

        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Time</th>
                <th>User</th>
                <th>Intent</th>
                <th>Model</th>
                <th className="tabular">Latency</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {(data?.recent_agent_runs ?? []).map((run) => (
                <tr key={run.id}>
                  <td className="mono tabular">{new Date(run.created_at * 1000).toLocaleTimeString()}</td>
                  <td>{run.user_email}</td>
                  <td className="mono">{run.intent}</td>
                  <td className="mono">{run.model || "deterministic"}</td>
                  <td className="mono tabular">{run.latency_ms} ms</td>
                  <td>
                    <span className={run.status === "ok" ? "badge badge-ok" : "badge badge-warn"}>{run.status}</span>
                  </td>
                </tr>
              ))}
              {(data?.recent_agent_runs ?? []).length === 0 && (
                <tr>
                  <td colSpan={6} style={{ color: "var(--muted)" }}>
                    No Copilot agent runs logged yet.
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
