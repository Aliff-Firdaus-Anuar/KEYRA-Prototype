import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Bot, CheckCircle2, Crosshair, Radio, RefreshCw, ShieldAlert, XCircle } from "lucide-react";
import { apiFetch, ApiError, formatDateTimeDMY } from "../../api/client";

interface DiagnosticProbe {
  specialist_role: string;
  specialist_name: string;
  status: "pass" | "warn" | "fail";
  headline: string;
  findings: string[];
}

interface DiagnosticsReport {
  overall: "pass" | "warn" | "fail";
  checked_at: number;
  summary_counts: { pass: number; warn: number; fail: number };
  probes: DiagnosticProbe[];
}

interface MissionSummary {
  id: number;
  title: string;
  prompt: string;
  status: "deliberating" | "awaiting_approval" | "approved" | "rejected";
  decision_summary: string;
  requested_by_name?: string | null;
  approved_by_name?: string | null;
  message_count: number;
  created_at: number;
}

interface MissionMessage {
  id: number;
  agent_role: string;
  agent_name: string;
  stance: string;
  content: string;
  created_at: number;
}

interface TelegramFeed {
  configured: boolean;
  admin_chat_count: number;
  dispatches: Array<{
    id: number;
    event_kind: string;
    severity: string;
    redacted_message: string;
    delivered: number;
    status_note: string;
    created_at: number;
  }>;
}

