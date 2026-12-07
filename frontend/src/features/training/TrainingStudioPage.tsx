import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Download, GraduationCap, PlusCircle, X } from "lucide-react";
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

interface StudioOverview {
  pairs: TrainingPair[];
  feedback: Array<{
    id: number;
    rating: number;
    reason: string;
    user_email: string;
    message_excerpt: string;
    created_at: number;
  }>;
  counts: { total: number; approved: number; pending: number };
}

export function TrainingStudioPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canReview = user?.role === "super_admin" || user?.role === "pmo_manager";

  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [dept, setDept] = useState("general");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const studioQ = useQuery({
    queryKey: ["training-studio"],
    queryFn: () => apiFetch<StudioOverview>("/api/training/studio"),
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
        }),
      });
      setQuestion("");
      setAnswer("");
      setNotice("Verified Q&A correction queued for Admin/PMO approval.");
      await qc.invalidateQueries({ queryKey: ["training-studio"] });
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
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Review failed.");
    }
  }

  const data = studioQ.data;

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-kicker">Curated Human-in-the-Loop Learning · Zero Model Collapse</div>
          <h1 className="page-title">AI Training Studio</h1>
          <p className="page-subtitle">
            Teach KEYRA verified Glenmarie answers from staff feedback, index approved facts instantly into RAG memory,
            and export clean ChatML JSONL datasets for offline Qwen2.5 LoRA runs.
          </p>
        </div>

        {canReview && (
          <a className="btn btn-primary" href="/api/training/export.jsonl" download>
            <Download size={15} /> Export LoRA Dataset (.jsonl)
          </a>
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

      <div className="kpi-grid" style={{ marginBottom: "1.1rem" }}>
        <div className="kpi-card">
          <div className="kpi-label">Approved Memory Pairs</div>
          <div className="kpi-value tabular">{data?.counts.approved ?? 0}</div>
          <div className="kpi-sub">Active in RAG + LoRA export</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Pending Review</div>
          <div className="kpi-value tabular">{data?.counts.pending ?? 0}</div>
          <div className="kpi-sub">Awaiting Admin/PMO sign-off</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Staff Copilot Ratings</div>
          <div className="kpi-value tabular">{data?.feedback.length ?? 0}</div>
          <div className="kpi-sub">Recent thumbs up/down signals</div>
        </div>
      </div>

      <section className="panel" style={{ marginBottom: "1.1rem" }} aria-label="Propose Verified Q&A Correction">
        <div style={{ display: "flex", alignItems: "center", gap: "0.45rem", marginBottom: "0.75rem" }}>
          <GraduationCap size={17} style={{ color: "var(--primary)" }} />
          <h2 style={{ margin: 0, fontSize: "1rem" }}>Propose Verified Q&A Training Pair</h2>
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

          <div style={{ display: "flex", justifyContent: "flex-end" }}>
            <button type="submit" className="btn btn-primary" disabled={busy}>
              <PlusCircle size={15} /> {busy ? "Submitting..." : "Submit for Approval"}
            </button>
          </div>
        </form>
      </section>

      <section className="panel" style={{ marginBottom: "1.1rem" }} aria-label="Curated Q&A Pairs">
        <h2 style={{ margin: "0 0 0.75rem", fontSize: "1rem" }}>Curated Knowledge & Fine-Tuning Queue</h2>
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
                          <Check size={13} /> Approve & Index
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
                    No training Q&A pairs submitted yet. Propose one above to train KEYRA safely.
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
