import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Camera, FileSearch, Plus, Trash2, Upload } from "lucide-react";
import { apiFetch, ApiError } from "../../api/client";
import type { AiCard, ConversationSummary, KnowledgeDoc } from "../../types";
import { useAuth } from "../auth/AuthContext";
import { StatusBadge } from "../../components/StatusBadge";
import { InteractiveAiCards } from "../../components/InteractiveAiCards";
import { CopilotPanel, type ChatTurn } from "./CopilotPanel";

export function CopilotPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const isDocManager = ["super_admin", "pmo_manager"].includes(user?.role ?? "");

  const [tab, setTab] = useState<"chat" | "tools" | "kb">("chat");
  const [selectedConvId, setSelectedConvId] = useState<number | null>(null);
  const [panelKey, setPanelKey] = useState(0);
  const [error, setError] = useState("");

  // Lease extractor & photo triage
  const [leaseDraft, setLeaseDraft] = useState<Record<string, unknown> | null>(null);
  const [triageCard, setTriageCard] = useState<AiCard | null>(null);
  const [photoNote, setPhotoNote] = useState("");

  // Doc upload
  const [docFile, setDocFile] = useState<File | null>(null);
  const [docTier, setDocTier] = useState("general");
  const [docDept, setDocDept] = useState("general");

  const convQ = useQuery({
    queryKey: ["copilot-convs"],
    queryFn: () => apiFetch<{ conversations: ConversationSummary[] }>("/api/copilot/conversations"),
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

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-kicker">Agentic Workbench · Hybrid RAG v3</div>
          <h1 className="page-title">KEYRA Agentic Copilot</h1>
          <p className="page-subtitle">Bilingual EN/BM live property queries, metadata-scoped SOP RAG, and Level 2 draft tools</p>
        </div>
        {tab === "chat" && (
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => {
              setSelectedConvId(null);
              setPanelKey((k) => k + 1);
            }}
          >
            <Plus size={15} /> New Chat
          </button>
        )}
      </div>

      {error && <div className="alert-banner" style={{ marginBottom: 16 }}>{error}</div>}

      <div className="tabs" role="tablist">
        <button type="button" className="tab-btn" role="tab" aria-selected={tab === "chat"} onClick={() => setTab("chat")}>
          Copilot Chat
        </button>
        <button type="button" className="tab-btn" role="tab" aria-selected={tab === "tools"} onClick={() => setTab("tools")}>
          PDF Lease Extractor & Defect Photo Triage
        </button>
        <button type="button" className="tab-btn" role="tab" aria-selected={tab === "kb"} onClick={() => setTab("kb")}>
          Knowledge Base ({docsQ.data?.documents.length ?? 0})
        </button>
      </div>

      {tab === "chat" && (
        <div style={{ display: "grid", gridTemplateColumns: "240px minmax(0, 1fr)", gap: 16, minHeight: 520 }}>
          <aside className="panel" style={{ padding: 14, display: "flex", flexDirection: "column", gap: 6 }}>
            <div className="kv-label" style={{ marginBottom: 4 }}>Recent Threads</div>
            {convQ.data?.conversations.map((c) => (
              <div key={c.id} className="row-actions" style={{ gap: "0.25rem", alignItems: "center" }}>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  style={{
                    flex: 1,
                    minWidth: 0,
                    justifyContent: "flex-start",
                    textAlign: "left",
                    background: selectedConvId === c.id ? "var(--surface-2)" : undefined,
                    color: selectedConvId === c.id ? "var(--primary)" : undefined,
                  }}
                  onClick={() => {
                    setSelectedConvId(c.id);
                    setPanelKey((k) => k + 1);
                  }}
                >
                  <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{c.title}</span>
                </button>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  aria-label={`Delete thread ${c.title}`}
                  onClick={() => void deleteThread(c.id)}
                  style={{ flexShrink: 0 }}
                >
                  <Trash2 size={12} />
                </button>
              </div>
            ))}
          </aside>
          <section className="panel" style={{ display: "flex", flexDirection: "column" }}>
            <CopilotPanel
              key={panelKey}
              conversationId={selectedConvId}
              initialTurns={selectedConvId !== null ? convDetailQ.data?.messages : undefined}
              onConversationCreated={(cid) => {
                setSelectedConvId(cid);
                void qc.invalidateQueries({ queryKey: ["copilot-convs"] });
              }}
            />
          </section>
        </div>
      )}

      {tab === "tools" && (
        <div className="form-grid">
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
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          {isDocManager && (
            <section className="panel">
              <h2 style={{ margin: "0 0 10px", fontSize: 16 }}>Upload & Index SOP Document</h2>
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
                  <option value="general">General (All Staff)</option>
                  <option value="department">Department Scoped</option>
                  {user?.role === "super_admin" && <option value="admin_confidential">Admin Confidential</option>}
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
                  <Upload size={15} /> Upload & Index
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
    </div>
  );
}
