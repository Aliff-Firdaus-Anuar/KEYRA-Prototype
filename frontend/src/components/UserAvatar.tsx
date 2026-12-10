import { useEffect, useState } from "react";

interface UserAvatarProps {
  userId?: number | null;
  name?: string | null;
  avatarUpdatedAt?: number | null;
  size?: number;
  className?: string;
}

function initials(name?: string | null): string {
  // Seeded demo names carry a department suffix like "Daniel Tan (Leasing)"; ignore bracketed
  // text so the fallback reads "DT" instead of "D(".
  const cleaned = (name || "").replace(/\([^)]*\)/g, " ");
  const parts = cleaned.trim().split(/\s+/).filter((part) => /[A-Za-z]/.test(part));
  if (!parts.length) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

/** Authenticated staff photo with a deterministic initials fallback. */
export function UserAvatar({ userId, name, avatarUpdatedAt, size = 40, className = "" }: UserAvatarProps) {
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setFailed(false);
  }, [userId, avatarUpdatedAt]);

  const showPhoto = Boolean(userId && avatarUpdatedAt && !failed);
  const label = `${name || "Staff"} profile photo`;
  const radius = Math.round(size * 0.28);

  const sharedStyle = {
    width: size,
    height: size,
    borderRadius: radius,
    flexShrink: 0,
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center",
    border: "1px solid var(--border-brass)",
    overflow: "hidden",
    background: "linear-gradient(145deg, var(--primary-soft), var(--accent-soft))",
    color: "var(--primary)",
    fontWeight: 700,
    fontSize: Math.max(11, Math.round(size * 0.34)),
    letterSpacing: "0.03em",
    lineHeight: 1,
  } as const;

  if (showPhoto) {
    return (
      <img
        src={`/api/identity/avatar/${userId}?v=${Math.floor(Number(avatarUpdatedAt))}`}
        alt={label}
        className={`user-avatar ${className}`.trim()}
        width={size}
        height={size}
        loading="lazy"
        decoding="async"
        onError={() => setFailed(true)}
        style={{ ...sharedStyle, objectFit: "cover" }}
      />
    );
  }

  return (
    <span
      role="img"
      aria-label={label}
      className={`user-avatar user-avatar-fallback ${className}`.trim()}
      style={sharedStyle}
    >
      {initials(name)}
    </span>
  );
}
