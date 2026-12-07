import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Bell, Check, Copy, ExternalLink, X } from "lucide-react";
import { apiFetch } from "../api/client";

export interface ProactiveAlert {
  id: string;
  kind: string;
  severity: "critical" | "warning" | "info";
  title: string;
  detail: string;
  route: string;
  action_label: string;
  wa_message_en?: string;
  wa_message_ms?: string;
  wa_url_en?: string;
  wa_url_ms?: string;
}

export interface AlertsFeedResponse {
  counts: { critical: number; warning: number; info: number; total: number };
  alerts: ProactiveAlert[];
}

export function AlertCenterDrawer({ open, onClose }: { open: boolean; onClose: () => void }) {
  const navigate = useNavigate();
  const [filter, setFilter] = useState<"all" | "critical" | "warning" | "info">("all");
  const [copiedId, setCopiedId] = useState<string>("");

  const alertsQ = useQuery({
    queryKey: ["proactive-alerts"],
    queryFn: () => apiFetch<AlertsFeedResponse>("/api/alerts/feed"),
    enabled: open,
    staleTime: 15_000,
  });

  if (!open) return null;

  const items = (alertsQ.data?.alerts ?? []).filter((a) => filter === "all" || a.severity === filter);
  const counts = alertsQ.data?.counts ?? { critical: 0, warning: 0, info: 0, total: 0 };

  async function copyMsg(id: string, msg: string) {
    await navigator.clipboard.writeText(msg);
    setCopiedId(id);
    window.setTimeout(() => setCopiedId(""), 2000);
  }

  return (
    <div className="overlay" onClick={onClose}>
      <aside
        className="drawer"
        role="dialog"
        aria-modal="true"
        aria-label="Proactive Alert Center"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="modal-header">
          <div>
            <div className="brand-eyebrow">Proactive Operations Radar</div>
            <h2 className="modal-title" style={{ marginTop: "0.2rem" }}>
              Alert Center ({counts.total})
            </h2>
          </div>
          <button type="button" className="btn btn-ghost btn-sm" onClick={onClose} aria-label="Close Alert Center">
            <X size={18} />
          </button>
        </div>

        <div className="segmented" role="tablist" aria-label="Filter alerts by severity">
          {(["all", "critical", "warning", "info"] as const).map((sev) => (
            <button
              key={sev}
              type="button"
              aria-pressed={filter === sev}
              onClick={() => setFilter(sev)}
              style={{ textTransform: "capitalize" }}
            >
              {sev} ({sev === "all" ? counts.total : counts[sev]})
            </button>
          ))}
        </div>

        {alertsQ.isLoading && <div style={{ color: "var(--muted)" }}>Scanning live SLAs, arrears & leases...</div>}

        <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
          {items.length === 0 && !alertsQ.isLoading ? (
            <div className="ai-card" data-tone="ok">
              <div className="row-actions">
                <Bell size={15} style={{ color: "var(--ok)" }} />
                <strong>All Clear</strong>
              </div>
              <span style={{ fontSize: "0.85rem", color: "var(--muted)" }}>
                Zero alerts matching this severity filter.
              </span>
            </div>
          ) : (
            items.map((al) => {
              const tone = al.severity === "critical" ? "danger" : al.severity === "warning" ? "warn" : "sky";
              return (
                <div key={al.id} className="ai-card" data-tone={tone}>
                  <div className="row-actions" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
                    <div style={{ display: "flex", gap: "0.45rem", alignItems: "center" }}>
                      <AlertTriangle
                        size={14}
                        style={{ color: al.severity === "critical" ? "var(--danger)" : al.severity === "warning" ? "var(--warn)" : "var(--accent)", flexShrink: 0 }}
                      />
                      <strong style={{ fontSize: "0.88rem", color: "var(--text-strong)" }}>{al.title}</strong>
                    </div>
                    <span className={`badge badge-${al.severity === "critical" ? "danger" : al.severity === "warning" ? "warn" : "info"}`}>
                      {al.severity}
                    </span>
                  </div>

                  <p style={{ margin: 0, fontSize: "0.82rem", color: "var(--muted)" }}>{al.detail}</p>

                  <div className="row-actions" style={{ marginTop: "0.2rem" }}>
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      onClick={() => {
                        onClose();
                        navigate(al.route);
                      }}
                    >
                      {al.action_label}
                    </button>

                    {al.wa_url_en && (
                      <a
                        href={al.wa_url_en}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="btn btn-sm"
                      >
                        <ExternalLink size={12} /> WhatsApp EN
                      </a>
                    )}
                    {al.wa_url_ms && (
                      <a
                        href={al.wa_url_ms}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="btn btn-sm"
                      >
                        <ExternalLink size={12} /> WhatsApp BM
                      </a>
                    )}
                    {al.wa_message_en && (
                      <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        onClick={() => void copyMsg(al.id, al.wa_message_en!)}
                      >
                        {copiedId === al.id ? <Check size={12} /> : <Copy size={12} />}
                        {copiedId === al.id ? "Copied" : "Copy"}
                      </button>
                    )}
                  </div>
                </div>
              );
            })
          )}
        </div>
      </aside>
    </div>
  );
}
