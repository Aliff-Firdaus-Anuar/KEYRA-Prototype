import { useEffect, useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeft, ChevronDown, ChevronUp, Eye, EyeOff, Lock, MapPin, UserCheck } from "lucide-react";
import { apiFetch, ApiError } from "../../api/client";
import { useAuth } from "./AuthContext";

const COMPANY_DOMAIN = "@glenmarieproperties.com";

const DEMO_ACCOUNTS = [
  { role: "Super Admin (Aliff)", username: "aliff.firdaus" },
  { role: "Super Admin (Demo)", username: "admin" },
  { role: "Test Staff (Normal)", username: "test" },
  { role: "PMO Manager", username: "pmo" },
  { role: "Leasing Officer", username: "leasing" },
  { role: "Maintenance Tech", username: "maint" },
  { role: "Finance Officer", username: "finance" },
  { role: "Front Desk", username: "desk" },
];

export function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const rawNext = searchParams.get("next") || "/dashboard";
  const nextPath = rawNext.startsWith("/") && !rawNext.startsWith("//") ? rawNext : "/dashboard";

  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [username, setUsername] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [demoOpen, setDemoOpen] = useState(false);
  const [ssoStatus, setSsoStatus] = useState<{ configured: boolean; app_mode?: string; login_url?: string } | null>(null);
  const [error, setError] = useState(() => {
    const ssoErr = searchParams.get("sso_error");
    if (ssoErr === "account_disabled") return "Your Glenmarie account is currently disabled.";
    if (ssoErr === "provider_cancelled") return "Microsoft 365 sign-in was cancelled or denied.";
    return ssoErr ? "Microsoft 365 SSO verification failed." : "";
  });
  const [notice, setNotice] = useState(() => {
    const ssoNote = searchParams.get("sso_notice");
    if (ssoNote === "pending_approval") {
      return "Microsoft 365 identity verified. Your account is pending administrator role activation.";
    }
    return "";
  });
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    apiFetch<{ configured: boolean; app_mode?: string; login_url?: string }>("/api/auth/microsoft/status")
      .then((res) => {
        if (!cancelled) setSsoStatus(res);
      })
      .catch(() => {
        if (!cancelled) setSsoStatus(null);
      });
    return () => {
      cancelled = true;
    };
  }, []);
  const [detectedStaff, setDetectedStaff] = useState<{
    name: string;
    email: string;
    job_title: string;
    department: string;
    office_location: string;
  } | null>(null);

  useEffect(() => {
    const u = username.trim().toLowerCase();
    if (mode !== "signin" || u.length < 2) {
      setDetectedStaff(null);
      return;
    }
    let cancelled = false;
    const timer = window.setTimeout(async () => {
      try {
        const res = await apiFetch<{
          detected: boolean;
          profile?: {
            name: string;
            email: string;
            job_title: string;
            department: string;
            office_location: string;
          };
        }>(`/api/identity/directory-preview?username=${encodeURIComponent(u)}`);
        if (!cancelled) {
          setDetectedStaff(res.detected && res.profile ? res.profile : null);
        }
      } catch {
        if (!cancelled) setDetectedStaff(null);
      }
    }, 220);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [username, mode]);

  if (user) {
    return <Navigate to={nextPath} replace />;
  }

  const isLight = document.documentElement.getAttribute("data-theme") === "light";

  function handleUsernameChange(raw: string) {
    const cleaned = raw.replace(/\s+/g, "");
    const lower = cleaned.toLowerCase();
    if (lower.endsWith(COMPANY_DOMAIN)) {
      setUsername(cleaned.slice(0, cleaned.length - COMPANY_DOMAIN.length));
    } else {
      setUsername(cleaned);
    }
  }

  function resolvedEmail(): string {
    const u = username.trim().toLowerCase();
    if (!u) return "";
    return u.includes("@") ? u : `${u}${COMPANY_DOMAIN}`;
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setNotice("");
    const finalEmail = resolvedEmail();
    if (!finalEmail) {
      setError("Enter your Glenmarie username.");
      return;
    }
    if (mode === "signup") {
      const okLen = password.length >= 8;
      const okLetter = /[A-Za-z]/.test(password);
      const okNumber = /\d/.test(password);
      const okSpecial = /[^A-Za-z0-9\s]/.test(password);
      if (!(okLen && okLetter && okNumber && okSpecial)) {
        setError("Password must be at least 8 characters and include a letter, a number, and a special character (e.g. @, !, #, $).");
        return;
      }
    }
    setBusy(true);
    try {
      if (mode === "signin") {
        await login(finalEmail, password);
        navigate(nextPath, { replace: true });
      } else {
        const res = await apiFetch<{ message: string }>("/api/auth/signup", {
          method: "POST",
          body: JSON.stringify({ email: finalEmail, name, password }),
        });
        setNotice(res.message);
        setMode("signin");
        setPassword("");
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Authentication failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ position: "relative", minHeight: "100vh" }}>
      <div className="spatial-stage" aria-hidden="true">
        <video className="spatial-video" autoPlay muted loop playsInline preload="metadata">
          <source src="/brand/Background_Introduction_KEYRA.mp4" type="video/mp4" />
        </video>
        <div className="spatial-scrim" />
        <div className="spatial-grid" />
      </div>

      <main className="auth-stage reveal-in">
        <section className="auth-showcase">
          <div>
            <Link to="/intro" className="btn btn-sm btn-ghost" style={{ paddingLeft: 0 }}>
              <ArrowLeft size={14} /> Back to KEYRA Animated Showcase
            </Link>
          </div>
          <img
            src={isLight ? "/brand/logo-word-teal.png" : "/brand/logo-word-light.png"}
            alt="Glenmarie KEYRA V3"
            className="auth-wordmark"
          />
          <div>
            <div className="page-kicker">Glenmarie Property Group · PropOS</div>
            <h1 className="auth-headline">Property Intelligence, Crafted for Glenmarie.</h1>
          </div>
          <p className="auth-lede">
            An on-premise operational cockpit uniting commercial & residential leasing, escrow deposit ledgers,
            weekend-aware SLA dispatch, and a grounded EN/BM AI Copilot with zero cloud cost.
          </p>

          <div className="auth-robot-stage">
            <img src="/brand/keyra.webp" alt="KEYRA Robot Companion" className="auth-robot-img" />
            <div className="auth-robot-bubble">
              <span className="brand-eyebrow">KEYRA Assistant</span>
              <strong style={{ fontSize: "1.02rem", color: "var(--text-strong)" }}>
                {mode === "signup"
                  ? "Request Glenmarie Staff Access"
                  : detectedStaff
                    ? `Welcome back, ${detectedStaff.name}`
                    : "Ready to assist, Glenmarie Team"}
              </strong>
              <span style={{ fontSize: "0.85rem", color: "var(--muted)", lineHeight: 1.5 }}>
                {mode === "signup"
                  ? "Enter your @glenmarieproperties.com username and full name. Admin will verify and activate your department role."
                  : detectedStaff
                    ? `Detected ${detectedStaff.job_title || "Glenmarie Staff"} · ${detectedStaff.office_location || "Glenmarie HQ"}.`
                    : "Type your @glenmarieproperties.com username on the right to verify your position and enter your workspace."}
              </span>
            </div>
          </div>

          <div className="auth-pillars">
            <div className="auth-pillar">
              <span className="auth-pillar-tag">01</span>
              <span>Server-Computed Escrow Deposits, 90-Day Expiry Radar & Arrears Aging</span>
            </div>
            <div className="auth-pillar">
              <span className="auth-pillar-tag">02</span>
              <span>Human-in-the-Loop Financial Approvals with Step-Up Re-Authentication</span>
            </div>
            <div className="auth-pillar">
              <span className="auth-pillar-tag">03</span>
              <span>Bilingual EN/BM Hybrid RAG v3 with Strict RBAC Chunk Isolation</span>
            </div>
          </div>
        </section>

        <section className="auth-card" aria-label="Staff Authentication">
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "0.75rem" }}>
            <div>
              <div className="brand-eyebrow">Staff Workspace</div>
              <h2 className="modal-title" style={{ marginTop: "0.2rem" }}>
                {mode === "signin" ? "Sign In to Operations" : "Request Staff Access"}
              </h2>
            </div>
            <img src="/brand/keyra-small.webp" alt="KEYRA Mascot" className="auth-card-mascot" />
          </div>

          <div className="tabs" role="tablist" style={{ marginBottom: 0 }}>
            <button
              type="button"
              role="tab"
              className="tab-btn"
              aria-selected={mode === "signin"}
              onClick={() => {
                setMode("signin");
                setError("");
              }}
            >
              Sign In
            </button>
            <button
              type="button"
              role="tab"
              className="tab-btn"
              aria-selected={mode === "signup"}
              onClick={() => {
                setMode("signup");
                setError("");
              }}
            >
              Request Access
            </button>
          </div>

          {error && <div className="alert-banner">{error}</div>}
          {notice && <div className="alert-banner alert-ok">{notice}</div>}

          <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: "0.85rem" }}>
            {mode === "signup" && (
              <div className="field">
                <label htmlFor="auth-name">Full Name</label>
                <input
                  id="auth-name"
                  className="input"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Nurul Huda"
                  required
                />
              </div>
            )}

            <div className="field">
              <label htmlFor="auth-email">Company Username</label>
              <div
                style={{
                  display: "flex",
                  alignItems: "stretch",
                  borderRadius: "var(--radius-sm)",
                  border: "1px solid var(--border-strong)",
                  background: "var(--surface-solid)",
                  overflow: "hidden",
                }}
              >
                <input
                  id="auth-email"
                  type="text"
                  autoComplete="username"
                  value={username}
                  onChange={(e) => handleUsernameChange(e.target.value)}
                  placeholder="e.g. admin or nurul.huda"
                  required
                  style={{
                    flex: 1,
                    minWidth: 0,
                    border: 0,
                    background: "transparent",
                    padding: "0.62rem 0.78rem",
                    outline: "none",
                  }}
                />
                <span
                  aria-label="Company domain suffix"
                  className="mono"
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    padding: "0 0.78rem",
                    fontSize: "0.8rem",
                    fontWeight: 600,
                    color: "var(--primary)",
                    background: "var(--surface-2)",
                    borderLeft: "1px solid var(--border)",
                    userSelect: "none",
                    whiteSpace: "nowrap",
                  }}
                >
                  @glenmarieproperties.com
                </span>
              </div>

              {mode === "signin" && detectedStaff && (
                <div
                  style={{
                    marginTop: "0.45rem",
                    padding: "0.55rem 0.75rem",
                    borderRadius: "var(--radius-sm)",
                    border: "1px solid var(--ok-border)",
                    background: "var(--ok-bg)",
                    fontSize: "0.78rem",
                    display: "flex",
                    flexDirection: "column",
                    gap: "0.18rem",
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", gap: "0.4rem", color: "var(--ok)", fontWeight: 650 }}>
                    <UserCheck size={13} />
                    <span>{detectedStaff.name}</span>
                    <span className="mono">({detectedStaff.department})</span>
                  </div>
                  <div style={{ color: "var(--text)", display: "flex", flexWrap: "wrap", gap: "0.4rem", alignItems: "center" }}>
                    <span>{detectedStaff.job_title || "Glenmarie Staff"}</span>
                    {detectedStaff.office_location && (
                      <span style={{ color: "var(--muted)", display: "inline-flex", alignItems: "center", gap: "0.2rem" }}>
                        <MapPin size={11} /> {detectedStaff.office_location}
                      </span>
                    )}
                  </div>
                </div>
              )}
            </div>

            <div className="field">
              <label htmlFor="auth-password">Password</label>
              <div style={{ position: "relative" }}>
                <input
                  id="auth-password"
                  type={showPw ? "text" : "password"}
                  className="input"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  minLength={mode === "signup" ? 8 : 1}
                  required
                  style={{ paddingRight: "2.6rem" }}
                />
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  onClick={() => setShowPw((v) => !v)}
                  aria-label={showPw ? "Hide password" : "Show password"}
                  style={{ position: "absolute", right: "0.25rem", top: "0.22rem" }}
                >
                  {showPw ? <EyeOff size={15} /> : <Eye size={15} />}
                </button>
              </div>
              {mode === "signup" && (
                <div
                  style={{
                    marginTop: "0.45rem",
                    display: "grid",
                    gridTemplateColumns: "1fr 1fr",
                    gap: "0.28rem 0.65rem",
                    fontSize: "0.74rem",
                    padding: "0.5rem 0.65rem",
                    borderRadius: "var(--radius-xs)",
                    background: "var(--surface-2)",
                    border: "1px solid var(--border)",
                  }}
                >
                  {[
                    { ok: password.length >= 8, label: "8+ characters" },
                    { ok: /[A-Za-z]/.test(password), label: "Letter (A-Z)" },
                    { ok: /\d/.test(password), label: "Number (0-9)" },
                    { ok: /[^A-Za-z0-9\s]/.test(password), label: "Special char (@, !, #, $)" },
                  ].map((rule) => (
                    <span
                      key={rule.label}
                      style={{
                        display: "inline-flex",
                        alignItems: "center",
                        gap: "0.3rem",
                        color: rule.ok ? "var(--ok)" : "var(--muted)",
                        fontWeight: rule.ok ? 600 : 400,
                      }}
                    >
                      <span>{rule.ok ? "✓" : "○"}</span>
                      <span>{rule.label}</span>
                    </span>
                  ))}
                </div>
              )}
            </div>

            <button type="submit" className="btn btn-primary" disabled={busy}>
              <Lock size={14} aria-hidden="true" />
              {busy ? "Verifying..." : mode === "signin" ? "Sign In to Workspace" : "Submit Access Request"}
            </button>

            {ssoStatus?.configured ? (
              <a
                href={`${ssoStatus.login_url || "/api/auth/microsoft/login"}?next=${encodeURIComponent(nextPath)}`}
                className="btn btn-secondary"
                style={{ width: "100%", justifyContent: "center" }}
              >
                Sign in with Microsoft 365 (@glenmarieproperties.com)
              </a>
            ) : (
              <div
                style={{
                  textAlign: "center",
                  fontSize: "0.75rem",
                  color: "var(--muted)",
                  paddingTop: "0.15rem",
                }}
              >
                Microsoft 365 Entra SSO ready — awaiting IT App Registration
              </div>
            )}
          </form>

          {ssoStatus?.app_mode !== "production" && (
            <div className="demo-drawer">
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                style={{ width: "100%", justifyContent: "space-between", padding: "0 0.25rem" }}
                onClick={() => setDemoOpen((v) => !v)}
                aria-expanded={demoOpen}
              >
                <span>Quick Demo Role Fill (@glenmarieproperties.com)</span>
                {demoOpen ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
              </button>

              {demoOpen && (
                <div className="demo-role-grid">
                  {DEMO_ACCOUNTS.map((acc) => (
                    <button
                      key={acc.username}
                      type="button"
                      className="btn btn-sm"
                      style={{ justifyContent: "flex-start" }}
                      onClick={() => {
                        setMode("signin");
                        setUsername(acc.username);
                      }}
                    >
                      {acc.role}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
