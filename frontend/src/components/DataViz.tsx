/** Bespoke accessible SVG data-visualization primitives (Architectural Luxury v3). */

export function RadialGauge({
  value,
  max = 100,
  label,
  sublabel,
  tone = "primary",
  size = 108,
}: {
  value: number;
  max?: number;
  label: string;
  sublabel?: string;
  tone?: "primary" | "ok" | "accent" | "warn";
  size?: number;
}) {
  const pct = Math.max(0, Math.min(100, (value / Math.max(max, 1)) * 100));
  const strokeWidth = 7;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (pct / 100) * circumference;

  const strokeColor =
    tone === "ok"
      ? "var(--ok)"
      : tone === "accent"
        ? "var(--accent)"
        : tone === "warn"
          ? "var(--warn)"
          : "var(--primary)";

  return (
    <div style={{ display: "inline-flex", alignItems: "center", gap: "0.95rem" }}>
      <div style={{ position: "relative", width: size, height: size, flexShrink: 0 }}>
        <svg
          width={size}
          height={size}
          viewBox={`0 0 ${size} ${size}`}
          role="img"
          aria-label={`${label}: ${pct.toFixed(1)}%`}
          style={{ transform: "rotate(-90deg)" }}
        >
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke="var(--border-strong)"
            strokeWidth={strokeWidth}
          />
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke={strokeColor}
            strokeWidth={strokeWidth}
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
            style={{ transition: "stroke-dashoffset 520ms var(--ease)" }}
          />
        </svg>
        <div
          style={{
            position: "absolute",
            inset: 0,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            pointerEvents: "none",
          }}
        >
          <span
            className="tabular"
            style={{ fontSize: "1.12rem", fontWeight: 700, color: "var(--text-strong)", lineHeight: 1.1 }}
          >
            {pct.toFixed(0)}%
          </span>
        </div>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: "0.18rem" }}>
        <span style={{ fontSize: "0.78rem", fontWeight: 650, color: "var(--text-strong)" }}>{label}</span>
        {sublabel && <span style={{ fontSize: "0.76rem", color: "var(--muted)" }} className="tabular">{sublabel}</span>}
      </div>
    </div>
  );
}

export interface ProportionalSegment {
  label: string;
  value: number;
  displayValue?: string;
  color: string;
}

export function ProportionalBar({
  segments,
  title,
  emptyLabel = "No balances recorded",
}: {
  segments: ProportionalSegment[];
  title: string;
  emptyLabel?: string;
}) {
  const total = segments.reduce((acc, s) => acc + Math.max(0, s.value), 0);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "0.55rem" }} aria-label={title}>
      <div
        style={{
          display: "flex",
          height: "9px",
          width: "100%",
          borderRadius: "999px",
          overflow: "hidden",
          background: "var(--bg-elevated)",
          border: "1px solid var(--border)",
          gap: "2px",
        }}
      >
        {total <= 0 ? (
          <div style={{ width: "100%", background: "var(--border)" }} />
        ) : (
          segments
            .filter((s) => s.value > 0)
            .map((seg) => (
              <div
                key={seg.label}
                title={`${seg.label}: ${seg.displayValue ?? seg.value}`}
                style={{
                  width: `${(seg.value / total) * 100}%`,
                  background: seg.color,
                  minWidth: "4px",
                  transition: "width 420ms var(--ease)",
                }}
              />
            ))
        )}
      </div>

      {total <= 0 ? (
        <span style={{ fontSize: "0.78rem", color: "var(--muted)" }}>{emptyLabel}</span>
      ) : (
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem 1.1rem" }}>
          {segments.map((seg) => (
            <div key={seg.label} style={{ display: "inline-flex", alignItems: "center", gap: "0.4rem", fontSize: "0.78rem" }}>
              <span
                style={{
                  width: "8px",
                  height: "8px",
                  borderRadius: "2px",
                  background: seg.color,
                  flexShrink: 0,
                }}
              />
              <span style={{ color: "var(--muted)" }}>{seg.label}</span>
              <span className="tabular" style={{ fontWeight: 650, color: "var(--text-strong)" }}>
                {seg.displayValue ?? seg.value}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function HorizontalMetricBars({
  items,
}: {
  items: { label: string; value: number; max: number; valueText: string; color?: string }[];
}) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "0.65rem" }}>
      {items.map((item) => {
        const pct = Math.max(0, Math.min(100, (item.value / Math.max(item.max, 1)) * 100));
        return (
          <div key={item.label} style={{ display: "flex", flexDirection: "column", gap: "0.28rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.8rem" }}>
              <span style={{ color: "var(--text)" }}>{item.label}</span>
              <span className="tabular" style={{ color: "var(--text-strong)", fontWeight: 600 }}>
                {item.valueText}
              </span>
            </div>
            <div
              style={{
                height: "6px",
                borderRadius: "999px",
                background: "var(--bg-elevated)",
                overflow: "hidden",
              }}
            >
              <div
                style={{
                  width: `${pct}%`,
                  height: "100%",
                  borderRadius: "999px",
                  background: item.color ?? "var(--primary)",
                  transition: "width 420ms var(--ease)",
                }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function SparkProgress({
  value,
  max,
  tone = "primary",
}: {
  value: number;
  max: number;
  tone?: "primary" | "ok" | "warn" | "danger";
}) {
  const pct = Math.max(4, Math.min(100, (value / Math.max(max, 1)) * 100));
  const color =
    tone === "danger"
      ? "var(--danger)"
      : tone === "warn"
        ? "var(--warn)"
        : tone === "ok"
          ? "var(--ok)"
          : "var(--primary)";

  return (
    <div
      style={{
        width: "68px",
        height: "5px",
        borderRadius: "999px",
        background: "var(--bg-elevated)",
        overflow: "hidden",
        display: "inline-block",
        verticalAlign: "middle",
      }}
    >
      <div style={{ width: `${pct}%`, height: "100%", background: color, borderRadius: "999px" }} />
    </div>
  );
}
