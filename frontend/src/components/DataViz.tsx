/** Bespoke accessible SVG data-visualization primitives (Architectural Luxury v3 + Power BI Smart Charts). */
import { useId, useState } from "react";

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

export interface TimelineSeries {
  key: string;
  label: string;
  color: string;
  values: number[];
}

export function LiveAreaTimelineChart({
  labels,
  series,
  height = 175,
  unit = "",
}: {
  labels: string[];
  series: TimelineSeries[];
  height?: number;
  unit?: string;
}) {
  const gradId = useId().replace(/:/g, "");
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const count = labels.length;
  const maxVal = Math.max(1, ...series.flatMap((s) => s.values));
  const w = 560;
  const padL = 28;
  const padR = 14;
  const padT = 14;
  const padB = 24;
  const plotW = w - padL - padR;
  const plotH = height - padT - padB;

  function ptX(idx: number): number {
    return count <= 1 ? padL : padL + (idx / (count - 1)) * plotW;
  }
  function ptY(val: number): number {
    return padT + plotH - (Math.max(0, val) / maxVal) * plotH;
  }

  const activeIdx = hoverIdx !== null && hoverIdx < count ? hoverIdx : Math.max(0, count - 1);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "0.45rem" }}>
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: "0.5rem", fontSize: "0.76rem" }}>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.75rem" }}>
          {series.map((s) => (
            <span key={s.key} style={{ display: "inline-flex", alignItems: "center", gap: "0.35rem", color: "var(--muted)" }}>
              <span style={{ width: 9, height: 9, borderRadius: 2, background: s.color }} />
              {s.label}:{" "}
              <strong className="tabular" style={{ color: "var(--text-strong)" }}>
                {s.values[activeIdx] ?? 0}{unit}
              </strong>
            </span>
          ))}
        </div>
        <span className="mono tabular" style={{ color: "var(--primary)", fontSize: "0.74rem" }}>
          {labels[activeIdx] ?? "Now"}
        </span>
      </div>

      <svg
        viewBox={`0 0 ${w} ${height}`}
        style={{ width: "100%", height: "auto", display: "block", overflow: "visible" }}
        role="img"
        aria-label="24-hour live timeline chart"
        onMouseLeave={() => setHoverIdx(null)}
      >
        <defs>
          {series.map((s, sIdx) => (
            <linearGradient key={s.key} id={`${gradId}-${sIdx}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={s.color} stopOpacity="0.34" />
              <stop offset="100%" stopColor={s.color} stopOpacity="0.02" />
            </linearGradient>
          ))}
        </defs>

        {[0, 0.5, 1].map((ratio) => {
          const y = padT + plotH * (1 - ratio);
          const tickVal = Math.round(maxVal * ratio);
          return (
            <g key={ratio}>
              <line x1={padL} y1={y} x2={w - padR} y2={y} stroke="var(--border)" strokeDasharray="3 4" />
              <text x={padL - 5} y={y + 3} textAnchor="end" fontSize="9.5" fill="var(--muted)">
                {tickVal}
              </text>
            </g>
          );
        })}

        {series.map((s, sIdx) => {
          if (count === 0) return null;
          const pts = s.values.map((v, i) => `${ptX(i).toFixed(1)},${ptY(v).toFixed(1)}`).join(" ");
          const areaPts = `${ptX(0).toFixed(1)},${(padT + plotH).toFixed(1)} ${pts} ${ptX(count - 1).toFixed(1)},${(padT + plotH).toFixed(1)}`;
          const hx = ptX(activeIdx);
          const hy = ptY(s.values[activeIdx] ?? 0);
          return (
            <g key={s.key}>
              <polygon points={areaPts} fill={`url(#${gradId}-${sIdx})`} />
              <polyline fill="none" stroke={s.color} strokeWidth="2.1" strokeLinejoin="round" points={pts} />
              <circle cx={hx} cy={hy} r="3.8" fill={s.color} stroke="var(--surface-solid)" strokeWidth="1.5" />
            </g>
          );
        })}

        {labels.map((lbl, i) => {
          const showTick = i === 0 || i === count - 1 || i % 4 === 0;
          return (
            <g key={`${lbl}-${i}`}>
              {showTick && (
                <text x={ptX(i)} y={height - 5} textAnchor="middle" fontSize="9.5" fill="var(--muted)">
                  {lbl}
                </text>
              )}
              <rect
                x={ptX(i) - Math.max(6, plotW / Math.max(count * 2, 2))}
                y={padT}
                width={Math.max(12, plotW / Math.max(count, 1))}
                height={plotH}
                fill="transparent"
                style={{ cursor: "crosshair" }}
                onMouseEnter={() => setHoverIdx(i)}
              />
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export interface DonutSlice {
  key: string;
  label: string;
  value: number;
  color: string;
}

export function InteractiveDonutChart({
  slices,
  centerValue,
  centerLabel,
  selectedKey,
  onSelect,
}: {
  slices: DonutSlice[];
  centerValue: string;
  centerLabel: string;
  selectedKey?: string | null;
  onSelect?: (key: string) => void;
}) {
  const total = Math.max(1, slices.reduce((acc, s) => acc + Math.max(0, s.value), 0));
  const size = 148;
  const stroke = 20;
  const radius = (size - stroke) / 2;
  const circ = 2 * Math.PI * radius;

  let accum = 0;
  return (
    <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "1.1rem" }}>
      <div style={{ position: "relative", width: size, height: size, flexShrink: 0 }}>
        <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} role="img" aria-label={centerLabel}>
          <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke="var(--border)" strokeWidth={stroke} />
          {slices.map((s) => {
            const frac = Math.max(0, s.value) / total;
            const dash = frac * circ;
            const rot = (accum / total) * 360 - 90;
            accum += Math.max(0, s.value);
            const isSel = selectedKey === s.key;
            const dim = Boolean(selectedKey && !isSel);
            return (
              <circle
                key={s.key}
                cx={size / 2}
                cy={size / 2}
                r={radius}
                fill="none"
                stroke={s.color}
                strokeWidth={isSel ? stroke + 3 : stroke}
                strokeDasharray={`${dash} ${circ - dash}`}
                transform={`rotate(${rot} ${size / 2} ${size / 2})`}
                style={{
                  opacity: dim ? 0.35 : 1,
                  cursor: onSelect ? "pointer" : "default",
                  transition: "opacity 160ms ease, stroke-width 160ms ease",
                }}
                onClick={() => onSelect?.(s.key)}
              />
            );
          })}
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
            textAlign: "center",
          }}
        >
          <strong className="tabular" style={{ fontSize: "1.18rem", color: "var(--text-strong)", lineHeight: 1.1 }}>
            {centerValue}
          </strong>
          <span style={{ fontSize: "0.68rem", color: "var(--muted)" }}>{centerLabel}</span>
        </div>
      </div>

      <div style={{ flex: 1, minWidth: 165, display: "flex", flexDirection: "column", gap: "0.35rem" }}>
        {slices.map((s) => {
          const pct = Math.round((Math.max(0, s.value) / total) * 100);
          const active = selectedKey === s.key;
          return (
            <button
              key={s.key}
              type="button"
              onClick={() => onSelect?.(s.key)}
              disabled={!onSelect}
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "0.5rem",
                padding: "0.28rem 0.45rem",
                borderRadius: "var(--radius-xs)",
                border: active ? "1px solid var(--border-brass)" : "1px solid transparent",
                background: active ? "var(--primary-soft)" : "transparent",
                cursor: onSelect ? "pointer" : "default",
                fontSize: "0.78rem",
                textAlign: "left",
              }}
            >
              <span style={{ display: "inline-flex", alignItems: "center", gap: "0.4rem", minWidth: 0 }}>
                <span style={{ width: 8, height: 8, borderRadius: 2, background: s.color, flexShrink: 0 }} />
                <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{s.label}</span>
              </span>
              <span className="mono tabular" style={{ fontWeight: 650, color: "var(--text-strong)" }}>
                {s.value} ({pct}%)
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

export interface ClusteredColumnItem {
  key: string;
  label: string;
  primary: number;
  secondary?: number;
  primaryText: string;
  secondaryText?: string;
}

export function ClusteredColumnChart({
  items,
  primaryLabel,
  secondaryLabel,
  primaryColor = "var(--primary)",
  secondaryColor = "var(--danger)",
  selectedKey,
  onSelect,
}: {
  items: ClusteredColumnItem[];
  primaryLabel: string;
  secondaryLabel?: string;
  primaryColor?: string;
  secondaryColor?: string;
  selectedKey?: string | null;
  onSelect?: (key: string) => void;
}) {
  const maxVal = Math.max(1, ...items.flatMap((i) => [i.primary, i.secondary ?? 0]));
  const hasSec = Boolean(secondaryLabel);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem" }}>
      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.85rem", fontSize: "0.76rem", color: "var(--muted)" }}>
        <span style={{ display: "inline-flex", alignItems: "center", gap: "0.35rem" }}>
          <span style={{ width: 9, height: 9, borderRadius: 2, background: primaryColor }} />
          {primaryLabel}
        </span>
        {hasSec && (
          <span style={{ display: "inline-flex", alignItems: "center", gap: "0.35rem" }}>
            <span style={{ width: 9, height: 9, borderRadius: 2, background: secondaryColor }} />
            {secondaryLabel}
          </span>
        )}
      </div>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: `repeat(${Math.max(1, items.length)}, minmax(44px, 1fr))`,
          gap: "0.55rem",
          alignItems: "end",
          minHeight: 145,
          paddingTop: "0.6rem",
          borderBottom: "1px solid var(--border)",
        }}
      >
        {items.map((it) => {
          const h1 = Math.max(6, Math.round((it.primary / maxVal) * 105));
          const h2 = hasSec ? Math.max(4, Math.round(((it.secondary ?? 0) / maxVal) * 105)) : 0;
          const active = selectedKey === it.key;
          return (
            <button
              key={it.key}
              type="button"
              onClick={() => onSelect?.(it.key)}
              disabled={!onSelect}
              title={`${it.label}: ${it.primaryText}${it.secondaryText ? ` | ${it.secondaryText}` : ""}`}
              style={{
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                gap: "0.35rem",
                background: active ? "var(--primary-soft)" : "transparent",
                border: active ? "1px solid var(--border-brass)" : "1px solid transparent",
                borderRadius: "var(--radius-xs)",
                padding: "0.25rem 0.2rem",
                cursor: onSelect ? "pointer" : "default",
              }}
            >
              <div style={{ display: "flex", alignItems: "flex-end", gap: "3px", height: 112 }}>
                <div
                  style={{
                    width: hasSec ? 14 : 20,
                    height: h1,
                    borderRadius: "4px 4px 0 0",
                    background: primaryColor,
                    transition: "height 260ms ease",
                  }}
                />
                {hasSec && (
                  <div
                    style={{
                      width: 14,
                      height: h2,
                      borderRadius: "4px 4px 0 0",
                      background: secondaryColor,
                      transition: "height 260ms ease",
                    }}
                  />
                )}
              </div>
              <span className="mono tabular" style={{ fontSize: "0.7rem", color: "var(--text-strong)", fontWeight: 600 }}>
                {it.primaryText}
              </span>
              <span style={{ fontSize: "0.7rem", color: "var(--muted)", textAlign: "center", lineHeight: 1.2 }}>
                {it.label}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
