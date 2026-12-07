import { useEffect, useRef, useState, type FormEvent } from "react";
import { Mic, MicOff, Send, Sparkles, ThumbsDown, ThumbsUp } from "lucide-react";
import { apiFetch, ApiError } from "../../api/client";
import type { AiCard, CopilotChatResponse, RagSource } from "../../types";
import { InteractiveAiCards } from "../../components/InteractiveAiCards";

interface ChatTurn {
  id?: number;
  role: "user" | "assistant";
  content: string;
  cards?: AiCard[];
  sources?: RagSource[];
  abstained?: boolean;
  cache_hit?: boolean;
}

const STARTER_PROMPTS = [
  { title: "Escrow & Arrears", prompt: "Unit A-08-02 deposit refund & arrears" },
  { title: "BM Emergency Triage", prompt: "Paip bocor Unit A-12-03" },
  { title: "Fire & Lift SOP", prompt: "Where are the fire assembly points and lift entrapment procedure?" },
  { title: "Renovation & Facility", prompt: "What are the renovation deposit, hacking hours, and function hall rates?" },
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
  const [turns, setTurns] = useState<ChatTurn[]>(initialTurns ?? []);
  const [activeConvId, setActiveConvId] = useState<number | null>(conversationId);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const [voiceLang, setVoiceLang] = useState<"en-MY" | "ms-MY">("en-MY");
  const [error, setError] = useState("");
  const [rated, setRated] = useState<Record<number, number>>({});
  const [suggest, setSuggest] = useState<{ corrected: string; changed: boolean; suggestions: string[] } | null>(null);
  const recRef = useRef<{ stop: () => void } | null>(null);

  useEffect(() => {
    const trimmed = input.trim();
    if (trimmed.length < 3 || busy) {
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

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void sendQuestion(input);
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", gap: "0.9rem" }}>
      {error && <div className="alert-banner">{error}</div>}

      <div style={{ flex: 1, overflowY: "auto", display: "flex", flexDirection: "column", gap: "0.95rem", minHeight: 260, paddingRight: "0.2rem" }}>
        {turns.length === 0 ? (
          <div style={{ margin: "auto 0", display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", gap: "1.1rem", padding: "1.5rem 0.5rem" }}>
            <img src="/brand/logo-mark.png" alt="KEYRA Mark" style={{ width: "2.8rem", height: "2.8rem", objectFit: "contain" }} />
            <div>
              <div className="page-kicker">Bilingual Operational Intelligence</div>
              <h3 className="serif" style={{ margin: 0, fontSize: "1.75rem", fontWeight: 400, color: "var(--text-strong)" }}>
                How can KEYRA assist your portfolio today?
              </h3>
              <p style={{ margin: "0.35rem auto 0", color: "var(--muted)", fontSize: "0.88rem", maxWidth: "52ch" }}>
                Query live Unit 360° ledgers, calculate net deposit refunds, draft EN/BM notices, or search approved Glenmarie SOPs with citations.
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
                maxWidth: t.role === "user" ? "82%" : "68ch",
                padding: "0.85rem 1rem",
                borderRadius: "var(--radius-md)",
                background: t.role === "user" ? "var(--primary-soft)" : "var(--bg-elevated)",
                border: `1px solid ${t.role === "user" ? "var(--border-brass)" : "var(--border)"}`,
              }}
            >
              <div style={{ whiteSpace: "pre-line", lineHeight: 1.6, fontSize: "0.94rem" }}>{t.content}</div>

              {t.cards && t.cards.length > 0 && <InteractiveAiCards cards={t.cards} />}

              {t.sources && t.sources.length > 0 && (
                <details style={{ marginTop: "0.75rem", fontSize: "0.78rem", color: "var(--muted)" }}>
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

              {t.role === "assistant" && t.id && (
                <div className="row-actions" style={{ marginTop: "0.55rem", gap: "0.35rem" }}>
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
                </div>
              )}
            </div>
          ))
        )}
      </div>

      {suggest && (suggest.changed || suggest.suggestions.length > 0) && (
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: "0.4rem",
            alignItems: "center",
            padding: "0.45rem 0 0.25rem",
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

      <form onSubmit={onSubmit} className="row-actions" style={{ borderTop: "1px solid var(--border)", paddingTop: "0.75rem" }}>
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
          placeholder="Ask in English or Bahasa Melayu (e.g. Unit A-08-02 deposit refund)..."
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
