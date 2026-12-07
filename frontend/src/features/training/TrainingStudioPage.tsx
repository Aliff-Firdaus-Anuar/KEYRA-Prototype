import { useRef, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Cpu, Download, FileCode2, GraduationCap, Play, PlusCircle, RefreshCw, ThumbsDown, ThumbsUp, X } from "lucide-react";
import { apiFetch, ApiError } from "../../api/client";
import { useAuth } from "../auth/AuthContext";

interface TrainingPair {
  id: number;
  question: string;
  approved_answer: string;
  department: string;
  status: "pending" | "approved" | "rejected";
  submitted_by_name?: string | null;
  reviewed_by_name?: string | null;
  created_at: number;
}

interface FeedbackSignal {
  id: number;
  message_id: number;
  rating: number;
  reason: string;
  user_email: string;
  message_excerpt: string;
  user_question?: string | null;
  created_at: number;
}

interface StudioOverview {
  pairs: TrainingPair[];
  feedback: FeedbackSignal[];
  counts: { total: number; approved: number; pending: number };
}

interface RagStatusResponse {
  engine: string;
  ollama_online: boolean;
  chat_model: string;
  embed_model: string;
  installed_models: string[];
  documents_total: number;
  chunks_total: number;
  embedded_chunks: number;
  training_qa_docs: number;
  cache_entries: number;
}

interface EvalReportResponse {
  total: number;
  passed: number;
  pass_rate: number;
  sop_pass_rate: number;
  rbac_pass_rate: number;
  redteam_pass_rate: number;
  latency_ms: number;
}

