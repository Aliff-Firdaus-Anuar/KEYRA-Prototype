import { useEffect, useRef, useState, type DragEvent, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Check, ChevronDown, Copy, Cpu, FileSearch, FolderOpen, GraduationCap, Mic, Paperclip, Plus,
  RotateCcw, Send, ShieldCheck, Sparkles, Square, Terminal, ThumbsDown, ThumbsUp, Upload,
  Volume2, Wrench, X,
} from "lucide-react";
import { apiFetch, ApiError, getCsrfToken } from "../../api/client";
import type {
  AgentStep, AiCard, ChatAttachment, CopilotChatResponse, CopilotModelOption,
  CopilotPersona, QueryNormalization, RagSource,
} from "../../types";
import { useAuth } from "../auth/AuthContext";
import { InteractiveAiCards } from "../../components/InteractiveAiCards";
import { JarvisSiriPopup } from "../../components/JarvisSiriPopup";
import { KeyraRunningLoader } from "../../components/KeyraRunningLoader";
import { RichMarkdown } from "../../components/RichMarkdown";

export interface ChatTurn {
  id?: number;
  role: "user" | "assistant";
  content: string;
  cards?: AiCard[];
  sources?: RagSource[];
  grounded_policy?: boolean;
  sources_visible?: boolean;
  abstained?: boolean;
  cache_hit?: boolean;
  rag_engine?: string;
  model_used?: string;
  contextualized?: boolean;
  agent_steps?: AgentStep[];
  follow_ups?: string[];
  normalization?: QueryNormalization;
  persona?: CopilotPersona;
  speech_text?: string;
  streaming?: boolean;
}

interface CapabilitiesResponse {
  rag_engine: string;
  ollama_online: boolean;
  chat_model: string;
  available_models?: CopilotModelOption[];
  documents_total: number;
  chunks_total: number;
  approved_training_pairs: number;
  voice_tts_engine?: string;
  personas?: CopilotPersona[];
  mcp_tools: Array<{ name: string; scope: string; description: string; sample_prompt: string }>;
  slash_commands: Array<{ cmd: string; label: string; example: string }>;
}

type AgentModeKey = "auto" | "data_tools" | "sop_only";

const MODE_META: Record<AgentModeKey, { label: string; short: string }> = {
  auto: {
    label: "Chat",
    short: "All-in-one — blends live Glenmarie property records with verified SOPs.",
  },
  data_tools: {
    label: "Task",
    short: "Live actions & tools — runs KPIs, deposit calcs, lease radar & /task drafts.",
  },
  sop_only: {
    label: "SOP",
    short: "Policy only — searches approved Glenmarie SOP manuals via offline RAG.",
  },
};

const STARTER_CARDS: Array<{
  mode: AgentModeKey;
  badge: string;
  title: string;
  hint: string;
  prompt: string;
}> = [
  {
    mode: "auto",
    badge: "CHAT",
    title: "Unit A-08-02 Deposit & Arrears",
    hint: "Check held deposits & arrears",
    prompt: "Unit A-08-02 deposit refund & arrears",
  },
  {
    mode: "auto",
    badge: "CHAT",
    title: "90-Day Expiring Leases",
    hint: "Upcoming renewals & refund radar",
    prompt: "/expiring",
  },
  {
    mode: "data_tools",
    badge: "TASK",
    title: "Live Portfolio KPI Snapshot",
    hint: "Occupancy, rent roll & SLA pulse",
    prompt: "/kpi",
  },
  {
    mode: "data_tools",
    badge: "TASK",
    title: "Draft Maintenance Task",
    hint: "Create a Task Hub card via /task",
    prompt: "/task Inspect Tower A chiller SLA #maintenance !high @tomorrow",
  },
  {
    mode: "sop_only",
    badge: "SOP",
    title: "Renovation & Hacking Hours",
    hint: "Deposits, fees & permitted hours",
    prompt: "What are the renovation deposit and hacking hours?",
  },
  {
    mode: "sop_only",
    badge: "SOP",
    title: "Termination & Refund Timeline",
    hint: "60-day notice & 30-day refund rules",
    prompt: "What is the termination notice period and deposit refund timeline?",
  },
];

