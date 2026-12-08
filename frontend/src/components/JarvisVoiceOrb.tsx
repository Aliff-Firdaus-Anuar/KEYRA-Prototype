export type JarvisOrbState = "idle" | "listening" | "thinking" | "speaking";

export function JarvisVoiceOrb({
  state,
  onClick,
}: {
  state: JarvisOrbState;
  onClick?: () => void;
}) {
  const palette =
    state === "listening"
      ? { ring: "#ef4444", glow: "rgba(239, 68, 68, 0.35)", label: "Listening" }
      : state === "speaking"
        ? { ring: "#38bdf8", glow: "rgba(56, 189, 248, 0.38)", label: "J.A.R.V.I.S. Speaking" }
        : state === "thinking"
          ? { ring: "#d4a853", glow: "rgba(212, 168, 83, 0.35)", label: "Reasoning" }
          : { ring: "#10b981", glow: "rgba(16, 185, 129, 0.22)", label: "J.A.R.V.I.S. Ready" };

  return (
    <button
      type="button"
      className="btn btn-ghost btn-sm"
      onClick={onClick}
      title={palette.label}
      aria-label={`Voice status: ${palette.label}`}
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: "0.4rem",
        padding: "0.22rem 0.55rem",
        borderRadius: "999px",
        border: `1px solid ${palette.ring}`,
        boxShadow: state === "idle" ? "none" : `0 0 14px ${palette.glow}`,
      }}
    >
      <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
        <circle cx="12" cy="12" r="9" fill="none" stroke={palette.ring} strokeWidth="1.6" strokeDasharray={state === "thinking" ? "10 6" : undefined} opacity="0.85">
          {state !== "idle" && (
            <animateTransform attributeName="transform" type="rotate" from="0 12 12" to="360 12 12" dur={state === "thinking" ? "2s" : "5s"} repeatCount="indefinite" />
          )}
        </circle>
        <circle cx="12" cy="12" r={state === "speaking" ? "5.2" : "4"} fill={palette.ring} opacity="0.9">
          {state !== "idle" && (
            <animate attributeName="r" values="3.4;5.6;3.4" dur="1.3s" repeatCount="indefinite" />
          )}
        </circle>
      </svg>
      <span className="mono" style={{ fontSize: "0.72rem", color: "var(--text-strong)" }}>
        {palette.label}
      </span>
    </button>
  );
}
