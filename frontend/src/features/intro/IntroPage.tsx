import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Building2,
  FileCheck2,
  Lock,
  MessageSquare,
  Moon,
  Play,
  QrCode,
  ShieldCheck,
  SlidersHorizontal,
  Sun,
  Wrench,
} from "lucide-react";
import { useAuth } from "../auth/AuthContext";

type FrameTabKey = "copilot" | "matrix" | "dispatch";

const FLOOR_SAMPLE = [
  { unit: "G-01", tenant: "Kopi & Co Glenmarie", status: "Occupied", badge: "badge-ok" },
  { unit: "G-04", tenant: "Aether Pharmacy", status: "Occupied", badge: "badge-ok" },
  { unit: "1-02", tenant: "Vertex Dental Care", status: "Renovation Hold", badge: "badge-warn" },
  { unit: "2-01", tenant: "Nexus Cowork Hub", status: "Fit-Out Review", badge: "badge-info" },
];

const VENDOR_DISPATCH = [
  { vendor: "Keller Mechanical HVAC", scope: "Chiller Plant & B2 Ducting", sla: "4h Emergency", badge: "badge-danger" },
  { vendor: "VoltGrid M&E Services", scope: "Main Switchboard & EV", sla: "24h High", badge: "badge-warn" },
  { vendor: "ShieldFire Systems", scope: "Sprinkler & BOMBA Panel", sla: "48h Standard", badge: "badge-ok" },
];

const THESIS_TOKENS: Array<{ text: string; accent?: boolean }> = [
  { text: "One" },
  { text: "property" },
  { text: "operating" },
  { text: "system" },
  { text: "connecting" },
  { text: "local" },
  { text: "SOP", accent: true },
  { text: "intelligence,", accent: true },
  { text: "live" },
  { text: "unit" },
  { text: "ledgers," },
  { text: "four-hour", accent: true },
  { text: "contractor", accent: true },
  { text: "dispatch," },
  { text: "and" },
  { text: "zero" },
  { text: "cloud", accent: true },
  { text: "rent." },
];

function DigitRoller({ value, active }: { value: string; active: boolean }) {
  const digits = value.split("");
  return (
    <span className="mo-cr" aria-label={value}>
      {digits.map((ch, idx) => {
        if (!/[0-9]/.test(ch)) {
          return (
            <span key={`ch-${idx}`} aria-hidden="true">
              {ch}
            </span>
          );
        }
        const targetDigit = Number(ch);
        return (
          <span key={`num-${idx}`} className="mo-cr__col" aria-hidden="true">
            <span
              className="mo-cr__strip"
              style={{
                transform: active ? `translateY(-${targetDigit}em)` : "translateY(0em)",
                transitionDelay: `${idx * 70}ms`,
              }}
            >
              {[0, 1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => (
                <span key={n}>{n}</span>
              ))}
            </span>
          </span>
        );
      })}
    </span>
  );
}

