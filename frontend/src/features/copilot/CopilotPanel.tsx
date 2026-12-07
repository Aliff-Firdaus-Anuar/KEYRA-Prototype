import { useEffect, useRef, useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { Check, Copy, Cpu, GraduationCap, Mic, MicOff, RotateCcw, Send, Sparkles, Terminal, ThumbsDown, ThumbsUp, Wrench } from "lucide-react";
import { apiFetch, ApiError } from "../../api/client";
import type { AgentStep, AiCard, CopilotChatResponse, RagSource } from "../../types";
import { useAuth } from "../auth/AuthContext";
import { InteractiveAiCards } from "../../components/InteractiveAiCards";
import { RichMarkdown } from "../../components/RichMarkdown";

export interface ChatTurn {
  id?: number;
  role: "user" | "assistant";
  content: string;
  cards?: AiCard[];
  sources?: RagSource[];
  abstained?: boolean;
  cache_hit?: boolean;
  rag_engine?: string;
  contextualized?: boolean;
  agent_steps?: AgentStep[];
  follow_ups?: string[];
}

interface CapabilitiesResponse {
  rag_engine: string;
  ollama_online: boolean;
  chat_model: string;
  documents_total: number;
  chunks_total: number;
  approved_training_pairs: number;
  mcp_tools: Array<{ name: string; scope: string; description: string; sample_prompt: string }>;
  slash_commands: Array<{ cmd: string; label: string; example: string }>;
}

const STARTER_PROMPTS = [
  { title: "Portfolio KPIs", prompt: "/kpi" },
  { title: "Escrow & Arrears", prompt: "Unit A-08-02 deposit refund & arrears" },
  { title: "BM Emergency Triage", prompt: "Paip bocor Unit A-12-03" },
  { title: "Fire & Lift SOP", prompt: "Where are the fire assembly points and lift entrapment procedure?" },
];

export function CopilotPanel({
  conversationId,
  onConversationCreated,
  initialTurns,
}: {
  conversationId: number | null;
  onConversationCreated?: (id: number) => void;
  initialTurns?: ChatTurn[];
}) {
  const { user } = useAuth();
  const canAutoTrain = user?.role === "super_admin" || user?.role === "pmo_manager";

  const [turns, setTurns] = useState<ChatTurn[]>(initialTurns ?? []);
  const [activeConvId, setActiveConvId] = useState<number | null>(conversationId);
  const [agentMode, setAgentMode] = useState<"auto" | "sop_only" | "data_tools">("auto");
  const [showToolsTray, setShowToolsTray] = useState(false);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const [voiceLang, setVoiceLang] = useState<"en-MY" | "ms-MY">("en-MY");
  const [error, setError] = useState("");
  const [rated, setRated] = useState<Record<number, number>>({});
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null);
  const [suggest, setSuggest] = useState<{ corrected: string; changed: boolean; suggestions: string[] } | null>(null);

  const [teachIdx, setTeachIdx] = useState<number | null>(null);
  const [teachQuestion, setTeachQuestion] = useState("");
  const [teachAnswer, setTeachAnswer] = useState("");
  const [teachDept, setTeachDept] = useState("general");
  const [teachBusy, setTeachBusy] = useState(false);
  const [trainedIndices, setTrainedIndices] = useState<Record<number, string>>({});

  const recRef = useRef<{ stop: () => void } | null>(null);

  const capQ = useQuery({
    queryKey: ["copilot-capabilities"],
    queryFn: () => apiFetch<CapabilitiesResponse>("/api/copilot/capabilities"),
    staleTime: 30_000,
  });

  useEffect(() => {
    setActiveConvId(conversationId);
  }, [conversationId]);

  useEffect(() => {
    if (initialTurns) {
      setTurns(initialTurns);
    }
  }, [initialTurns]);

  useEffect(() => {
    const trimmed = input.trim();
    if (trimmed.length < 3 || trimmed.startsWith("/") || busy) {
      setSuggest(null);
      return;
    }
    let cancelled = false;
    const handle = window.setTimeout(async () => {
      try {
        const res = await apiFetch<{ corrected: string; changed: boolean; suggestions: string[] }>(
          `/api/copilot/suggest?q=${encodeURIComponent(trimmed)}`,
        );
        if (!cancelled) setSuggest(res);
      } catch {
        if (!cancelled) setSuggest(null);
      }
    }, 220);
    return () => {
      cancelled = true;
      window.clearTimeout(handle);
    };
  }, [input, busy]);

  function toggleVoice() {
    if (listening) {
      recRef.current?.stop();
      setListening(false);
      return;
    }
    const w = window as unknown as {
      SpeechRecognition?: new () => {
        lang: string;
        interimResults: boolean;
        onresult: (ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
        onerror: () => void;
        onend: () => void;
        start: () => void;
        stop: () => void;
      };
      webkitSpeechRecognition?: new () => {
        lang: string;
        interimResults: boolean;
        onresult: (ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
        onerror: () => void;
        onend: () => void;
        start: () => void;
        stop: () => void;
      };
    };
    const SpeechRec = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!SpeechRec) {
      setError("Live voice dictation requires Chrome or Edge Web Speech support; please type your question below.");
      return;
    }
    setError("");
    const rec = new SpeechRec();
    rec.lang = voiceLang;
    rec.interimResults = false;
    rec.onresult = (ev) => {
      const text = ev.results?.[0]?.[0]?.transcript || "";
      if (text) setInput((prev) => (prev ? `${prev} ${text}` : text));
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    recRef.current = rec;
    setListening(true);
    rec.start();
  }

  async function sendQuestion(qText: string) {
    const q = qText.trim();
    if (!q || busy) return;
    setError("");
    setBusy(true);
    setTurns((prev) => [...prev, { role: "user", content: q }]);
    setInput("");
    try {
      const res = await apiFetch<CopilotChatResponse>("/api/copilot/chat", {
        method: "POST",
        body: JSON.stringify({
          question: q,
          conversation_id: activeConvId,
          mode: agentMode,
        }),
      });
      if (!activeConvId) {
        setActiveConvId(res.conversation_id);
        onConversationCreated?.(res.conversation_id);
      }
      setTurns((prev) => [
        ...prev,
        {
          id: res.message_id,
          role: "assistant",
          content: res.content,
          cards: res.cards,
          sources: res.sources,
          abstained: res.abstained,
          cache_hit: res.cache_hit,
          rag_engine: res.rag_engine,
          contextualized: res.contextualized,
          agent_steps: res.agent_steps,
          follow_ups: res.follow_ups,
        },
      ]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Copilot request failed.");
    } finally {
      setBusy(false);
    }
  }

  async function sendFeedback(msgId: number, rating: 1 | -1) {
    await apiFetch("/api/copilot/feedback", {
      method: "POST",
      body: JSON.stringify({ message_id: msgId, rating }),
    });
    setRated((prev) => ({ ...prev, [msgId]: rating }));
  }

  function openTeachForm(idx: number, assistantTurn: ChatTurn) {
    if (teachIdx === idx) {
      setTeachIdx(null);
      return;
    }
    let prevQ = "";
    for (let j = idx - 1; j >= 0; j -= 1) {
      if (turns[j].role === "user") {
        prevQ = turns[j].content;
        break;
      }
    }
    setTeachQuestion(prevQ);
    setTeachAnswer(assistantTurn.content);
    setTeachDept(user?.department && user.department !== "management" ? user.department : "general");
    setTeachIdx(idx);
  }

  async function submitInlineTraining(idx: number, sourceMessageId?: number) {
    if (teachQuestion.trim().length < 4 || teachAnswer.trim().length < 4) return;
    setTeachBusy(true);
    setError("");
    try {
      await apiFetch("/api/training/pairs", {
        method: "POST",
        body: JSON.stringify({
          question: teachQuestion.trim(),
          approved_answer: teachAnswer.trim(),
          department: teachDept,
          source_message_id: sourceMessageId ?? null,
          auto_approve: canAutoTrain,
        }),
      });
      setTrainedIndices((prev) => ({
        ...prev,
        [idx]: canAutoTrain ? "Trained & indexed into RAG v4" : "Queued for Admin/PMO approval",
      }));
      setTeachIdx(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save training correction.");
    } finally {
      setTeachBusy(false);
    }
  }

  function regenerateTurn(idx: number) {
    for (let j = idx - 1; j >= 0; j -= 1) {
      if (turns[j].role === "user") {
        void sendQuestion(turns[j].content);
        break;
      }
    }
  }

  function copyReply(idx: number, content: string) {
    void navigator.clipboard.writeText(content);
    setCopiedIdx(idx);
    window.setTimeout(() => setCopiedIdx(null), 1500);
  }

  const caps = capQ.data;
  const showSlashMenu = input.trim().startsWith("/") && !busy;
  const slashMatches = (caps?.slash_commands ?? []).filter((c) => c.cmd.startsWith(input.trim().toLowerCase().split(" ")[0]));

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", gap: "0.75rem" }}>
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: "0.5rem",
          paddingBottom: "0.55rem",
          borderBottom: "1px solid var(--border)",
        }}
      >
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem", alignItems: "center" }}>
          <span className="badge badge-info mono">
            <Cpu size={11} /> {caps?.rag_engine === "hybrid_rrf_ollama" ? `Ollama (${caps.chat_model})` : "Offline RAG v4"}
          </span>
          <span className="badge badge-ok tabular">MCP: {caps?.mcp_tools.length ?? 6} Tools</span>
          <span className="badge badge-info tabular">Trained: {caps?.approved_training_pairs ?? 0}</span>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowToolsTray((v) => !v)}>
            <Wrench size={12} /> {showToolsTray ? "Hide MCP Tools" : "MCP Tools"}
          </button>
        </div>

        <div className="segmented" role="group" aria-label="Agent Mode" style={{ maxWidth: "18.5rem" }}>
          <button type="button" aria-pressed={agentMode === "auto"} onClick={() => setAgentMode("auto")}>
            Auto Agent
          </button>
          <button type="button" aria-pressed={agentMode === "sop_only"} onClick={() => setAgentMode("sop_only")}>
            SOP RAG
          </button>
          <button type="button" aria-pressed={agentMode === "data_tools"} onClick={() => setAgentMode("data_tools")}>
            Live Tools
          </button>
        </div>
      </div>

      {showToolsTray && caps && (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))",
            gap: "0.45rem",
            padding: "0.65rem",
            borderRadius: "var(--radius-sm)",
            border: "1px solid var(--border)",
            background: "var(--bg-elevated)",
          }}
        >
          {caps.mcp_tools.map((tl) => (
            <button
              key={tl.name}
              type="button"
              className="btn btn-ghost btn-sm"
              style={{ textAlign: "left", display: "flex", flexDirection: "column", alignItems: "flex-start", gap: "0.18rem", padding: "0.45rem 0.55rem", height: "auto" }}
              onClick={() => {
                setShowToolsTray(false);
                void sendQuestion(tl.sample_prompt);
              }}
            >
              <strong className="mono" style={{ fontSize: "0.75rem", color: "var(--primary)" }}>{tl.name}</strong>
              <span style={{ fontSize: "0.74rem", color: "var(--muted)", whiteSpace: "normal", lineHeight: 1.3 }}>{tl.description}</span>
            </button>
          ))}
        </div>
      )}

      {error && <div className="alert-banner">{error}</div>}

      <div style={{ flex: 1, overflowY: "auto", display: "flex", flexDirection: "column", gap: "0.95rem", minHeight: 260, paddingRight: "0.2rem" }}>
        {turns.length === 0 ? (
          <div style={{ margin: "auto 0", display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", gap: "1.1rem", padding: "1.2rem 0.5rem" }}>
            <img src="/brand/logo-mark.png" alt="KEYRA Mark" style={{ width: "2.8rem", height: "2.8rem", objectFit: "contain" }} />
            <div>
              <div className="page-kicker">Agentic Offline PropOS · RAG v4 + MCP Tools + Live Training</div>
              <h3 className="serif" style={{ margin: 0, fontSize: "1.75rem", fontWeight: 400, color: "var(--text-strong)" }}>
                How can KEYRA assist your portfolio today?
              </h3>
              <p style={{ margin: "0.35rem auto 0", color: "var(--muted)", fontSize: "0.88rem", maxWidth: "54ch" }}>
                Type <code className="mono">/</code> for instant MCP commands (<code className="mono">/kpi</code>, <code className="mono">/expiring</code>, <code className="mono">/task</code>), query Unit 360° ledgers, inspect execution traces, or teach KEYRA verified answers inline.
              </p>
            </div>
            <div className="form-grid" style={{ width: "100%", maxWidth: "42rem", gap: "0.6rem" }}>
              {STARTER_PROMPTS.map((item) => (
                <button
                  key={item.prompt}
                  type="button"
                  className="unit-tile"
                  data-status="vacant"
                  onClick={() => void sendQuestion(item.prompt)}
                >
                  <span className="kpi-label" style={{ color: "var(--primary)" }}>{item.title}</span>
                  <span style={{ fontSize: "0.84rem", color: "var(--text-strong)" }}>{item.prompt}</span>
                </button>
              ))}
            </div>
          </div>
        ) : (
          turns.map((t, i) => (
            <div
              key={i}
              style={{
                alignSelf: t.role === "user" ? "flex-end" : "stretch",
                maxWidth: t.role === "user" ? "82%" : "70ch",
                padding: "0.85rem 1rem",
                borderRadius: "var(--radius-md)",
                background: t.role === "user" ? "var(--primary-soft)" : "var(--bg-elevated)",
                border: `1px solid ${t.role === "user" ? "var(--border-brass)" : "var(--border)"}`,
              }}
            >
              {t.role === "assistant" && t.agent_steps && t.agent_steps.length > 0 && (
                <details style={{ marginBottom: "0.55rem", fontSize: "0.76rem", color: "var(--muted)" }}>
                  <summary style={{ cursor: "pointer", fontWeight: 600, color: "var(--primary)" }}>
                    Agent Execution Trace ({t.agent_steps.length} steps)
                  </summary>
                  <div style={{ display: "flex", flexDirection: "column", gap: "0.28rem", marginTop: "0.4rem", paddingLeft: "0.55rem", borderLeft: "2px solid var(--border-brass)" }}>
                    {t.agent_steps.map((st, sIdx) => (
                      <div key={sIdx} style={{ display: "flex", justifyContent: "space-between", gap: "0.5rem" }}>
                        <span><strong>{st.step}</strong> — {st.detail}</span>
                        <span className="mono">{st.status}</span>
                      </div>
                    ))}
                  </div>
                </details>
              )}

              {t.role === "assistant" ? <RichMarkdown text={t.content} /> : <div style={{ lineHeight: 1.55 }}>{t.content}</div>}

              {t.cards && t.cards.length > 0 && <InteractiveAiCards cards={t.cards} />}

              {t.role === "assistant" && (t.rag_engine || t.contextualized) && (
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem", marginTop: "0.55rem" }}>
                  {t.rag_engine && (
                    <span className="badge badge-info mono">
                      {t.rag_engine === "hybrid_rrf_ollama"
                        ? "Local Ollama + RRF"
                        : t.rag_engine === "instant_cache"
                          ? "Instant Verified Cache"
                          : t.rag_engine === "mcp_sql_tools"
                            ? "Live MCP / SQL Tools"
                            : "Advanced Offline RAG v4"}
                    </span>
                  )}
                  {t.contextualized && <span className="badge badge-ok">Thread Context Linked</span>}
                </div>
              )}

              {t.sources && t.sources.length > 0 && (
                <details style={{ marginTop: "0.65rem", fontSize: "0.78rem", color: "var(--muted)" }}>
                  <summary style={{ cursor: "pointer", fontWeight: 600 }}>
                    Grounded SOP Citations ({t.sources.length}) {t.cache_hit ? "· Instant Cache" : ""}
                  </summary>
                  <div style={{ display: "flex", flexDirection: "column", gap: "0.45rem", marginTop: "0.5rem" }}>
                    {t.sources.map((s) => (
                      <div key={s.citation} style={{ padding: "0.55rem 0.7rem", background: "var(--surface-solid)", borderRadius: "var(--radius-xs)", border: "1px solid var(--border)" }}>
                        <strong style={{ color: "var(--text-strong)" }}>[{s.citation}] {s.filename}</strong> ({s.access_tier})
                        <div style={{ marginTop: "0.2rem" }}>{s.text.slice(0, 260)}...</div>
                      </div>
                    ))}
                  </div>
                </details>
              )}

              {t.role === "assistant" && (
                <div className="row-actions" style={{ marginTop: "0.55rem", gap: "0.35rem", flexWrap: "wrap" }}>
                  {t.id && (
                    <>
                      <button
                        type="button"
                        className={`btn btn-ghost btn-sm ${rated[t.id] === 1 ? "btn-primary" : ""}`}
                        onClick={() => void sendFeedback(t.id!, 1)}
                        aria-label="Mark response helpful"
                      >
                        <ThumbsUp size={13} />
                      </button>
                      <button
                        type="button"
                        className={`btn btn-ghost btn-sm ${rated[t.id] === -1 ? "btn-danger" : ""}`}
                        onClick={() => void sendFeedback(t.id!, -1)}
                        aria-label="Mark response not helpful"
                      >
                        <ThumbsDown size={13} />
                      </button>
                    </>
                  )}
                  <button type="button" className="btn btn-ghost btn-sm" onClick={() => copyReply(i, t.content)}>
                    {copiedIdx === i ? <Check size={13} /> : <Copy size={13} />} {copiedIdx === i ? "Copied" : "Copy"}
                  </button>
                  <button type="button" className="btn btn-ghost btn-sm" disabled={busy} onClick={() => regenerateTurn(i)}>
                    <RotateCcw size={13} /> Regenerate
                  </button>
                  {t.id && (
                    <button type="button" className="btn btn-ghost btn-sm" onClick={() => openTeachForm(i, t)}>
                      <GraduationCap size={13} /> Teach / Correct
                    </button>
                  )}
                  {trainedIndices[i] && (
                    <span className="badge badge-ok">
                      <Check size={11} /> {trainedIndices[i]}
                    </span>
                  )}
                </div>
              )}

              {t.role === "assistant" && i === turns.length - 1 && t.follow_ups && t.follow_ups.length > 0 && (
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem", marginTop: "0.6rem" }}>
                  {t.follow_ups.map((fq) => (
                    <button
                      key={fq}
                      type="button"
                      className="btn btn-secondary btn-sm"
                      style={{ fontSize: "0.75rem" }}
                      disabled={busy}
                      onClick={() => void sendQuestion(fq)}
                    >
                      <Sparkles size={11} /> {fq}
                    </button>
                  ))}
                </div>
              )}

              {teachIdx === i && (
                <div
                  style={{
                    marginTop: "0.65rem",
                    padding: "0.75rem",
                    borderRadius: "var(--radius-sm)",
                    border: "1px solid var(--border-brass)",
                    background: "var(--surface-solid)",
                    display: "flex",
                    flexDirection: "column",
                    gap: "0.5rem",
                  }}
                >
                  <div style={{ fontSize: "0.78rem", fontWeight: 650, color: "var(--primary)" }}>
                    Teach KEYRA Verified Answer
                  </div>
                  <input
                    className="input"
                    value={teachQuestion}
                    onChange={(e) => setTeachQuestion(e.target.value)}
                    placeholder="Question to remember..."
                  />
                  <textarea
                    rows={3}
                    value={teachAnswer}
                    onChange={(e) => setTeachAnswer(e.target.value)}
                    placeholder="Enter the exact verified Glenmarie policy answer..."
                  />
                  <div className="row-actions" style={{ justifyContent: "space-between", flexWrap: "wrap", gap: "0.45rem" }}>
                    <select
                      aria-label="Training department scope"
                      value={teachDept}
                      onChange={(e) => setTeachDept(e.target.value)}
                      style={{ maxWidth: "11rem" }}
                    >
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
                    <div className="row-actions" style={{ gap: "0.35rem" }}>
                      <button type="button" className="btn btn-ghost btn-sm" onClick={() => setTeachIdx(null)}>
                        Cancel
                      </button>
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        disabled={teachBusy}
                        onClick={() => void submitInlineTraining(i, t.id)}
                      >
                        <GraduationCap size={13} />
                        {teachBusy ? "Saving..." : canAutoTrain ? "Save & Train Now" : "Submit for Approval"}
                      </button>
                    </div>
                  </div>
                </div>
              )}
            </div>
          ))
        )}
      </div>

      {showSlashMenu && slashMatches.length > 0 && (
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem", padding: "0.35rem 0" }}>
          {slashMatches.map((sc) => (
            <button
              key={sc.cmd}
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => setInput(sc.example)}
            >
              <Terminal size={12} /> <strong className="mono">{sc.cmd}</strong> {sc.label}
            </button>
          ))}
        </div>
      )}

      {suggest && (suggest.changed || suggest.suggestions.length > 0) && (
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: "0.4rem",
            alignItems: "center",
            padding: "0.35rem 0 0.15rem",
          }}
        >
          {suggest.changed && (
            <button
              type="button"
              className="btn btn-sm"
              style={{ borderColor: "var(--border-brass)", color: "var(--primary)" }}
              onClick={() => setInput(suggest.corrected)}
            >
              <Sparkles size={12} /> Did you mean: &ldquo;{suggest.corrected}&rdquo;?
            </button>
          )}
          {suggest.suggestions.slice(0, 3).map((s) => (
            <button
              key={s}
              type="button"
              className="btn btn-ghost btn-sm"
              style={{ fontSize: "0.76rem", border: "1px solid var(--border)" }}
              onClick={() => setInput(s)}
            >
              {s}
            </button>
          ))}
        </div>
      )}

      <form
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          void sendQuestion(input);
        }}
        className="row-actions"
        style={{ borderTop: "1px solid var(--border)", paddingTop: "0.75rem" }}
      >
        <button
          type="button"
          className="btn btn-sm"
          onClick={() => setVoiceLang((l) => (l === "en-MY" ? "ms-MY" : "en-MY"))}
          title="Switch voice dictation language (EN / BM)"
          aria-label="Toggle voice language"
        >
          {voiceLang === "en-MY" ? "EN" : "BM"}
        </button>
        <button
          type="button"
          className={`btn btn-sm ${listening ? "btn-danger" : ""}`}
          onClick={toggleVoice}
          aria-label={listening ? "Stop voice input" : "Start voice input"}
          title={listening ? "Stop voice dictation" : "Dictate question"}
        >
          {listening ? <MicOff size={15} /> : <Mic size={15} />}
        </button>
        <input
          className="input"
          style={{ flex: 1 }}
          placeholder="Ask EN/BM or type /kpi, /expiring, /task, /unit A-08-02..."
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={busy}
        />
        <button type="submit" className="btn btn-primary" disabled={busy || !input.trim()}>
          <Send size={15} /> {busy ? "Thinking..." : "Send"}
        </button>
      </form>
    </div>
  );
}
