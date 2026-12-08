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
    <div className="keyra-run-loader" role="status" aria-live="polite" style={compact ? { padding: "0.35rem 0.65rem" } : undefined}>
      <div className="keyra-run-avatar" style={compact ? { width: 32, height: 32 } : undefined}>
        <img
          src={fallbackImg ? "/brand/keyra-small.webp" : "/brand/KEYRA_loading_animation.gif"}
          alt="KEYRA robot running"
          onError={() => setFallbackImg(true)}
        />
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: "0.24rem", minWidth: 0 }}>
        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
          <strong className="mono" style={{ fontSize: compact ? "0.72rem" : "0.76rem", color: "var(--primary)", letterSpacing: "0.04em" }}>
            KEYRA RUNNING
          </strong>
          <div className="keyra-run-track" aria-hidden="true">
            <span className="keyra-run-streak" style={{ width: 14, animationDelay: "0ms" }} />
            <span className="keyra-run-streak" style={{ width: 22, animationDelay: "180ms" }} />
            <span className="keyra-run-streak" style={{ width: 10, animationDelay: "340ms" }} />
          </div>
        </div>
        <span style={{ fontSize: compact ? "0.74rem" : "0.8rem", color: "var(--text)", whiteSpace: "normal", lineHeight: 1.3 }}>
          {stageText}
        </span>
      </div>
    </div>
  );
}
