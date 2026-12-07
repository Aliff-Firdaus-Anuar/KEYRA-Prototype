import { Fragment, type ReactNode } from "react";

const INLINE_TOKEN_RE = /(\*\*[^*]+\*\*|`[^`]+`|\[\d+\])/g;

function renderInline(line: string): ReactNode[] {
  const parts = line.split(INLINE_TOKEN_RE);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={idx} style={{ color: "var(--text-strong)", fontWeight: 650 }}>
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code
          key={idx}
          className="mono"
          style={{
            padding: "0.08rem 0.35rem",
            borderRadius: "var(--radius-xs)",
            background: "var(--surface-solid)",
            border: "1px solid var(--border)",
            fontSize: "0.84em",
            color: "var(--primary)",
          }}
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    if (/^\[\d+\]$/.test(part)) {
      return (
        <span
          key={idx}
          className="mono"
          style={{
            display: "inline-block",
            padding: "0 0.32rem",
            margin: "0 0.1rem",
            borderRadius: "var(--radius-xs)",
            background: "var(--primary-soft)",
            border: "1px solid var(--border-brass)",
            color: "var(--primary)",
            fontSize: "0.78em",
            fontWeight: 650,
          }}
        >
          {part}
        </span>
      );
    }
    return <Fragment key={idx}>{part}</Fragment>;
  });
}

export function RichMarkdown({ text }: { text: string }) {
  const blocks = (text || "").split(/\n{2,}/).filter((b) => b.trim().length > 0);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "0.55rem", lineHeight: 1.6, fontSize: "0.94rem" }}>
      {blocks.map((block, bIdx) => {
        const lines = block.split("\n").map((l) => l.trim()).filter(Boolean);
        const allBullets = lines.length > 0 && lines.every((l) => /^[-*]\s+/.test(l));
        const allNumbered = lines.length > 0 && lines.every((l) => /^\d+\.\s+/.test(l));

        if (allBullets) {
          return (
            <ul key={bIdx} style={{ margin: 0, paddingLeft: "1.25rem", display: "flex", flexDirection: "column", gap: "0.25rem" }}>
              {lines.map((ln, lIdx) => (
                <li key={lIdx}>{renderInline(ln.replace(/^[-*]\s+/, ""))}</li>
              ))}
            </ul>
          );
        }

        if (allNumbered) {
          return (
            <ol key={bIdx} style={{ margin: 0, paddingLeft: "1.3rem", display: "flex", flexDirection: "column", gap: "0.25rem" }}>
              {lines.map((ln, lIdx) => (
                <li key={lIdx}>{renderInline(ln.replace(/^\d+\.\s+/, ""))}</li>
              ))}
            </ol>
          );
        }

        if (lines.length === 1 && /^#{1,3}\s+/.test(lines[0])) {
          return (
            <h4 key={bIdx} style={{ margin: "0.15rem 0 0", fontSize: "0.98rem", color: "var(--text-strong)" }}>
              {renderInline(lines[0].replace(/^#{1,3}\s+/, ""))}
            </h4>
          );
        }

        return (
          <p key={bIdx} style={{ margin: 0 }}>
            {lines.map((ln, lIdx) => (
              <Fragment key={lIdx}>
                {lIdx > 0 && <br />}
                {renderInline(ln)}
              </Fragment>
            ))}
          </p>
        );
      })}
    </div>
  );
}