export function IntroPage() {
  const navigate = useNavigate();
  const { user } = useAuth();

  const [activeTab, setActiveTab] = useState<FrameTabKey>("copilot");
  const [rollActive, setRollActive] = useState(false);
  const [litCount, setLitCount] = useState(4);
  const [theme, setTheme] = useState<"dark" | "light">(
    () => (document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark")
  );

  function toggleTheme() {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.setAttribute("data-theme", next);
    try {
      localStorage.setItem("keyra_theme", next);
    } catch {
      // Ignore storage failures in private sessions
    }
  }

  const shellRef = useRef<HTMLDivElement | null>(null);
  const proofRef = useRef<HTMLDivElement | null>(null);
  const momentRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    const el = shellRef.current;
    if (!el) return;

    function onPointerMove(e: PointerEvent) {
      if (e.pointerType !== "mouse" || !el) return;
      const x = Math.round((e.clientX / window.innerWidth) * 100);
      const y = Math.round((e.clientY / window.innerHeight) * 100);
      el.style.setProperty("--mx", `${x}%`);
      el.style.setProperty("--my", `${y}%`);
    }

    window.addEventListener("pointermove", onPointerMove, { passive: true });
    return () => window.removeEventListener("pointermove", onPointerMove);
  }, []);

  useEffect(() => {
    const target = proofRef.current;
    if (!target) return;
    if (document.documentElement.getAttribute("data-motion") === "off") {
      setRollActive(true);
      return;
    }
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setRollActive(true);
          io.disconnect();
        }
      },
      { threshold: 0.25 }
    );
    io.observe(target);
    return () => io.disconnect();
  }, []);

  useEffect(() => {
    function updateWordHighlight() {
      if (document.documentElement.getAttribute("data-motion") === "off") {
        setLitCount(THESIS_TOKENS.length);
        return;
      }
      const sec = momentRef.current;
      if (!sec) return;
      const rect = sec.getBoundingClientRect();
      const vh = window.innerHeight || 800;
      const totalTravel = Math.max(1, rect.height - vh * 0.45);
      const progressed = Math.min(1, Math.max(0, (vh * 0.72 - rect.top) / totalTravel));
      const count = Math.max(3, Math.round(progressed * THESIS_TOKENS.length));
      setLitCount(count);
    }

    updateWordHighlight();
    window.addEventListener("scroll", updateWordHighlight, { passive: true });
    window.addEventListener("resize", updateWordHighlight, { passive: true });
    return () => {
      window.removeEventListener("scroll", updateWordHighlight);
      window.removeEventListener("resize", updateWordHighlight);
    };
  }, []);

  const tabIndex = activeTab === "copilot" ? 0 : activeTab === "matrix" ? 1 : 2;

  function enterCopilotChat() {
    navigate(user ? "/copilot" : "/login?next=/copilot");
  }

  return (
    <div ref={shellRef} className="intro-shell">
      <div className="intro-backdrop" aria-hidden="true">
        <video className="intro-backdrop-video" autoPlay muted loop playsInline preload="metadata">
          <source src="/brand/Background_Introduction_KEYRA.mp4" type="video/mp4" />
        </video>
        <div className="intro-backdrop-scrim" />
        <div className="intro-backdrop-grid" />
      </div>

      <header className="intro-header">
        <div className="intro-header-inner">
          <Link to="/" className="intro-brand" aria-label="KEYRA V3 Home">
            <img src="/brand/logo-mark.png" alt="KEYRA Mark" />
            <div className="intro-brand-text">
              <b>KEYRA V3</b>
              <span>Glenmarie Property OS</span>
            </div>
          </Link>

          <nav className="intro-nav" aria-label="Landing Navigation">
            <a href="#workspace">Workspace</a>
            <a href="#thesis">System Architecture</a>
            <a href="#capabilities">Core Modules</a>
            <a href="#faq">Documentation</a>
          </nav>

          <div className="intro-header-actions">
            <button
              type="button"
              className="btn btn-ghost"
              onClick={toggleTheme}
              aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
              title={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
            >
              {theme === "dark" ? <Sun size={15} /> : <Moon size={15} />}
            </button>
            <Link to="/portal" className="btn btn-ghost">
              <QrCode size={15} />
              <span>Tenant QR</span>
            </Link>
            <Link to={user ? "/dashboard" : "/login"} className="btn btn-secondary">
              {user ? "Dashboard" : "Staff Sign In"}
            </Link>
          </div>
        </div>
      </header>

      <main id="main-content" className="intro-main">
        <section className="intro-hero" aria-labelledby="hero-heading">
          <div>
            <div className="intro-eyebrow hero-fade-1">
              <span className="intro-eyebrow-mark" aria-hidden="true" />
              <span>Glenmarie Commercial Centre · On-Premise PropOS</span>
            </div>

            <h1 id="hero-heading" className="intro-h1">
              <span className="hero-line-mask">
                <span className="hero-line-inner hero-line-1">Property governance,</span>
              </span>
              <span className="hero-line-mask">
                <span className="hero-line-inner hero-line-2">
                  <em>verified SOP</em> memory,
                </span>
              </span>
              <span className="hero-line-mask">
                <span className="hero-line-inner hero-line-3">deterministic ledgers.</span>
              </span>
            </h1>

            <p className="intro-lead hero-fade-1">
              Built for multi-unit property management. KEYRA pairs cited Glenmarie building SOP retrieval via local
              Ollama Qwen2.5 with deterministic SQLite billing, contractor SLA routing, and strict six-role access
              control.
            </p>

            <div className="intro-launch-block hero-fade-2">
              <button
                type="button"
                className="keyra-launch-btn"
                onClick={enterCopilotChat}
                aria-label="Enter KEYRA Agentic Copilot Chat"
              >
                <span className="keyra-launch-left">
                  <span className="keyra-launch-mark" aria-hidden="true">
                    <Play size={18} fill="currentColor" />
                  </span>
                  <span>
                    <span className="keyra-launch-title">KEYRA</span>
                    <span className="keyra-launch-sub">
                      Enter Agentic Copilot Chat (Offline RAG v4 + MCP Tools)
                    </span>
                  </span>
                </span>
                <span className="keyra-launch-arrow" aria-hidden="true">
                  <ArrowRight size={17} />
                </span>
              </button>

              <div className="intro-secondary-links">
                <Link to={user ? "/copilot" : "/login?next=/copilot"} className="intro-text-link">
                  <MessageSquare size={14} />
                  <span>Direct to Copilot Chat</span>
                </Link>
                <Link to="/portal" className="intro-text-link">
                  <QrCode size={14} />
                  <span>Tenant QR Fault Portal</span>
                </Link>
              </div>
            </div>
          </div>

          <div className="hero-app-enter">
            <div className="intro-mascot-banner">
              <img src="/brand/keyra.webp" alt="KEYRA AI Robot Mascot" className="intro-mascot-img" />
              <div className="intro-mascot-copy">
                <strong>Meet KEYRA, Your Glenmarie AI Operator</strong>
                <span>
                  Press Launch KEYRA to step directly into the offline Agentic Copilot Chat with MCP tools &amp; SOP memory.
                </span>
              </div>
              <button
                type="button"
                className="btn btn-sm btn-primary"
                onClick={enterCopilotChat}
                style={{ flexShrink: 0 }}
              >
                <MessageSquare size={13} /> Open Chat
              </button>
            </div>

            <div id="workspace" className="app-frame" aria-label="KEYRA V3 Interactive Preview">
            <div className="app-frame-bar">
              <div className="app-frame-title">
                <div className="app-frame-dots" aria-hidden="true">
                  <span />
                  <span />
                  <span />
                </div>
                <span>keyra-v3 / glenmarie-propos</span>
              </div>
              <span className="badge badge-ok">Local AI Online</span>
            </div>

            <div className="app-frame-tabs" role="tablist" aria-label="Workspace Preview Views">
              <div
                className="app-tab-indicator"
                aria-hidden="true"
                style={{ transform: `translateX(${tabIndex * 100}%)` }}
              />
              <button
                type="button"
                role="tab"
                className="app-tab-btn"
                aria-selected={activeTab === "copilot"}
                onClick={() => setActiveTab("copilot")}
              >
                Copilot Chat
              </button>
              <button
                type="button"
                role="tab"
                className="app-tab-btn"
                aria-selected={activeTab === "matrix"}
                onClick={() => setActiveTab("matrix")}
              >
                Floor Matrix
              </button>
              <button
                type="button"
                role="tab"
                className="app-tab-btn"
                aria-selected={activeTab === "dispatch"}
                onClick={() => setActiveTab("dispatch")}
              >
                SLA Dispatch
              </button>
            </div>

            <div className="app-frame-body" role="tabpanel">
              {activeTab === "copilot" && (
                <>
                  <div className="app-chat-msg app-chat-user">
                    Which SOP governs basement EV charger bay booking and after-hours access for Unit 1-02?
                  </div>
                  <div className="app-chat-msg app-chat-ai">
                    <strong>Verified Governance Lookup:</strong> Facility Booking & Security SOP Section 1.4 requires
                    24-hour advance bay reservation, security guardhouse verification, and RM 500 refundable deposit for
                    heavy equipment loading. Unit 1-02 currently holds active Tenancy #T-204.
                    <div className="app-cite-row">
                      <span className="app-cite-chip">Glenmarie_Facility_Booking_SOP.docx</span>
                      <span className="app-cite-chip">SQLite Unit 1-02 Verified</span>
                    </div>
                  </div>
                </>
              )}

              {activeTab === "matrix" && (
                <div className="app-floor-grid">
                  {FLOOR_SAMPLE.map((item) => (
                    <div key={item.unit} className="app-unit-tile">
                      <div className="app-unit-head">
                        <span>{item.unit}</span>
                        <span className={`badge ${item.badge}`}>{item.status}</span>
                      </div>
                      <div className="app-unit-name">{item.tenant}</div>
                    </div>
                  ))}
                </div>
              )}

              {activeTab === "dispatch" && (
                <div className="app-sla-list">
                  {VENDOR_DISPATCH.map((row) => (
                    <div key={row.vendor} className="app-sla-row">
                      <div>
                        <strong>{row.vendor}</strong>
                        <span>{row.scope}</span>
                      </div>
                      <span className={`badge ${row.badge}`}>{row.sla}</span>
                    </div>
                  ))}
                </div>
              )}

              <div className="app-frame-foot">
                <span>Launch KEYRA to query live ledgers, MCP tools &amp; SOPs</span>
                <button type="button" className="btn btn-primary" onClick={enterCopilotChat}>
                  <MessageSquare size={13} />
                  <span>KEYRA</span>
                </button>
              </div>
            </div>
          </div>
          </div>
        </section>

        <section ref={proofRef} className="proof-strip" aria-label="Verified Operational Benchmarks">
          <div className="proof-cell">
            <div className="proof-value">
              <DigitRoller value="6" active={rollActive} />
            </div>
            <div className="proof-label">Enforced RBAC permission roles</div>
          </div>
          <div className="proof-cell">
            <div className="proof-value">
              <DigitRoller value="4" active={rollActive} />
              <span>h</span>
            </div>
            <div className="proof-label">Critical M&E & Fire SLA window</div>
          </div>
          <div className="proof-cell">
            <div className="proof-value">
              <DigitRoller value="8" active={rollActive} />
            </div>
            <div className="proof-label">Indexed Glenmarie property manuals</div>
          </div>
          <div className="proof-cell">
            <div className="proof-value">
              <span>RM&nbsp;</span>
              <DigitRoller value="0" active={rollActive} />
            </div>
            <div className="proof-label">Per-token cloud inference spend</div>
          </div>
        </section>

        <section id="thesis" ref={momentRef} className="moment-section" aria-label="KEYRA Architectural Thesis">
          <div className="moment-sticky">
            <div className="moment-kicker">Why KEYRA Exists</div>
            <p className="mo-wh-text">
              {THESIS_TOKENS.map((tok, i) => (
                <span
                  key={i}
                  className={`mo-wh-word ${i < litCount ? "is-on" : ""} ${tok.accent ? "mo-wh-accent" : ""}`}
                >
                  {tok.text}{" "}
                </span>
              ))}
            </p>
          </div>
        </section>

        <section id="capabilities" className="intro-section" aria-labelledby="cap-heading">
          <div className="section-header">
            <div className="section-kicker">PropOS Core Capabilities</div>
            <h2 id="cap-heading" className="section-title">
              Every department wired to one verified source of truth.
            </h2>
            <p className="section-desc">
              Designed specifically around Glenmarie Commercial Centre operational documents, unit inventories, and
              contractor directories.
            </p>
          </div>

          <div className="intro-grid-3">
            <article className="arch-card">
              <div className="arch-card-icon">
                <FileCheck2 size={18} />
              </div>
              <h3>Cited Policy Retrieval</h3>
              <p>
                Staff queries return exact clause references across fire evacuation, renovation fit-out deposits, and
                facility booking SOPs without sending proprietary leases to third-party servers.
              </p>
              <div className="arch-card-meta">ChromaDB + Ollama Qwen2.5</div>
            </article>

            <article className="arch-card">
              <div className="arch-card-icon">
                <Building2 size={18} />
              </div>
              <h3>Deterministic Rent & Fit-Out Ledgers</h3>
              <p>
                All rent figures, utility deposits, arrears aging, and approval states are computed strictly from SQLite
                records. Language models never guess monetary totals.
              </p>
              <div className="arch-card-meta">Zero-Hallucination SQL Layer</div>
            </article>

            <article className="arch-card">
              <div className="arch-card-icon">
                <Wrench size={18} />
              </div>
              <h3>Contractor SLA & Approval Gates</h3>
              <p>
                Maintenance tickets triage urgency automatically, match certified vendors from the approved directory, and
                route expenses over policy thresholds to Property Manager sign-off.
              </p>
              <div className="arch-card-meta">Human-in-the-Loop Approvals</div>
            </article>
          </div>
        </section>

        <section className="intro-section" aria-labelledby="sec-heading">
          <div className="section-header">
            <div className="section-kicker">Zero-Trust Access & Self-Service</div>
            <h2 id="sec-heading" className="section-title">
              Private portfolio data stays on your own hardware.
            </h2>
          </div>

          <div className="intro-grid-2">
            <article className="arch-card">
              <div className="arch-card-icon">
                <Lock size={18} />
              </div>
              <h3>Six-Role Scope Isolation</h3>
              <p>
                Admin, Property Manager, Technician, Accountant, Owner, and Tenant sessions each enforce server-side API
                boundaries, JWT verification, and complete audit trails.
              </p>
              <div className="arch-card-meta">RBAC Enforced per Endpoint</div>
            </article>

            <article className="arch-card">
              <div className="arch-card-icon">
                <ShieldCheck size={18} />
              </div>
              <h3>Instant QR Intake with Unit Verification</h3>
              <p>
                Tenants scan unit QR codes to submit photographic defect reports, book loading bays, and track live SLA
                resolution progress without installing any mobile app.
              </p>
              <div className="arch-card-meta">/portal/:unitCode Live Intake</div>
            </article>
          </div>
        </section>

        <section id="faq" className="intro-section" aria-labelledby="faq-heading">
          <div className="section-header">
            <div className="section-kicker">System Reference</div>
            <h2 id="faq-heading" className="section-title">
              Technical clarity before launch.
            </h2>
          </div>

          <div className="faq-grid">
            <div className="faq-item">
              <h3>What happens when I press the KEYRA button?</h3>
              <p>
                KEYRA takes you straight into the on-premise Agentic Copilot Chat workspace backed by Offline Hybrid
                RAG v4, live SQLite unit ledgers, and scoped MCP operational tools.
              </p>
            </div>

            <div className="faq-item">
              <h3>How does Copilot separate building SOPs from live accounting numbers?</h3>
              <p>
                Intent classification separates semantic knowledge queries (resolved via indexed SOP manuals) from unit,
                lease, invoice, and ticket queries (resolved directly from validated SQLite rows).
              </p>
            </div>

            <div className="faq-item">
              <h3>Can KEYRA run without internet access or external API keys?</h3>
              <p>
                Yes. When local Ollama models and SQLite run on your host, all document embeddings, staff chat
                inference, and database transactions execute locally at zero external API cost.
              </p>
            </div>

            <div className="faq-item">
              <h3>How do technicians and tenants collaborate on urgent faults?</h3>
              <p>
                Tenants report defects through unit QR codes, which immediately create prioritized work orders visible to
                Technicians, Contractors, and Property Managers in the Operations console.
              </p>
            </div>
          </div>
        </section>

        <section className="intro-closing" aria-label="Launch KEYRA Workspace">
          <img src="/brand/keyra.webp" alt="KEYRA AI Mascot" className="closing-mascot-img" />
          <div className="intro-eyebrow">
            <SlidersHorizontal size={13} />
            <span>Ready for Live Operations</span>
          </div>
          <h2>
            Enter <em>KEYRA</em> and command your portfolio.
          </h2>
          <p>
            Step straight into KEYRA Agentic Copilot Chat with offline SOP citations, MCP tools, and live ledgers.
          </p>
          <button type="button" className="keyra-launch-btn" onClick={enterCopilotChat}>
            <span className="keyra-launch-left">
              <span className="keyra-launch-mark" aria-hidden="true">
                <MessageSquare size={18} />
              </span>
              <span>
                <span className="keyra-launch-title">KEYRA</span>
                <span className="keyra-launch-sub">Launch Agentic Copilot Chat</span>
              </span>
            </span>
            <span className="keyra-launch-arrow" aria-hidden="true">
              <ArrowRight size={17} />
            </span>
          </button>
        </section>

        <footer className="intro-footer">
          <span>KEYRA V3 · Glenmarie Commercial Centre Property Operating System</span>
          <span>Local Ollama Qwen2.5 · Deterministic SQLite Ledgers · Zero Slop UI</span>
        </footer>
      </main>
    </div>
  );
}
