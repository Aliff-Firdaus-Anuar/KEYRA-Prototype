import { useEffect, useRef, useState } from "react";
import { Mic, MicOff, RotateCcw, Send, Sparkles, Square, Volume2, X } from "lucide-react";
import { apiFetch, ApiError } from "../api/client";
import { useAuth } from "../features/auth/AuthContext";
import type { QueryNormalization } from "../types";
import { KeyraRunningLoader } from "./KeyraRunningLoader";
import { RichMarkdown } from "./RichMarkdown";

interface JarvisReplyPreview {
  content: string;
  speech_text?: string;
  normalization?: QueryNormalization;
  lang?: "en" | "ms";
}

interface SpeechRecognitionInstance {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: (ev: {
    resultIndex: number;
    results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }>;
  }) => void;
  onerror: (ev: { error?: string }) => void;
  onend: () => void;
  start: () => void;
  stop: () => void;
}

export function JarvisSiriPopup({
  open,
  onClose,
  voiceLang,
  onVoiceLangChange,
  busy,
  activeStep,
  lastReply,
  onSubmitTranscript,
  onSpeakText,
  isSpeaking,
  onStopSpeaking,
}: {
  open: boolean;
  onClose: () => void;
  voiceLang: "en-MY" | "ms-MY";
  onVoiceLangChange: (lang: "en-MY" | "ms-MY") => void;
  busy: boolean;
  activeStep?: string;
  lastReply?: JarvisReplyPreview | null;
  onSubmitTranscript: (text: string) => Promise<void>;
  onSpeakText: (text: string, lang: "en" | "ms") => Promise<void>;
  isSpeaking: boolean;
  onStopSpeaking: () => void;
}) {
  const { user } = useAuth();
  const canUploadVoice = user?.role === "super_admin";
  const [listening, setListening] = useState(false);
  const [recordingWhisper, setRecordingWhisper] = useState(false);
  const [autoSendOnPause, setAutoSendOnPause] = useState(true);
  const [finalText, setFinalText] = useState("");
  const [interimText, setInterimText] = useState("");
  const [statusNote, setStatusNote] = useState("Tap the orb or speak naturally in EN / BM / Manglish.");
  const [bars, setBars] = useState<number[]>(() => Array.from({ length: 14 }, () => 0.18));

  const recRef = useRef<SpeechRecognitionInstance | null>(null);
  const mediaRecRef = useRef<MediaRecorder | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const rafRef = useRef<number | null>(null);
  const autoSendTimerRef = useRef<number | null>(null);
  const finalTextRef = useRef("");

  useEffect(() => {
    finalTextRef.current = finalText;
  }, [finalText]);

  function clearAutoTimer() {
    if (autoSendTimerRef.current !== null) {
      window.clearTimeout(autoSendTimerRef.current);
      autoSendTimerRef.current = null;
    }
  }

  function stopMicMeter() {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (audioCtxRef.current) {
      void audioCtxRef.current.close().catch(() => undefined);
      audioCtxRef.current = null;
    }
    if (mediaStreamRef.current) {
      for (const track of mediaStreamRef.current.getTracks()) track.stop();
      mediaStreamRef.current = null;
    }
    setBars(Array.from({ length: 14 }, () => 0.18));
  }

  function stopAllCapture() {
    clearAutoTimer();
    try {
      recRef.current?.stop();
    } catch {
      /* ignore */
    }
    recRef.current = null;
    try {
      if (mediaRecRef.current && mediaRecRef.current.state !== "inactive") {
        mediaRecRef.current.stop();
      }
    } catch {
      /* ignore */
    }
    mediaRecRef.current = null;
    setListening(false);
    setRecordingWhisper(false);
    stopMicMeter();
  }

  async function startMicMeter() {
    try {
      if (!navigator.mediaDevices?.getUserMedia) return;
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaStreamRef.current = stream;
      const AudioCtor = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
      if (!AudioCtor) return;
      const ctx = new AudioCtor();
      audioCtxRef.current = ctx;
      const source = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 64;
      source.connect(analyser);
      const data = new Uint8Array(analyser.frequencyBinCount);

      const tick = () => {
        analyser.getByteFrequencyData(data);
        const nextBars = Array.from({ length: 14 }, (_, idx) => {
          const val = data[idx + 1] ?? 0;
          return Math.max(0.16, Math.min(1, val / 180));
        });
        setBars(nextBars);
        rafRef.current = requestAnimationFrame(tick);
      };
      tick();
    } catch {
      /* gracefully keep orb animation without hardware meter */
    }
  }

  async function submitVoiceQuery(textOverride?: string) {
    const q = (textOverride ?? `${finalTextRef.current} ${interimText}`).trim();
    if (!q || busy) return;
    clearAutoTimer();
    stopAllCapture();
    setInterimText("");
    setStatusNote("Sending clear voice instruction to KEYRA...");
    await onSubmitTranscript(q);
    setFinalText("");
  }

  function startWebSpeech() {
    if (busy) return;
    stopSpeakingCleanup();
    stopAllCapture();
    setFinalText("");
    setInterimText("");

    const w = window as unknown as {
      SpeechRecognition?: new () => SpeechRecognitionInstance;
      webkitSpeechRecognition?: new () => SpeechRecognitionInstance;
    };
    const SpeechRec = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!SpeechRec) {
      setStatusNote(
        canUploadVoice
          ? "Live Web Speech is unavailable here — tap Offline Whisper Clip or type below."
          : "Live Web Speech is unavailable here — type your instruction below.",
      );
      return;
    }

    const rec = new SpeechRec();
    rec.lang = voiceLang;
    rec.continuous = true;
    rec.interimResults = true;
    rec.onresult = (ev) => {
      let finals = "";
      let interims = "";
      for (let idx = 0; idx < ev.results.length; idx += 1) {
        const piece = ev.results[idx][0]?.transcript || "";
        if (ev.results[idx].isFinal) finals += `${piece} `;
        else interims += `${piece} `;
      }
      const cleanFinal = finals.trim();
      const cleanInterim = interims.trim();
      setFinalText(cleanFinal);
      setInterimText(cleanInterim);

      clearAutoTimer();
      if (autoSendOnPause && cleanFinal && !cleanInterim) {
        autoSendTimerRef.current = window.setTimeout(() => {
          void submitVoiceQuery(cleanFinal);
        }, 1400);
      }
    };
    rec.onerror = (ev) => {
      setListening(false);
      stopMicMeter();
      setStatusNote(
        ev?.error === "not-allowed"
          ? "Microphone permission denied — allow mic access in browser bar or type below."
          : canUploadVoice
            ? "No clear speech detected — tap Speak Again or Offline Whisper Clip."
            : "No clear speech detected — tap Speak Again or type below.",
      );
    };
    rec.onend = () => {
      setListening(false);
      stopMicMeter();
    };

    try {
      recRef.current = rec;
      setListening(true);
      setStatusNote(`Listening clearly in ${voiceLang === "ms-MY" ? "Bahasa Melayu" : "English (MY)"}...`);
      void startMicMeter();
      rec.start();
    } catch {
      setListening(false);
      setStatusNote(
        canUploadVoice
          ? "Could not open live Speech Recognition — tap Offline Whisper Clip or type below."
          : "Could not open live Speech Recognition — type your instruction below.",
      );
    }
  }

  async function toggleWhisperClip() {
    if (!canUploadVoice) {
      setStatusNote("Voice clip uploads are restricted to the Super Admin.");
      return;
    }
    if (recordingWhisper && mediaRecRef.current) {
      mediaRecRef.current.stop();
      setRecordingWhisper(false);
      return;
    }
    stopAllCapture();
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setStatusNote("Audio recording is unavailable in this browser session.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaStreamRef.current = stream;
      const chunks: BlobPart[] = [];
      const mr = new MediaRecorder(stream);
      mr.ondataavailable = (ev) => {
        if (ev.data.size > 0) chunks.push(ev.data);
      };
      mr.onstop = async () => {
        stopMicMeter();
        const blob = new Blob(chunks, { type: "audio/webm" });
        const fd = new FormData();
        fd.append("file", blob, "jarvis_voice.webm");
        fd.append("lang", voiceLang === "ms-MY" ? "ms" : "en");
        setStatusNote("Transcribing offline via faster-whisper...");
        try {
          const res = await apiFetch<{ transcript: string; normalized?: string; engine: string; message: string }>(
            "/api/copilot/voice-transcribe",
            { method: "POST", body: fd },
          );
          const picked = (res.normalized || res.transcript || "").trim();
          if (picked) {
            setFinalText(picked);
            setStatusNote(`Transcribed via ${res.engine}. Ready to send.`);
          } else {
            setStatusNote(res.message || "No speech captured in clip.");
          }
        } catch (err) {
          setStatusNote(err instanceof ApiError ? err.message : "Offline transcription failed.");
        }
      };
      mediaRecRef.current = mr;
      setRecordingWhisper(true);
      setStatusNote("Recording offline audio clip — tap Stop Clip when finished.");
      void startMicMeter();
      mr.start();
    } catch {
      setStatusNote("Microphone access unavailable — type your instruction directly below.");
    }
  }

  function stopSpeakingCleanup() {
    if (isSpeaking) onStopSpeaking();
  }

  useEffect(() => {
    if (!open) {
      stopAllCapture();
      return;
    }
    setStatusNote(`J.A.R.V.I.S. active (${voiceLang === "ms-MY" ? "Bahasa Melayu" : "English MY"}). Tap orb to speak or type.`);
    return () => {
      stopAllCapture();
    };
  }, [open]);

  if (!open) return null;

  const combinedText = `${finalText}${interimText ? (finalText ? " " : "") + interimText : ""}`;
  const stateLabel = busy
    ? "Running"
    : isSpeaking
      ? "Speaking"
      : listening || recordingWhisper
        ? "Listening"
        : "J.A.R.V.I.S. Voice";

  return (
    <div className="jarvis-siri-overlay" role="dialog" aria-modal="true" aria-label="J.A.R.V.I.S. Voice Assistant">
      <div className="jarvis-siri-card">
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "0.6rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
            <button
              type="button"
              className="jarvis-siri-orb"
              onClick={() => {
                if (listening) stopAllCapture();
                else startWebSpeech();
              }}
              aria-label={listening ? "Stop listening" : "Start listening"}
              style={{ border: "none", background: "rgba(8, 12, 22, 0.85)", cursor: "pointer", padding: 0 }}
            >
              <span className="jarvis-siri-ring" />
              {listening || recordingWhisper ? (
                <MicOff size={22} style={{ color: "#f87171", zIndex: 1 }} />
              ) : isSpeaking ? (
                <Volume2 size={22} style={{ color: "#63aee8", zIndex: 1 }} />
              ) : (
                <Mic size={22} style={{ color: "#d4a24c", zIndex: 1 }} />
              )}
            </button>

            <div>
              <div style={{ display: "flex", alignItems: "center", gap: "0.45rem" }}>
                <strong style={{ fontSize: "0.98rem", color: "var(--text-strong)" }}>J.A.R.V.I.S. Acoustic Link</strong>
                <span className="badge badge-info mono">{stateLabel}</span>
              </div>
              <div style={{ fontSize: "0.78rem", color: "var(--muted)", marginTop: "0.15rem" }}>{statusNote}</div>
              <div className="jarvis-siri-bars" aria-hidden="true" style={{ marginTop: "0.3rem" }}>
                {bars.map((amp, bIdx) => (
                  <span
                    key={bIdx}
                    style={{
                      width: 4,
                      height: `${Math.round((isSpeaking ? 0.45 + ((bIdx % 3) * 0.2) : amp) * 24)}px`,
                      borderRadius: 999,
                      background: listening
                        ? "linear-gradient(180deg, #d4a24c, #63aee8)"
                        : isSpeaking
                          ? "linear-gradient(180deg, #63aee8, #34d399)"
                          : "var(--border-strong)",
                      transition: "height 90ms ease",
                    }}
                  />
                ))}
              </div>
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "0.35rem" }}>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => onVoiceLangChange(voiceLang === "en-MY" ? "ms-MY" : "en-MY")}
            >
              {voiceLang === "en-MY" ? "EN-MY" : "BM"}
            </button>
            <button type="button" className="btn btn-ghost btn-sm" aria-label="Close J.A.R.V.I.S. voice popup" onClick={onClose}>
              <X size={16} />
            </button>
          </div>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: "0.45rem" }}>
          <textarea
            rows={2}
            className="textarea"
            aria-label="Voice transcript"
            placeholder="Speak clearly or type here to verify your instruction..."
            value={combinedText}
            onChange={(e) => {
              clearAutoTimer();
              setInterimText("");
              setFinalText(e.target.value);
            }}
            style={{ background: "rgba(255, 255, 255, 0.04)", fontSize: "0.9rem" }}
          />
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: "0.45rem" }}>
            <label style={{ display: "inline-flex", alignItems: "center", gap: "0.35rem", fontSize: "0.76rem", color: "var(--muted)" }}>
              <input type="checkbox" checked={autoSendOnPause} onChange={(e) => setAutoSendOnPause(e.target.checked)} />
              Auto-send after pause
            </label>
            <div className="row-actions" style={{ gap: "0.35rem", flexWrap: "wrap" }}>
              <button
                type="button"
                className="btn btn-sm"
                disabled={busy}
                onClick={() => (listening ? stopAllCapture() : startWebSpeech())}
              >
                {listening ? <MicOff size={13} /> : <RotateCcw size={13} />} {listening ? "Stop Mic" : "Listen Again"}
              </button>
              {canUploadVoice && (
                <button
                  type="button"
                  className={`btn btn-sm ${recordingWhisper ? "btn-danger" : "btn-ghost"}`}
                  disabled={busy}
                  onClick={() => void toggleWhisperClip()}
                >
                  {recordingWhisper ? <Square size={12} /> : <Mic size={13} />} {recordingWhisper ? "Stop Clip" : "Whisper Clip"}
                </button>
              )}
              <button
                type="button"
                className="btn btn-primary btn-sm"
                disabled={busy || !combinedText.trim()}
                onClick={() => void submitVoiceQuery()}
              >
                <Send size={13} /> Send
              </button>
            </div>
          </div>
        </div>

        {busy && <KeyraRunningLoader compact stageText={activeStep || "KEYRA is running tools & SOPs..."} />}

        {!busy && lastReply && (
          <div
            style={{
              padding: "0.68rem 0.85rem",
              borderRadius: "var(--radius-sm)",
              border: "1px solid var(--border)",
              background: "rgba(255, 255, 255, 0.04)",
              maxHeight: 190,
              overflowY: "auto",
            }}
          >
            {lastReply.normalization?.changed && (
              <div style={{ fontSize: "0.74rem", color: "var(--primary)", marginBottom: "0.35rem", display: "flex", alignItems: "center", gap: "0.3rem" }}>
                <Sparkles size={11} /> Understood as: &ldquo;{lastReply.normalization.normalized}&rdquo;
              </div>
            )}
            <RichMarkdown text={lastReply.content} />
            <div className="row-actions" style={{ marginTop: "0.45rem", gap: "0.35rem" }}>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() =>
                  isSpeaking
                    ? onStopSpeaking()
                    : void onSpeakText(lastReply.speech_text || lastReply.content, lastReply.lang || (voiceLang === "ms-MY" ? "ms" : "en"))
                }
              >
                {isSpeaking ? <Square size={12} /> : <Volume2 size={13} />} {isSpeaking ? "Stop Voice" : "Replay Voice"}
              </button>
              <button type="button" className="btn btn-secondary btn-sm" onClick={startWebSpeech}>
                <Mic size={12} /> Ask Follow-Up
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