export function TrainingStudioPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canReview = user?.role === "super_admin" || user?.role === "pmo_manager";
  const formRef = useRef<HTMLElement | null>(null);

  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [dept, setDept] = useState("general");
  const [autoApprove, setAutoApprove] = useState(true);
  const [busy, setBusy] = useState(false);
  const [benchBusy, setBenchBusy] = useState(false);
  const [reindexBusy, setReindexBusy] = useState(false);
  const [evalReport, setEvalReport] = useState<EvalReportResponse | null>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const studioQ = useQuery({
    queryKey: ["training-studio"],
    queryFn: () => apiFetch<StudioOverview>("/api/training/studio"),
  });
  const ragQ = useQuery({
    queryKey: ["training-rag-status"],
    queryFn: () => apiFetch<RagStatusResponse>("/api/training/rag-status"),
  });

  async function submitPair(e: FormEvent) {
    e.preventDefault();
    if (!question.trim() || !answer.trim()) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await apiFetch("/api/training/pairs", {
        method: "POST",
        body: JSON.stringify({
          question: question.trim(),
          approved_answer: answer.trim(),
          department: dept,
          auto_approve: canReview && autoApprove,
        }),
      });
      setQuestion("");
      setAnswer("");
      setNotice(
        canReview && autoApprove
          ? "Verified Q&A approved and indexed immediately into Advanced Offline RAG v4."
          : "Verified Q&A correction queued for Admin/PMO approval.",
      );
      await qc.invalidateQueries({ queryKey: ["training-studio"] });
      await qc.invalidateQueries({ queryKey: ["training-rag-status"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to submit Q&A correction.");
    } finally {
      setBusy(false);
    }
  }

  async function reviewPair(pairId: number, decision: "approved" | "rejected") {
    setError("");
    setNotice("");
    try {
      await apiFetch(`/api/training/pairs/${pairId}/review`, {
        method: "POST",
        body: JSON.stringify({ decision }),
      });
      setNotice(
        decision === "approved"
          ? `Approved Q&A #${pairId} and indexed immediately into KEYRA's RAG memory.`
          : `Rejected Q&A #${pairId}.`,
      );
      await qc.invalidateQueries({ queryKey: ["training-studio"] });
      await qc.invalidateQueries({ queryKey: ["training-rag-status"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Review failed.");
    }
  }

  async function handleRunEval() {
    setBenchBusy(true);
    setError("");
    setNotice("");
    try {
      const res = await apiFetch<EvalReportResponse>("/api/training/run-eval", { method: "POST" });
      setEvalReport(res);
      setNotice(`Live 18-Case Golden RAG Evaluation completed: ${res.passed}/${res.total} passed (${Math.round(res.pass_rate * 100)}%) in ${res.latency_ms}ms.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to run RAG evaluation.");
    } finally {
      setBenchBusy(false);
    }
  }

  async function handleReindex() {
    setReindexBusy(true);
    setError("");
    setNotice("");
    try {
      const res = await apiFetch<{ chunks_processed: number; chunks_embedded_ollama: number; ollama_online: boolean }>("/api/training/reindex", {
        method: "POST",
      });
      setNotice(
        `Vault re-indexed (${res.chunks_processed} chunks, ${res.chunks_embedded_ollama} vector embeddings refreshed; RAG cache cleared).`,
      );
      await qc.invalidateQueries({ queryKey: ["training-rag-status"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Re-index failed.");
    } finally {
      setReindexBusy(false);
    }
  }

  function promoteFeedback(fb: FeedbackSignal) {
    setQuestion(fb.user_question || "Staff Copilot Follow-Up Query");
    setAnswer(fb.message_excerpt || "");
    formRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  const data = studioQ.data;
  const rag = ragQ.data;

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-kicker">Offline Advanced Hybrid RAG v4 · Curated Learning &amp; Local Model Studio</div>
          <h1 className="page-title">AI Training Studio</h1>
          <p className="page-subtitle">
            Run 100% offline RRF + char-trigram + MMR retrieval, benchmark all 18 Golden RAG cases, teach KEYRA verified
            answers with instant memory promotion, and export local Ollama Modelfiles or LoRA JSONL datasets.
          </p>
        </div>

        {canReview && (
          <div className="row-actions" style={{ flexWrap: "wrap", gap: "0.45rem" }}>
            <a className="btn btn-secondary" href="/api/training/modelfile" download>
              <FileCode2 size={15} /> Ollama Modelfile
            </a>
            <a className="btn btn-primary" href="/api/training/export.jsonl" download>
              <Download size={15} /> Export LoRA Dataset (.jsonl)
            </a>
          </div>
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

      <section className="panel" style={{ marginBottom: "1.1rem" }} aria-label="Offline Advanced RAG & Local Model Workbench">
        <div className="row-actions" style={{ justifyContent: "space-between", flexWrap: "wrap", gap: "0.75rem", marginBottom: "0.85rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.55rem", flexWrap: "wrap" }}>
            <Cpu size={17} style={{ color: "var(--primary)" }} />
            <h2 style={{ margin: 0, fontSize: "1rem" }}>Offline Advanced RAG &amp; Local Model Workbench</h2>
            <span className="badge badge-info mono">
              {rag?.engine === "hybrid_rrf_ollama" ? "Hybrid RRF + Ollama Vectors" : "Offline Advanced RAG v4 (RRF + Trigram + MMR)"}
            </span>
            <span className={rag?.ollama_online ? "badge badge-ok" : "badge badge-warn"}>
              {rag?.ollama_online ? `Ollama Online (${rag.chat_model})` : "Offline Deterministic Engine Active"}
            </span>
          </div>

          {canReview && (
            <div className="row-actions" style={{ flexWrap: "wrap", gap: "0.45rem" }}>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => void handleReindex()} disabled={reindexBusy}>
                <RefreshCw size={13} /> {reindexBusy ? "Re-Indexing..." : "Re-Index Vault & Clear Cache"}
              </button>
              <button type="button" className="btn btn-primary btn-sm" onClick={() => void handleRunEval()} disabled={benchBusy}>
                <Play size={13} /> {benchBusy ? "Evaluating 18 Cases..." : "Run 18-Case RAG Eval"}
              </button>
            </div>
          )}
        </div>

        <div className="kpi-grid">
          <div className="kpi-card">
            <div className="kpi-label">Indexed Corpus</div>
            <div className="kpi-value tabular">{rag?.documents_total ?? 0} Docs</div>
            <div className="kpi-sub">{rag?.chunks_total ?? 0} chunks · {rag?.embedded_chunks ?? 0} dense vectors</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Curated Q&amp;A Memory</div>
            <div className="kpi-value tabular">{data?.counts.approved ?? 0} Pairs</div>
            <div className="kpi-sub">{data?.counts.pending ?? 0} pending review · {rag?.cache_entries ?? 0} cached answers</div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Local Model Targets</div>
            <div className="kpi-value mono" style={{ fontSize: "1.15rem" }}>{rag?.chat_model ?? "gemma4:e2b"}</div>
            <div className="kpi-sub">
              {rag?.installed_models.length ? `Detected: ${rag.installed_models.join(", ")}` : `Embed target: ${rag?.embed_model ?? "bge-m3"} (RM 0 cloud)`}
            </div>
          </div>
        </div>

        {evalReport && (
          <div
            style={{
              marginTop: "0.85rem",
              padding: "0.8rem 0.95rem",
              borderRadius: "var(--radius-sm)",
              border: "1px solid var(--border-brass)",
              background: "var(--primary-soft)",
              display: "flex",
              flexWrap: "wrap",
              gap: "0.9rem",
              alignItems: "center",
              justifyContent: "space-between",
            }}
          >
            <div>
              <strong>Live Golden RAG Benchmark:</strong>{" "}
              <span className="tabular">{evalReport.passed}/{evalReport.total} passed ({Math.round(evalReport.pass_rate * 100)}%)</span>
              <span className="kpi-sub tabular" style={{ marginLeft: "0.65rem" }}>({evalReport.latency_ms}ms)</span>
            </div>
            <div className="row-actions" style={{ gap: "0.45rem", flexWrap: "wrap" }}>
              <span className="badge badge-ok tabular">SOP: {Math.round(evalReport.sop_pass_rate * 100)}%</span>
              <span className="badge badge-ok tabular">RBAC: {Math.round(evalReport.rbac_pass_rate * 100)}%</span>
              <span className="badge badge-ok tabular">Red-Team: {Math.round(evalReport.redteam_pass_rate * 100)}%</span>
            </div>
          </div>
        )}
      </section>

      <section ref={formRef} className="panel" style={{ marginBottom: "1.1rem" }} aria-label="Propose Verified Q&A Correction">
        <div style={{ display: "flex", alignItems: "center", gap: "0.45rem", marginBottom: "0.75rem" }}>
          <GraduationCap size={17} style={{ color: "var(--primary)" }} />
          <h2 style={{ margin: 0, fontSize: "1rem" }}>Propose Verified Q&amp;A Training Pair</h2>
        </div>

        <form onSubmit={submitPair} style={{ display: "flex", flexDirection: "column", gap: "0.65rem" }}>
          <div style={{ display: "grid", gridTemplateColumns: "minmax(220px, 1fr) 180px", gap: "0.6rem" }}>
            <input
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Staff or tenant question (e.g. What is the B2 EV charger booking deposit?)"
              required
            />
            <select aria-label="Department scope" value={dept} onChange={(e) => setDept(e.target.value)}>
              <option value="general">General (All Staff)</option>
              <option value="pmo">PMO</option>
              <option value="finance">Finance</option>
              <option value="leasing">Leasing</option>
              <option value="maintenance">Maintenance</option>
              <option value="hr">HR</option>
              <option value="sales">Sales</option>
              <option value="it">IT</option>
              <option value="project">Project</option>
            </select>
          </div>

          <textarea
            rows={3}
            value={answer}
            onChange={(e) => setAnswer(e.target.value)}
            placeholder="Exact verified policy answer with section reference..."
            required
          />

          <div className="row-actions" style={{ justifyContent: "space-between", flexWrap: "wrap", gap: "0.65rem" }}>
            {canReview ? (
              <label style={{ display: "inline-flex", alignItems: "center", gap: "0.45rem", fontSize: "0.84rem", cursor: "pointer" }}>
                <input type="checkbox" checked={autoApprove} onChange={(e) => setAutoApprove(e.target.checked)} />
                <span>Approve &amp; index into RAG v4 immediately</span>
              </label>
            ) : (
              <span style={{ fontSize: "0.8rem", color: "var(--muted)" }}>Reviewed by Admin/PMO before entering shared memory.</span>
            )}
            <button type="submit" className="btn btn-primary" disabled={busy}>
              <PlusCircle size={15} /> {busy ? "Submitting..." : canReview && autoApprove ? "Train & Index Now" : "Submit for Approval"}
            </button>
          </div>
        </form>
      </section>

      <section className="panel" style={{ marginBottom: "1.1rem" }} aria-label="Curated Q&A Pairs">
        <h2 style={{ margin: "0 0 0.75rem", fontSize: "1rem" }}>Curated Knowledge &amp; Fine-Tuning Queue</h2>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Question</th>
                <th>Verified Answer</th>
                <th>Dept</th>
                <th>Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {(data?.pairs ?? []).map((p) => (
                <tr key={p.id}>
                  <td style={{ fontWeight: 600 }}>{p.question}</td>
                  <td style={{ fontSize: "0.86rem" }}>{p.approved_answer}</td>
                  <td className="mono">{p.department}</td>
                  <td>
                    <span className={p.status === "approved" ? "badge badge-ok" : p.status === "rejected" ? "badge badge-danger" : "badge badge-warn"}>
                      {p.status}
                    </span>
                  </td>
                  <td>
                    {canReview && p.status === "pending" ? (
                      <div className="row-actions">
                        <button type="button" className="btn btn-primary btn-sm" onClick={() => reviewPair(p.id, "approved")}>
                          <Check size={13} /> Approve &amp; Index
                        </button>
                        <button type="button" className="btn btn-ghost btn-sm" onClick={() => reviewPair(p.id, "rejected")}>
                          <X size={13} /> Reject
                        </button>
                      </div>
                    ) : (
                      <span style={{ color: "var(--muted)", fontSize: "0.8rem" }}>{p.reviewed_by_name || p.submitted_by_name || "Reviewed"}</span>
                    )}
                  </td>
                </tr>
              ))}
              {(data?.pairs ?? []).length === 0 && (
                <tr>
                  <td colSpan={5} style={{ color: "var(--muted)" }}>
                    No training Q&amp;A pairs submitted yet. Propose one above to train KEYRA safely.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel" aria-label="Recent Staff Feedback Signals">
        <h2 style={{ margin: "0 0 0.75rem", fontSize: "1rem" }}>Recent Staff Copilot Feedback ({data?.feedback.length ?? 0})</h2>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Rating</th>
                <th>Staff</th>
                <th>Question / Copilot Reply</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {(data?.feedback ?? []).map((fb) => (
                <tr key={fb.id}>
                  <td>
                    <span className={fb.rating > 0 ? "badge badge-ok" : "badge badge-danger"}>
                      {fb.rating > 0 ? <ThumbsUp size={11} /> : <ThumbsDown size={11} />}
                      {fb.rating > 0 ? "Helpful" : "Needs Fix"}
                    </span>
                  </td>
                  <td className="mono" style={{ fontSize: "0.8rem" }}>{fb.user_email}</td>
                  <td style={{ fontSize: "0.84rem" }}>
                    {fb.user_question && <div style={{ fontWeight: 600 }}>Q: {fb.user_question}</div>}
                    <div style={{ color: "var(--muted)" }}>{fb.message_excerpt.slice(0, 180)}</div>
                  </td>
                  <td>
                    <button type="button" className="btn btn-secondary btn-sm" onClick={() => promoteFeedback(fb)}>
                      <GraduationCap size={13} /> Fix &amp; Train
                    </button>
                  </td>
                </tr>
              ))}
              {(data?.feedback ?? []).length === 0 && (
                <tr>
                  <td colSpan={4} style={{ color: "var(--muted)" }}>
                    No Copilot ratings recorded yet. Rate answers in Copilot Chat to surface improvements here.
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