export function CopilotPanel({
  conversationId,
  onConversationCreated,
  initialTurns,
  fullscreenHero = false,
  persona: controlledPersona,
  onPersonaChange,
  agentMode: controlledAgentMode,
  onAgentModeChange,
  selectedModel: controlledModel,
  onModelChange,
  voiceLang: controlledVoiceLang,
  onVoiceLangChange,
  onOpenToolsTab,
  onOpenKbTab,
}: {
  conversationId: number | null;
  onConversationCreated?: (id: number) => void;
  initialTurns?: ChatTurn[];
  fullscreenHero?: boolean;
  persona?: CopilotPersona;
  onPersonaChange?: (next: CopilotPersona) => void;
  agentMode?: "auto" | "sop_only" | "data_tools";
  onAgentModeChange?: (next: "auto" | "sop_only" | "data_tools") => void;
  selectedModel?: string;
  onModelChange?: (next: string) => void;
  voiceLang?: "en-MY" | "ms-MY";
  onVoiceLangChange?: (next: "en-MY" | "ms-MY") => void;
  onOpenToolsTab?: () => void;
  onOpenKbTab?: () => void;
}) {
  const { user } = useAuth();
  const canAutoTrain = user?.role === "super_admin" || user?.role === "pmo_manager";

  const [turns, setTurns] = useState<ChatTurn[]>(initialTurns ?? []);
  const [activeConvId, setActiveConvId] = useState<number | null>(conversationId);
  const [localAgentMode, setLocalAgentMode] = useState<"auto" | "sop_only" | "data_tools">("auto");
  const [localPersona, setLocalPersona] = useState<CopilotPersona>("executive");
  const [localModel, setLocalModel] = useState<string>("");
  const [localVoiceLang, setLocalVoiceLang] = useState<"en-MY" | "ms-MY">("en-MY");

  const agentMode = controlledAgentMode ?? localAgentMode;
  const setAgentMode = onAgentModeChange ?? setLocalAgentMode;
  const persona = controlledPersona ?? localPersona;
  const setPersona = onPersonaChange ?? setLocalPersona;
  const selectedModel = controlledModel ?? localModel;
  const setSelectedModel = onModelChange ?? setLocalModel;
  const voiceLang = controlledVoiceLang ?? localVoiceLang;
  const setVoiceLang = onVoiceLangChange ?? setLocalVoiceLang;

  const [siriOpen, setSiriOpen] = useState(false);
  const [plusOpen, setPlusOpen] = useState(false);
  const [modelMenuOpen, setModelMenuOpen] = useState(false);
  const [speakingIdx, setSpeakingIdx] = useState<number | null>(null);
  const [showToolsTray, setShowToolsTray] = useState(false);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [attachments, setAttachments] = useState<ChatAttachment[]>([]);
  const [uploadingFile, setUploadingFile] = useState(false);
  const [dragOver, setDragOver] = useState(false);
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

  const abortRef = useRef<AbortController | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  const capQ = useQuery({
    queryKey: ["copilot-capabilities"],
    queryFn: () => apiFetch<CapabilitiesResponse>("/api/copilot/capabilities"),
    staleTime: 30_000,
  });

  const caps = capQ.data;
  const modelOptions: CopilotModelOption[] = caps?.available_models ?? [
    { id: "gemma4:e2b", label: "Gemma 4 E2B", tier: "Fast", description: "Quick answers & vision — fastest response", available: Boolean(caps?.ollama_online) },
    { id: "qwen3:8b", label: "Qwen 3 8B", tier: "Everyday", description: "Balanced EN / BM reasoning for everyday tasks", available: Boolean(caps?.ollama_online) },
    { id: "gpt-oss:20b", label: "GPT-OSS 20B", tier: "Detailed · Slower", description: "Thorough, detailed analysis — takes longer", available: Boolean(caps?.ollama_online) },
    { id: "offline_rag", label: "Offline RAG v4", tier: "Instant", description: "Direct SOP & live ledger lookup — no LLM wait", available: true },
  ];
  const resolvedDefaultModel = caps?.ollama_online
    ? (modelOptions.find((m) => m.id === caps.chat_model && m.available)?.id ?? modelOptions.find((m) => m.available)?.id ?? "offline_rag")
    : "offline_rag";
  const activeModel = selectedModel || resolvedDefaultModel;
  const activeModelOption = modelOptions.find((m) => m.id === activeModel) ?? modelOptions[0];

  useEffect(() => {
    setActiveConvId(conversationId);
  }, [conversationId]);

  useEffect(() => {
    if (initialTurns) {
      setTurns(initialTurns);
    }
  }, [initialTurns]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [turns.length, busy]);

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (e.altKey && e.key.toLowerCase() === "v") {
        e.preventDefault();
        setSiriOpen((v) => !v);
      } else if (e.key === "Escape") {
        setPlusOpen(false);
        setModelMenuOpen(false);
        setShowToolsTray(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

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

  function stopSpeaking() {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current = null;
    }
    if ("speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    setSpeakingIdx(null);
  }

  async function speakReply(rawText: string, lang: "en" | "ms", idx: number) {
    if (speakingIdx === idx) {
      stopSpeaking();
      return;
    }
    stopSpeaking();
    setSpeakingIdx(idx);
    try {
      const res = await apiFetch<{
        engine: string;
        audio_b64: string | null;
        mime: string | null;
        speech_text: string;
        voice_hint: { lang: string; rate: number; pitch: number };
      }>("/api/copilot/voice-speak", {
        method: "POST",
        body: JSON.stringify({ text: rawText.slice(0, 1150), persona, lang }),
      });

      if (res.audio_b64 && res.mime) {
        const audio = new Audio(`data:${res.mime};base64,${res.audio_b64}`);
        audioRef.current = audio;
        audio.onended = () => setSpeakingIdx(null);
        audio.onerror = () => setSpeakingIdx(null);
        await audio.play();
        return;
      }

      if ("speechSynthesis" in window) {
        const utter = new SpeechSynthesisUtterance(res.speech_text);
        const voices = window.speechSynthesis.getVoices();
        const preferred =
          voices.find((v) =>
            persona === "jarvis"
              ? /en[-_]gb/i.test(v.lang) && /(george|daniel|ryan|arthur|libby|male)/i.test(v.name)
              : v.lang.toLowerCase().startsWith(res.voice_hint.lang.slice(0, 2).toLowerCase()),
          ) || voices.find((v) => v.lang.toLowerCase().startsWith(res.voice_hint.lang.slice(0, 2).toLowerCase()));
        if (preferred) utter.voice = preferred;
        utter.lang = res.voice_hint.lang;
        utter.rate = res.voice_hint.rate;
        utter.pitch = res.voice_hint.pitch;
        utter.onend = () => setSpeakingIdx(null);
        utter.onerror = () => setSpeakingIdx(null);
        window.speechSynthesis.speak(utter);
        return;
      }
      setSpeakingIdx(null);
    } catch {
      setSpeakingIdx(null);
    }
  }

  async function handleFilesUpload(fileList: FileList | null) {
    if (!fileList || fileList.length === 0) return;
    setError("");
    setUploadingFile(true);
    try {
      const uploaded: ChatAttachment[] = [];
      for (const f of Array.from(fileList).slice(0, 5)) {
        const fd = new FormData();
        fd.append("file", f);
        const res = await apiFetch<{ attachment: ChatAttachment }>("/api/copilot/chat-upload", {
          method: "POST",
          body: fd,
        });
        uploaded.push(res.attachment);
      }
      setAttachments((prev) => [...prev, ...uploaded].slice(0, 5));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not process attached file.");
    } finally {
      setUploadingFile(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  function applySseEvent(eventType: string, payloadStr: string, assistantIndex: number): CopilotChatResponse | null {
    let parsed: Record<string, unknown> = {};
    try {
      parsed = JSON.parse(payloadStr) as Record<string, unknown>;
    } catch {
      return null;
    }
    if (eventType === "step") {
      const step = parsed as unknown as AgentStep;
      setTurns((prev) => prev.map((t, i) => (i === assistantIndex ? { ...t, agent_steps: [...(t.agent_steps ?? []), step] } : t)));
      return null;
    }
    if (eventType === "delta") {
      const tok = String(parsed.token ?? "");
      setTurns((prev) => prev.map((t, i) => (i === assistantIndex ? { ...t, content: `${t.content}${tok}` } : t)));
      return null;
    }
    if (eventType === "done") {
      return parsed as unknown as CopilotChatResponse;
    }
    return null;
  }

  async function sendQuestion(
    qText: string,
    options?: { speakAfter?: boolean; overridePersona?: CopilotPersona; overrideMode?: AgentModeKey },
  ) {
    const q = qText.trim();
    if (!q || busy) return;
    stopSpeaking();
    setPlusOpen(false);
    setModelMenuOpen(false);
    setSuggest(null);
    setError("");
    setBusy(true);

    const activePersona = options?.overridePersona ?? persona;
    const activeMode = options?.overrideMode ?? agentMode;
    const activeAttachments = [...attachments];
    setAttachments([]);
    const userIdx = turns.length;
    const assistantIdx = userIdx + 1;
    setTurns((prev) => [
      ...prev,
      { role: "user", content: q },
      { role: "assistant", content: "", agent_steps: [], persona: activePersona, model_used: activeModel, streaming: true },
    ]);
    setInput("");

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const csrf = getCsrfToken();
      const headers: Record<string, string> = { "Content-Type": "application/json" };
      if (csrf) headers["X-CSRF-Token"] = csrf;

      const res = await fetch("/api/copilot/chat/stream", {
        method: "POST",
        credentials: "same-origin",
        headers,
        signal: controller.signal,
        body: JSON.stringify({
          question: q,
          conversation_id: activeConvId,
          mode: activeMode,
          persona: activePersona,
          model: activeModel || undefined,
          attachments: activeAttachments,
        }),
      });

      if (!res.ok || !res.body) {
        const errTxt = await res.text();
        let msg = "Copilot streaming failed.";
        try {
          const parsedErr = JSON.parse(errTxt) as { detail?: string };
          if (parsedErr.detail) msg = String(parsedErr.detail);
        } catch {
          if (errTxt) msg = errTxt;
        }
        throw new ApiError(res.status, msg);
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let finalPayload: CopilotChatResponse | null = null;

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
        let sepIdx = buffer.indexOf("\n\n");
        while (sepIdx !== -1) {
          const rawBlock = buffer.slice(0, sepIdx);
          buffer = buffer.slice(sepIdx + 2);
          let evType = "message";
          const dataLines: string[] = [];
          for (const line of rawBlock.split("\n")) {
            if (line.startsWith("event:")) evType = line.slice(6).trim();
            else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
          }
          if (dataLines.length > 0) {
            const doneRes = applySseEvent(evType, dataLines.join("\n"), assistantIdx);
            if (doneRes) finalPayload = doneRes;
          }
          sepIdx = buffer.indexOf("\n\n");
        }
      }

      if (finalPayload) {
        if (!activeConvId) {
          setActiveConvId(finalPayload.conversation_id);
          onConversationCreated?.(finalPayload.conversation_id);
        }
        const doneRes = finalPayload;
        setTurns((prev) =>
          prev.map((t, i) =>
            i === assistantIdx
              ? {
                  id: doneRes.message_id,
                  role: "assistant",
                  content: doneRes.content,
                  cards: doneRes.cards,
                  sources: doneRes.sources,
                  grounded_policy: doneRes.grounded_policy,
                  sources_visible: doneRes.sources_visible,
                  abstained: doneRes.abstained,
                  cache_hit: doneRes.cache_hit,
                  rag_engine: doneRes.rag_engine,
                  model_used: doneRes.model_used,
                  contextualized: doneRes.contextualized,
                  agent_steps: doneRes.agent_steps,
                  follow_ups: doneRes.follow_ups,
                  normalization: doneRes.normalization,
                  persona: doneRes.persona,
                  speech_text: doneRes.speech_text,
                  streaming: false,
                }
              : t,
          ),
        );
        if (options?.speakAfter && doneRes.speech_text) {
          void speakReply(doneRes.speech_text, doneRes.lang, assistantIdx);
        }
      }
    } catch (err) {
      if ((err as { name?: string })?.name === "AbortError") {
        setTurns((prev) => prev.map((t, i) => (i === assistantIdx ? { ...t, streaming: false, content: t.content || "Generation stopped." } : t)));
      } else {
        setTurns((prev) => prev.filter((_, i) => i !== assistantIdx));
        setError(err instanceof ApiError ? err.message : "Copilot request failed.");
      }
    } finally {
      abortRef.current = null;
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

  const showSlashMenu = input.trim().startsWith("/") && !busy;
  const slashMatches = (caps?.slash_commands ?? []).filter((c) => c.cmd.startsWith(input.trim().toLowerCase().split(" ")[0]));
  const lastAssistant = [...turns].reverse().find((t) => t.role === "assistant" && !t.streaming);
  const activeStepDetail = [...turns]
    .reverse()
    .find((t) => t.role === "assistant" && t.streaming)
    ?.agent_steps?.slice(-1)[0]?.step;
  const showCenteredEmptyHero = fullscreenHero && turns.length === 0;

  function renderComposerBlock(maxW: number) {
    return (
      <div style={{ maxWidth: maxW, margin: "0 auto", width: "100%", display: "flex", flexDirection: "column", gap: "0.45rem" }}>
        {attachments.length > 0 && (
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem", alignItems: "center", justifyContent: showCenteredEmptyHero ? "center" : "flex-start" }}>
            {attachments.map((att, aIdx) => (
              <span
                key={`${att.filename}-${aIdx}`}
                className="badge badge-info"
                style={{ display: "inline-flex", alignItems: "center", gap: "0.35rem", padding: "0.28rem 0.5rem" }}
              >
                <Paperclip size={11} />
                <strong className="mono">{att.filename}</strong> ({att.category})
                <button
                  type="button"
                  aria-label={`Remove ${att.filename}`}
                  onClick={() => setAttachments((prev) => prev.filter((_, idx) => idx !== aIdx))}
                  style={{ background: "none", border: "none", color: "inherit", cursor: "pointer", padding: 0, display: "inline-flex" }}
                >
                  <X size={12} />
                </button>
              </span>
            ))}
          </div>
        )}

        <div style={{ position: "relative" }}>
          {(showSlashMenu && slashMatches.length > 0) || (suggest && (suggest.changed || suggest.suggestions.length > 0)) ? (
            <div
              className="copilot-popover"
              style={{
                position: "absolute",
                bottom: "calc(100% + 8px)",
                left: 0,
                right: 0,
                zIndex: 25,
                padding: "0.5rem 0.65rem",
                display: "flex",
                flexWrap: "wrap",
                gap: "0.35rem",
                alignItems: "center",
              }}
            >
              {showSlashMenu &&
                slashMatches.map((sc) => (
                  <button
                    key={sc.cmd}
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => setInput(sc.example)}
                  >
                    <Terminal size={12} /> <strong className="mono">{sc.cmd}</strong> {sc.label}
                  </button>
                ))}
              {!showSlashMenu && suggest?.changed && (
                <button
                  type="button"
                  className="btn btn-sm"
                  style={{ borderColor: "var(--border-brass)", color: "var(--primary)" }}
                  onClick={() => setInput(suggest.corrected)}
                >
                  <Sparkles size={12} /> Did you mean: &ldquo;{suggest.corrected}&rdquo;?
                </button>
              )}
              {!showSlashMenu &&
                suggest?.suggestions.slice(0, 3).map((s) => (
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
          ) : null}

          {plusOpen && (
            <div
              className="copilot-popover"
              style={{
                position: "absolute",
                bottom: "calc(100% + 8px)",
                left: 0,
                width: "min(300px, 100%)",
                zIndex: 30,
                padding: "0.45rem",
                display: "flex",
                flexDirection: "column",
                gap: "0.25rem",
              }}
            >
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                style={{ justifyContent: "flex-start" }}
                onClick={() => {
                  setPlusOpen(false);
                  fileInputRef.current?.click();
                }}
              >
                <Upload size={14} /> Upload Any File (PDF, Office, ZIP, Audio, Image)
              </button>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                style={{ justifyContent: "flex-start" }}
                onClick={() => {
                  setPlusOpen(false);
                  setShowToolsTray(true);
                }}
              >
                <Wrench size={14} /> Browse Live MCP Tools
              </button>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                style={{ justifyContent: "flex-start" }}
                onClick={() => {
                  setPlusOpen(false);
                  setInput("/");
                }}
              >
                <Terminal size={14} /> Insert Slash Command (/kpi, /task)
              </button>
              {onOpenToolsTab && (
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  style={{ justifyContent: "flex-start" }}
                  onClick={() => {
                    setPlusOpen(false);
                    onOpenToolsTab();
                  }}
                >
                  <FileSearch size={14} /> Open Lease PDF &amp; Defect Photo Lab
                </button>
              )}
              {onOpenKbTab && (
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  style={{ justifyContent: "flex-start" }}
                  onClick={() => {
                    setPlusOpen(false);
                    onOpenKbTab();
                  }}
                >
                  <FolderOpen size={14} /> Open Knowledge Vault
                </button>
              )}
            </div>
          )}

          <form
            onSubmit={(e: FormEvent) => {
              e.preventDefault();
              void sendQuestion(input);
            }}
            className="copilot-pill-composer"
          >
            <input
              ref={fileInputRef}
              type="file"
              multiple
              hidden
              onChange={(e) => void handleFilesUpload(e.target.files)}
            />
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              style={{ borderRadius: "50%", width: 34, height: 34, padding: 0, justifyContent: "center" }}
              disabled={uploadingFile || busy}
              onClick={() => {
                setModelMenuOpen(false);
                setPlusOpen((v) => !v);
              }}
              title="Add files, MCP tools, or commands"
              aria-label="Add files or tools"
            >
              {uploadingFile ? <Sparkles size={15} /> : <Plus size={16} />}
            </button>
            <input
              style={{
                flex: 1,
                minWidth: 0,
                background: "transparent",
                border: "none",
                outline: "none",
                padding: "0.42rem 0.25rem",
                fontSize: "0.94rem",
              }}
              placeholder="Ask KEYRA"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={busy}
            />
            <div style={{ position: "relative" }}>
              <button
                type="button"
                aria-label="AI Model"
                aria-expanded={modelMenuOpen}
                className="btn btn-ghost btn-sm"
                title={activeModelOption?.description || "Choose local offline AI model"}
                onClick={() => {
                  setPlusOpen(false);
                  setModelMenuOpen((v) => !v);
                }}
                style={{
                  borderRadius: "999px",
                  background: "rgba(255,255,255,0.06)",
                  border: "1px solid var(--border)",
                  padding: "0.28rem 0.62rem",
                  fontSize: "0.76rem",
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "0.38rem",
                  whiteSpace: "nowrap",
                }}
              >
                <span style={{ fontWeight: 600, color: "var(--text-strong)" }}>
                  {activeModelOption?.label ?? activeModel}
                </span>
                {activeModelOption?.tier && (
                  <span
                    className="mono"
                    style={{
                      fontSize: "0.66rem",
                      color: "var(--primary)",
                      padding: "0.06rem 0.36rem",
                      borderRadius: "999px",
                      background: "rgba(212, 162, 76, 0.14)",
                      border: "1px solid var(--border-brass)",
                    }}
                  >
                    {activeModelOption.tier}
                  </span>
                )}
                <ChevronDown size={13} style={{ color: "var(--muted)" }} />
              </button>

              {modelMenuOpen && (
                <div
                  className="copilot-popover"
                  role="listbox"
                  aria-label="Select AI Model"
                  style={{
                    position: "absolute",
                    bottom: "calc(100% + 10px)",
                    right: 0,
                    width: "min(330px, 88vw)",
                    zIndex: 35,
                    padding: "0.5rem",
                    display: "flex",
                    flexDirection: "column",
                    gap: "0.25rem",
                  }}
                >
                  <div
                    className="mono"
                    style={{
                      fontSize: "0.68rem",
                      color: "var(--muted)",
                      textTransform: "uppercase",
                      letterSpacing: "0.05em",
                      padding: "0.2rem 0.45rem",
                    }}
                  >
                    Choose Offline AI Model
                  </div>
                  {modelOptions.map((m) => {
                    const selected = m.id === activeModel;
                    return (
                      <button
                        key={m.id}
                        type="button"
                        role="option"
                        aria-selected={selected}
                        disabled={!m.available}
                        onClick={() => {
                          setSelectedModel(m.id);
                          setModelMenuOpen(false);
                        }}
                        className="btn btn-ghost btn-sm"
                        style={{
                          width: "100%",
                          height: "auto",
                          padding: "0.48rem 0.58rem",
                          borderRadius: "12px",
                          display: "flex",
                          alignItems: "flex-start",
                          justifyContent: "space-between",
                          gap: "0.5rem",
                          textAlign: "left",
                          background: selected ? "rgba(212, 162, 76, 0.12)" : "transparent",
                          border: selected ? "1px solid var(--border-brass)" : "1px solid transparent",
                          opacity: m.available ? 1 : 0.48,
                        }}
                      >
                        <span style={{ display: "flex", flexDirection: "column", gap: "0.14rem", minWidth: 0 }}>
                          <span style={{ display: "flex", alignItems: "center", gap: "0.4rem", flexWrap: "wrap" }}>
                            <strong style={{ fontSize: "0.8rem", color: "var(--text-strong)" }}>
                              {m.label}
                            </strong>
                            <span
                              className="mono"
                              style={{
                                fontSize: "0.66rem",
                                color: m.tier.includes("Detailed") ? "var(--warn)" : "var(--primary)",
                                padding: "0.05rem 0.38rem",
                                borderRadius: "999px",
                                background: "rgba(255,255,255,0.06)",
                                border: "1px solid var(--border)",
                              }}
                            >
                              {m.tier}
                            </span>
                            {!m.available && (
                              <span style={{ fontSize: "0.68rem", color: "var(--muted)" }}>(Offline)</span>
                            )}
                          </span>
                          {m.description && (
                            <span style={{ fontSize: "0.73rem", color: "var(--muted)", whiteSpace: "normal", lineHeight: 1.32 }}>
                              {m.description}
                            </span>
                          )}
                        </span>
                        {selected && <Check size={14} style={{ color: "var(--primary)", flexShrink: 0, marginTop: "0.15rem" }} />}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
            <button
              type="button"
              className="btn btn-sm"
              style={{ borderRadius: "999px", borderColor: "var(--border-brass)", padding: "0.3rem 0.6rem" }}
              onClick={() => setSiriOpen(true)}
              aria-label="Open J.A.R.V.I.S. voice popup"
              title="Open Siri-style Voice (Alt+V)"
            >
              <Mic size={14} style={{ color: "var(--primary)" }} />
            </button>
            {busy ? (
              <button
                type="button"
                className="btn btn-danger btn-sm"
                style={{ borderRadius: "999px" }}
                onClick={() => abortRef.current?.abort()}
              >
                <Square size={13} /> Stop
              </button>
            ) : input.trim() ? (
              <button
                type="submit"
                className="btn btn-primary btn-sm"
                style={{ borderRadius: "999px", padding: "0.38rem 0.85rem" }}
              >
                <Send size={14} /> Send
              </button>
            ) : null}
          </form>
        </div>

        <div className="copilot-mode-pills" role="group" aria-label="Agent Mode">
          <button
            type="button"
            className="copilot-mode-pill"
            title={MODE_META.auto.short}
            aria-pressed={agentMode === "auto"}
            onClick={() => setAgentMode("auto")}
          >
            Chat
          </button>
          <button
            type="button"
            className="copilot-mode-pill"
            title={MODE_META.data_tools.short}
            aria-pressed={agentMode === "data_tools"}
            onClick={() => setAgentMode("data_tools")}
          >
            Task
          </button>
          <button
            type="button"
            className="copilot-mode-pill"
            title={MODE_META.sop_only.short}
            aria-pressed={agentMode === "sop_only"}
            onClick={() => setAgentMode("sop_only")}
          >
            SOP
          </button>
        </div>
        <div className="copilot-mode-caption" role="status" aria-live="polite">
          <span className="copilot-mode-dot" aria-hidden="true" />
          <span>{MODE_META[agentMode].short}</span>
        </div>
      </div>
    );
  }

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        height: "100%",
        gap: "0.75rem",
        outline: dragOver ? "2px dashed var(--primary)" : "none",
        borderRadius: "var(--radius-sm)",
      }}
      onDragOver={(e: DragEvent<HTMLDivElement>) => {
        e.preventDefault();
        setDragOver(true);
      }}
      onDragLeave={() => setDragOver(false)}
      onDrop={(e: DragEvent<HTMLDivElement>) => {
        e.preventDefault();
        setDragOver(false);
        void handleFilesUpload(e.dataTransfer.files);
      }}
    >
      {!fullscreenHero && (
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "0.5rem",
            paddingBottom: "0.5rem",
            borderBottom: "1px solid var(--border)",
          }}
        >
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem", alignItems: "center" }}>
            <span className="badge badge-info mono">
              <Cpu size={11} /> {activeModel === "offline_rag" ? "Offline RAG v4" : activeModel}
            </span>
            <span className="badge badge-ok tabular">MCP: {caps?.mcp_tools.length ?? 6} Tools</span>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowToolsTray((v) => !v)}>
              <Wrench size={12} /> {showToolsTray ? "Hide MCP" : "MCP Tools"}
            </button>
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            style={{ borderRadius: "999px", borderColor: "var(--border-brass)" }}
            onClick={() => setSiriOpen(true)}
            aria-label="Open voice assistant"
          >
            <Mic size={13} style={{ color: "var(--primary)" }} /> Voice (Alt+V)
          </button>
        </div>
      )}

      {showToolsTray && caps && (
        <div
          className="copilot-popover"
          style={{
            maxWidth: 780,
            margin: "0 auto",
            width: "100%",
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))",
            gap: "0.45rem",
            padding: "0.65rem",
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

      {error && <div className="alert-banner" style={{ maxWidth: 780, margin: "0 auto", width: "100%" }}>{error}</div>}

      {showCenteredEmptyHero ? (
        <div
          style={{
            flex: 1,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            gap: "0.78rem",
            padding: "0.5rem 0.5rem 1.15rem",
          }}
        >
          <div className="copilot-hero-robot">
            <img src="/brand/keyra.webp" alt="KEYRA AI Assistant" />
          </div>

          <div style={{ textAlign: "center" }}>
            <h1
              style={{
                margin: 0,
                fontSize: "2.05rem",
                fontWeight: 400,
                letterSpacing: "-0.02em",
                color: "var(--text-strong)",
              }}
            >
              How can KEYRA help today?
            </h1>
            <p style={{ margin: "0.28rem auto 0", color: "var(--muted)", fontSize: "0.86rem", maxWidth: "50ch" }}>
              Offline SOPs, live Glenmarie unit ledgers, and voice commands — RM 0 cloud.
            </p>
          </div>

          {renderComposerBlock(680)}

          <div className="copilot-starter-grid" aria-label="Suggested Prompts">
            {STARTER_CARDS.map((card) => {
              const isModeActive = card.mode === agentMode;
              return (
                <button
                  key={card.title}
                  type="button"
                  className={`copilot-starter-card${isModeActive ? " copilot-starter-card--active" : ""}`}
                  onClick={() => {
                    setAgentMode(card.mode);
                    void sendQuestion(card.prompt, { overrideMode: card.mode });
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "0.45rem", width: "100%" }}>
                    <span className="copilot-starter-tag mono">{card.badge}</span>
                    <Sparkles size={12} style={{ color: "var(--primary)", opacity: isModeActive ? 1 : 0.72 }} />
                  </div>
                  <strong style={{ fontSize: "0.82rem", color: "var(--text-strong)", lineHeight: 1.28 }}>
                    {card.title}
                  </strong>
                  <span style={{ fontSize: "0.73rem", color: "var(--muted)", lineHeight: 1.3 }}>
                    {card.hint}
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      ) : (
        <>
          <div ref={scrollRef} style={{ flex: 1, overflowY: "auto", minHeight: 220, paddingRight: "0.25rem" }}>
            <div style={{ maxWidth: 780, margin: "0 auto", width: "100%", display: "flex", flexDirection: "column", gap: "1rem", minHeight: "100%" }}>
              {turns.length === 0 ? (
                <div style={{ margin: "auto 0", textAlign: "center", padding: "1.5rem 0.5rem", display: "flex", flexDirection: "column", alignItems: "center", gap: "0.6rem" }}>
                  <img
                    src="/brand/keyra.webp"
                    alt="KEYRA"
                    style={{
                      height: 64,
                      width: "auto",
                      objectFit: "contain",
                      background: "transparent",
                      filter: "drop-shadow(0 6px 14px rgba(0, 0, 0, 0.32))",
                    }}
                  />
                  <h3 className="serif" style={{ margin: 0, fontSize: "1.55rem", fontWeight: 400, color: "var(--text-strong)" }}>
                    Ask KEYRA anything
                  </h3>
                </div>
              ) : (
                turns.map((t, i) => (
                  <div
                    key={i}
                    style={{
                      alignSelf: t.role === "user" ? "flex-end" : "stretch",
                      maxWidth: t.role === "user" ? "76%" : "100%",
                      display: "flex",
                      gap: "0.75rem",
                      alignItems: "flex-start",
                      justifyContent: t.role === "user" ? "flex-end" : "flex-start",
                    }}
                  >
                    {t.role === "assistant" && (
                      <img
                        src="/brand/keyra.webp"
                        alt="KEYRA"
                        style={{
                          width: 34,
                          height: "auto",
                          objectFit: "contain",
                          background: "transparent",
                          flexShrink: 0,
                          marginTop: "0.1rem",
                          filter: "drop-shadow(0 4px 10px rgba(0, 0, 0, 0.3))",
                        }}
                      />
                    )}
                    <div
                      style={{
                        flex: t.role === "assistant" ? 1 : undefined,
                        minWidth: 0,
                        padding: t.role === "user" ? "0.7rem 1.05rem" : "0.75rem 1rem",
                        borderRadius: t.role === "user" ? "20px 20px 6px 20px" : "var(--radius-md)",
                        background: t.role === "user" ? "var(--primary-soft)" : "var(--bg-elevated)",
                        border: `1px solid ${t.role === "user" ? "var(--border-brass)" : "var(--border)"}`,
                      }}
                    >
                      {t.role === "assistant" && t.normalization?.changed && (
                        <div
                          style={{
                            marginBottom: "0.5rem",
                            padding: "0.35rem 0.55rem",
                            borderRadius: "var(--radius-xs)",
                            background: "rgba(212, 162, 76, 0.08)",
                            border: "1px solid var(--border-brass)",
                            fontSize: "0.75rem",
                            color: "var(--muted)",
                            display: "flex",
                            flexWrap: "wrap",
                            gap: "0.35rem",
                            alignItems: "center",
                          }}
                        >
                          <Sparkles size={11} style={{ color: "var(--primary)" }} />
                          <span>
                            Understood as: <strong style={{ color: "var(--text-strong)" }}>&ldquo;{t.normalization.normalized}&rdquo;</strong>
                          </span>
                          {t.normalization.notes.slice(0, 3).map((n) => (
                            <span key={n} className="badge badge-info mono">{n}</span>
                          ))}
                        </div>
                      )}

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

                      {t.role === "assistant" && t.streaming && (
                        <div style={{ marginBottom: t.content ? "0.6rem" : 0 }}>
                          <KeyraRunningLoader
                            compact={Boolean(t.content)}
                            stageText={t.agent_steps?.slice(-1)[0]?.step ? `Running: ${t.agent_steps.slice(-1)[0].step}` : "KEYRA is running through SOPs & live ledgers..."}
                          />
                        </div>
                      )}

                      {t.role === "assistant" ? (
                        t.content ? <RichMarkdown text={t.content} /> : null
                      ) : (
                        <div style={{ lineHeight: 1.55 }}>{t.content}</div>
                      )}

                      {t.cards && t.cards.length > 0 && <InteractiveAiCards cards={t.cards} />}

                      {t.role === "assistant" && !t.streaming && (t.model_used || t.rag_engine || t.contextualized) && (
                        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem", marginTop: "0.55rem" }}>
                          {t.model_used ? (
                            <span className="badge badge-info mono">{t.model_used}</span>
                          ) : t.rag_engine ? (
                            <span className="badge badge-info mono">
                              {t.rag_engine === "hybrid_rrf_ollama"
                                ? "Local Ollama + RRF"
                                : t.rag_engine === "instant_cache"
                                  ? "Instant Verified Cache"
                                  : t.rag_engine === "mcp_sql_tools"
                                    ? "Live MCP / SQL Tools"
                                    : "Advanced Offline RAG v4"}
                            </span>
                          ) : null}
                          {t.contextualized && <span className="badge badge-ok">Thread Context Linked</span>}
                        </div>
                      )}

                      {t.sources && t.sources.length > 0 ? (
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
                      ) : t.grounded_policy && !t.streaming ? (
                        <div style={{ marginTop: "0.6rem" }}>
                          <span className="badge badge-ok" title="Response is grounded in verified Glenmarie SOPs (filenames restricted to Super Admin)">
                            <ShieldCheck size={12} /> Verified Glenmarie Policy
                          </span>
                        </div>
                      ) : null}

                      {t.role === "assistant" && !t.streaming && (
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
                          <button
                            type="button"
                            className={`btn btn-ghost btn-sm ${speakingIdx === i ? "btn-primary" : ""}`}
                            onClick={() => void speakReply(t.speech_text || t.content, t.persona === "friendly_my" && voiceLang === "ms-MY" ? "ms" : "en", i)}
                          >
                            {speakingIdx === i ? <Square size={12} /> : <Volume2 size={13} />} {speakingIdx === i ? "Stop Voice" : "Speak"}
                          </button>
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

                      {t.role === "assistant" && !t.streaming && i === turns.length - 1 && t.follow_ups && t.follow_ups.length > 0 && (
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
                  </div>
                ))
              )}
            </div>
          </div>

          {renderComposerBlock(780)}
        </>
      )}

      <JarvisSiriPopup
        open={siriOpen}
        onClose={() => setSiriOpen(false)}
        voiceLang={voiceLang}
        onVoiceLangChange={setVoiceLang}
        busy={busy}
        activeStep={activeStepDetail}
        lastReply={
          lastAssistant
            ? {
                content: lastAssistant.content,
                speech_text: lastAssistant.speech_text,
                normalization: lastAssistant.normalization,
                lang: lastAssistant.persona === "friendly_my" && voiceLang === "ms-MY" ? "ms" : "en",
              }
            : null
        }
        onSubmitTranscript={async (text) => {
          setPersona("jarvis");
          await sendQuestion(text, { speakAfter: true, overridePersona: "jarvis" });
        }}
        onSpeakText={async (text, lang) => speakReply(text, lang, Math.max(0, turns.length - 1))}
        isSpeaking={speakingIdx !== null}
        onStopSpeaking={stopSpeaking}
      />
    </div>
  );
}