export function WarRoomPage() {
  const qc = useQueryClient();

  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [title, setTitle] = useState("");
  const [prompt, setPrompt] = useState("");
  const [decisionNote, setDecisionNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const missionsQ = useQuery({
    queryKey: ["war-room-missions"],
    queryFn: () => apiFetch<{ missions: MissionSummary[] }>("/api/war-room/missions"),
  });
  const missions = missionsQ.data?.missions ?? [];
  const activeId = selectedId ?? missions[0]?.id ?? null;

  const detailQ = useQuery({
    queryKey: ["war-room-detail", activeId],
    queryFn: () => apiFetch<{ mission: MissionSummary; messages: MissionMessage[] }>(`/api/war-room/missions/${activeId}`),
    enabled: activeId !== null,
  });

  const diagQ = useQuery({
    queryKey: ["war-room-diagnostics"],
    queryFn: () => apiFetch<DiagnosticsReport>("/api/war-room/diagnostics"),
  });

  const telegramQ = useQuery({
    queryKey: ["war-room-telegram"],
    queryFn: () => apiFetch<TelegramFeed>("/api/war-room/telegram"),
  });

  async function launchMission(e: FormEvent) {
    e.preventDefault();
    if (!title.trim() || !prompt.trim()) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const res = await apiFetch<{ mission: MissionSummary }>("/api/war-room/missions", {
        method: "POST",
        body: JSON.stringify({ title: title.trim(), prompt: prompt.trim() }),
      });
      setSelectedId(res.mission.id);
      setTitle("");
      setPrompt("");
      setNotice(`Mission #${res.mission.id} reviewed by all 6 AI specialists and awaiting your sign-off.`);
      await qc.invalidateQueries({ queryKey: ["war-room-missions"] });
      await qc.invalidateQueries({ queryKey: ["war-room-telegram"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to run specialist team review.");
    } finally {
      setBusy(false);
    }
  }

  async function decideMission(decision: "approved" | "rejected") {
    if (!activeId) return;
    setBusy(true);
    setError("");
    try {
      await apiFetch(`/api/war-room/missions/${activeId}/decide`, {
        method: "POST",
        body: JSON.stringify({ decision, note: decisionNote.trim() }),
      });
      setDecisionNote("");
      await qc.invalidateQueries({ queryKey: ["war-room-detail", activeId] });
      await qc.invalidateQueries({ queryKey: ["war-room-missions"] });
      await qc.invalidateQueries({ queryKey: ["war-room-telegram"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to record decision.");
    } finally {
      setBusy(false);
    }
  }

  const activeMission = detailQ.data?.mission;
  const messages = detailQ.data?.messages ?? [];
  const diag = diagQ.data;
  const tg = telegramQ.data;
  const awaitingCount = missions.filter((m) => m.status === "awaiting_approval").length;
  const approvedCount = missions.filter((m) => m.status === "approved").length;

  function statusBadgeClass(st: string) {
    if (st === "pass") return "badge badge-ok";
    if (st === "fail") return "badge badge-danger";
    return "badge badge-warn";
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-kicker">6-Specialist AI Engineering Team · HITL Gate · Mission Control</div>
          <h1 className="page-title">AI Engineering War Room</h1>
          <p className="page-subtitle">
            Assign work to KEYRA&apos;s Solution Architect, Developer, AI Engineer, QA Tester, Debugger, and
            Cybersecurity Auditor on one page with mandatory Admin sign-off.
          </p>
          <div className="row-actions" style={{ marginTop: "0.65rem", gap: "0.45rem", flexWrap: "wrap" }}>
            <span className="badge badge-info"><Radio size={12} /> Live</span>
            {diag && <span className={statusBadgeClass(diag.overall)}>Diagnostics: {diag.overall.toUpperCase()}</span>}
            <span className={tg?.configured ? "badge badge-ok" : "badge badge-info"}>
              {tg?.configured ? `Telegram linked (${tg.admin_chat_count})` : "Telegram ledger local"}
            </span>
            <span className={awaitingCount > 0 ? "badge badge-warn" : "badge badge-ok"}>
              {awaitingCount} awaiting approval
            </span>
          </div>
        </div>
      </div>

      <section className="kpi-grid" aria-label="War Room command metrics" style={{ marginBottom: "1.1rem" }}>
        <div className="kpi-card">
          <div className="kpi-label"><Crosshair size={12} style={{ verticalAlign: "-2px" }} /> Diagnostics</div>
          <div className="kpi-value" style={{ fontSize: "1.25rem", color: diag?.overall === "pass" ? "var(--ok)" : diag?.overall === "fail" ? "var(--danger)" : "var(--warning)" }}>
            {diag ? diag.overall.toUpperCase() : "—"}
          </div>
          <div className="kpi-sub tabular">
            {diag ? `${diag.summary_counts.pass} pass · ${diag.summary_counts.warn} warn · ${diag.summary_counts.fail} fail` : "Scanning specialists…"}
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Missions</div>
          <div className="kpi-value tabular">{missions.length}</div>
          <div className="kpi-sub">{approvedCount} approved · {missions.filter((m) => m.status === "rejected").length} rejected</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Awaiting your sign-off</div>
          <div className="kpi-value tabular" style={{ color: awaitingCount > 0 ? "var(--warning)" : undefined }}>{awaitingCount}</div>
          <div className="kpi-sub">HITL gate — nothing executes without Admin approval</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Dispatches logged</div>
          <div className="kpi-value tabular">{tg?.dispatches.length ?? 0}</div>
          <div className="kpi-sub">PDPA-redacted ops notifications</div>
        </div>
      </section>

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

      <section className="panel" style={{ marginBottom: "1.1rem" }} aria-label="Live 6-Specialist Engineering Diagnostics">
        <div className="row-actions" style={{ justifyContent: "space-between", flexWrap: "wrap", gap: "0.75rem", marginBottom: "0.85rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.55rem", flexWrap: "wrap" }}>
            <Activity size={17} style={{ color: "var(--primary)" }} />
            <h2 style={{ margin: 0, fontSize: "1rem" }}>Live 6-Specialist Engineering Diagnostics</h2>
            {diag && (
              <>
                <span className={statusBadgeClass(diag.overall)}>Overall: {diag.overall.toUpperCase()}</span>
                <span className="kpi-sub tabular">
                  {diag.summary_counts.pass} pass · {diag.summary_counts.warn} warn · {diag.summary_counts.fail} fail
                </span>
              </>
            )}
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => void diagQ.refetch()}
            disabled={diagQ.isFetching}
          >
            <RefreshCw size={13} /> {diagQ.isFetching ? "Scanning..." : "Run Live Scan"}
          </button>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "0.75rem" }}>
          {(diag?.probes ?? []).map((probe) => (
            <article
              key={probe.specialist_role}
              style={{
                padding: "0.85rem",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border)",
                background: "var(--bg-elevated)",
                display: "flex",
                flexDirection: "column",
                gap: "0.42rem",
              }}
            >
              <div className="row-actions" style={{ justifyContent: "space-between", gap: "0.4rem" }}>
                <strong style={{ fontSize: "0.86rem", color: "var(--text-strong)", display: "inline-flex", alignItems: "center", gap: "0.4rem" }}>
                  <span
                    aria-hidden="true"
                    style={{
                      width: 8,
                      height: 8,
                      borderRadius: "50%",
                      display: "inline-block",
                      background: probe.status === "pass" ? "var(--ok)" : probe.status === "fail" ? "var(--danger)" : "var(--warning)",
                    }}
                  />
                  {probe.specialist_name}
                </strong>
                <span className={statusBadgeClass(probe.status)}>{probe.status}</span>
              </div>
              <div className="mono" style={{ fontSize: "0.76rem", color: "var(--primary)" }}>
                {probe.headline}
              </div>
              <ul style={{ margin: "0.15rem 0 0", paddingLeft: "1.05rem", fontSize: "0.8rem", color: "var(--muted)", lineHeight: 1.45 }}>
                {probe.findings.map((f, idx) => (
                  <li key={idx}>{f}</li>
                ))}
              </ul>
            </article>
          ))}
        </div>
      </section>

      <section className="panel" style={{ marginBottom: "1.1rem" }} aria-label="Assign Mission to AI Team">
        <h2 style={{ margin: "0 0 0.75rem", fontSize: "1rem" }}>Assign Task to 6-Agent AI Engineering Team</h2>
        <form onSubmit={launchMission} style={{ display: "flex", flexDirection: "column", gap: "0.65rem" }}>
          <input
            type="text"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Mission title (e.g. Harden Finance Deposit Export & Check 24h Auth Anomalies)"
            required
          />
          <textarea
            rows={2}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Describe what you want Architect, Dev, AI Engineer, QA, Debugger & Cybersecurity to evaluate..."
            required
          />
          <div style={{ display: "flex", justifyContent: "flex-end" }}>
            <button type="submit" className="btn btn-primary" disabled={busy}>
              <Bot size={15} /> {busy ? "Convening Specialists..." : "Run 6-Agent Deliberation"}
            </button>
          </div>
        </form>
      </section>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "minmax(250px, 0.34fr) minmax(0, 1fr)",
          gap: "1.1rem",
          alignItems: "start",
          marginBottom: "1.1rem",
        }}
      >
        <aside className="panel" aria-label="Recent Missions">
          <div className="kpi-label" style={{ marginBottom: "0.7rem" }}>
            Mission Board ({missions.length})
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: "0.45rem" }}>
            {missions.map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => setSelectedId(m.id)}
                style={{
                  textAlign: "left",
                  padding: "0.72rem",
                  borderRadius: "var(--radius-sm)",
                  border: m.id === activeId ? "1px solid var(--border-brass)" : "1px solid var(--border)",
                  borderLeft: `3px solid ${m.status === "approved" ? "var(--ok)" : m.status === "rejected" ? "var(--danger)" : "var(--warning)"}`,
                  background: m.id === activeId ? "var(--primary-soft)" : "var(--bg-elevated)",
                  cursor: "pointer",
                }}
              >
                <div className="row-actions" style={{ justifyContent: "space-between", gap: "0.4rem" }}>
                  <strong style={{ fontSize: "0.86rem" }}>#{m.id} {m.title}</strong>
                </div>
                <div className="row-actions" style={{ marginTop: "0.3rem", justifyContent: "space-between" }}>
                  <span className={m.status === "approved" ? "badge badge-ok" : m.status === "rejected" ? "badge badge-danger" : "badge badge-warn"}>
                    {m.status}
                  </span>
                  <span className="kpi-sub tabular">{m.message_count} reviews</span>
                </div>
              </button>
            ))}
            {missions.length === 0 && (
              <p style={{ margin: 0, color: "var(--muted)", fontSize: "0.85rem" }}>
                No missions yet. Submit your first architectural or security review task above.
              </p>
            )}
          </div>
        </aside>

        <section className="panel" aria-label="Specialist Deliberation Thread">
          {!activeMission && (
            <p style={{ margin: 0, color: "var(--muted)" }}>Select or launch a mission to inspect specialist reviews.</p>
          )}
          {activeMission && (
            <>
              <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.75rem" }}>
                <div>
                  <h2 style={{ margin: 0, fontSize: "1.12rem" }}>#{activeMission.id} · {activeMission.title}</h2>
                  <p style={{ margin: "0.25rem 0 0", color: "var(--muted)", fontSize: "0.88rem" }}>{activeMission.prompt}</p>
                  <p className="kpi-sub tabular" style={{ margin: "0.3rem 0 0" }}>
                    {messages.length} specialist reviews
                    {activeMission.requested_by_name ? ` · requested by ${activeMission.requested_by_name}` : ""}
                    {activeMission.approved_by_name ? ` · decided by ${activeMission.approved_by_name}` : ""}
                  </p>
                </div>
                <span className={activeMission.status === "approved" ? "badge badge-ok" : activeMission.status === "rejected" ? "badge badge-danger" : "badge badge-warn"}>
                  {activeMission.status}
                </span>
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: "0.75rem", marginBottom: "1rem" }}>
                {messages.map((msg) => (
                  <article
                    key={msg.id}
                    style={{
                      padding: "0.85rem",
                      borderRadius: "var(--radius-sm)",
                      border: "1px solid var(--border)",
                      borderLeft: "3px solid var(--primary)",
                      background: "var(--bg-elevated)",
                    }}
                  >
                    <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.4rem" }}>
                      <strong style={{ fontSize: "0.86rem", color: "var(--primary)" }}>{msg.agent_name}</strong>
                      <span className="badge badge-info">{msg.stance}</span>
                    </div>
                    <p style={{ margin: 0, fontSize: "0.84rem", lineHeight: 1.5 }}>{msg.content}</p>
                  </article>
                ))}
              </div>

              <div
                style={{
                  padding: "0.85rem 1rem",
                  borderRadius: "var(--radius-sm)",
                  border: "1px solid var(--border-brass)",
                  background: "var(--primary-soft)",
                }}
              >
                <div style={{ fontSize: "0.84rem", marginBottom: "0.6rem" }}>
                  <strong>Summary Decision Gate:</strong> {activeMission.decision_summary}
                </div>
                {activeMission.status === "awaiting_approval" && (
                  <div className="row-actions" style={{ flexWrap: "wrap", gap: "0.55rem" }}>
                    <input
                      type="text"
                      value={decisionNote}
                      onChange={(e) => setDecisionNote(e.target.value)}
                      placeholder="Optional approval/rejection note..."
                      style={{ flex: 1, minWidth: "14rem" }}
                    />
                    <button type="button" className="btn btn-primary" disabled={busy} onClick={() => decideMission("approved")}>
                      <CheckCircle2 size={14} /> Approve Plan
                    </button>
                    <button type="button" className="btn btn-danger" disabled={busy} onClick={() => decideMission("rejected")}>
                      <XCircle size={14} /> Reject
                    </button>
                  </div>
                )}
              </div>
            </>
          )}
        </section>
      </div>

      <section className="panel" aria-label="PDPA-Redacted Admin Telegram Feed">
        <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.75rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.45rem" }}>
            <ShieldAlert size={16} style={{ color: "var(--primary)" }} />
            <h2 style={{ margin: 0, fontSize: "1rem" }}>PDPA-Redacted Admin Telegram Feed</h2>
          </div>
          <span className={tg?.configured ? "badge badge-ok" : "badge badge-info"}>
            {tg?.configured ? `Connected (${tg.admin_chat_count} admin chats)` : "Local Audit Ledger Ready"}
          </span>
        </div>

        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Time</th>
                <th>Event</th>
                <th>Severity</th>
                <th>Redacted Dispatch</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {(tg?.dispatches ?? []).map((d) => (
                <tr key={d.id}>
                  <td className="mono tabular">{formatDateTimeDMY(d.created_at)}</td>
                  <td className="mono">{d.event_kind}</td>
                  <td>
                    <span className={d.severity === "warn" ? "badge badge-warn" : "badge badge-info"}>{d.severity}</span>
                  </td>
                  <td>{d.redacted_message}</td>
                  <td style={{ color: "var(--muted)", fontSize: "0.8rem" }}>{d.status_note}</td>
                </tr>
              ))}
              {(tg?.dispatches ?? []).length === 0 && (
                <tr>
                  <td colSpan={5} style={{ color: "var(--muted)" }}>
                    No Telegram alerts dispatched yet. PDPA identifiers (NRIC, bank accounts, tokens) are redacted
                    automatically before dispatch.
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
