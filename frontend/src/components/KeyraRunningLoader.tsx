import { useState } from "react";

export function KeyraRunningLoader({
  stageText = "KEYRA is running through SOPs & live ledgers...",
  compact = false,
}: {
  stageText?: string;
  compact?: boolean;
}) {
  const [fallbackImg, setFallbackImg] = useState(false);

  return (
    <div
      className="keyra-run-loader"
      role="status"
      aria-live="polite"
      style={compact ? { padding: "0.4rem 0.78rem 0.4rem 0.48rem" } : undefined}
    >
      <div
        className="keyra-run-avatar"
        style={compact ? { width: 38, height: 38, borderRadius: 10 } : undefined}
      >
        <img
          src={fallbackImg ? "/brand/keyra-small.webp" : "/brand/KEYRA_loading_animation.gif"}
          alt="KEYRA running"
          onError={() => setFallbackImg(true)}
        />
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: "0.3rem", minWidth: 160 }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "0.5rem" }}>
          <strong className="mono" style={{ fontSize: compact ? "0.7rem" : "0.74rem", color: "var(--primary)", letterSpacing: "0.05em" }}>
            KEYRA RUNNING
          </strong>
        </div>
        <span style={{ fontSize: compact ? "0.74rem" : "0.8rem", color: "var(--text)", whiteSpace: "normal", lineHeight: 1.3 }}>
          {stageText}
        </span>
        <div className="keyra-run-progress" aria-hidden="true">
          <span className="keyra-run-progress-bar" />
        </div>
      </div>
    </div>
  );
}
