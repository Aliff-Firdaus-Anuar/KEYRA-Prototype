import { useEffect, useRef, useState, type MouseEvent } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight, Play, ShieldCheck, Sparkles } from "lucide-react";
import { useAuth } from "../auth/AuthContext";

const MARQUEE_ITEMS = [
  "Live Unit 360° Ledgers",
  "Bilingual EN · BM · Manglish Copilot",
  "Escrow Deposit & Arrears Aging",
  "4-Hour Emergency Maintenance SLA",
  "Level 2 Human-in-the-Loop Approvals",
  "6-Role PDPA Vault & Step-Up Auth",
  "Zero Cloud Fees · 100% On-Premise",
  "XLSX Board Packs & PDF Lease Extractor",
];

export function IntroPage() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [scrollRatio, setScrollRatio] = useState(0);
  const [tilt, setTilt] = useState({ rx: 0, ry: 0 });
  const deckRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    function onScroll() {
      const doc = document.documentElement;
      const max = Math.max(1, doc.scrollHeight - doc.clientHeight);
      setScrollRatio(Math.min(1, Math.max(0, window.scrollY / max)));
    }
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    const els = Array.from(document.querySelectorAll(".intro-reveal"));
    if (!els.length) return;
    const reduced =
      window.matchMedia("(prefers-reduced-motion: reduce)").matches ||
      document.documentElement.getAttribute("data-motion") === "off";
    if (reduced || !("IntersectionObserver" in window)) {
      els.forEach((el) => el.classList.add("is-visible"));
      return;
    }
    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            io.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.12 },
    );
    els.forEach((el, i) => {
      (el as HTMLElement).style.transitionDelay = `${(i % 4) * 65}ms`;
      io.observe(el);
    });
    return () => io.disconnect();
  }, []);

  function onDeckMove(e: MouseEvent<HTMLDivElement>) {
    if (document.documentElement.getAttribute("data-motion") === "off") return;
    const rect = deckRef.current?.getBoundingClientRect();
    if (!rect) return;
    const nx = (e.clientX - rect.left) / rect.width - 0.5;
    const ny = (e.clientY - rect.top) / rect.height - 0.5;
    setTilt({ rx: -ny * 7, ry: nx * 9 });
  }

  function launchKeyraCinema() {
    navigate("/launch");
  }

  return (
    <div style={{ position: "relative", minHeight: "100vh" }}>
      {/* Spatial Full-Bleed Motion Backdrop */}
      <div className="spatial-stage" aria-hidden="true">
        <video className="spatial-video" autoPlay muted loop playsInline preload="metadata">
          <source src="/brand/bg-intro.mp4" type="video/mp4" />
        </video>
        <div className="spatial-scrim" />
        <div className="spatial-grid" />
      </div>

      {/* Scroll Progress Hairline */}
      <div
        className="intro-scroll-bar"
        aria-hidden="true"
        style={{ transform: `scaleX(${scrollRatio})` }}
      />

      {/* Floating Glass Header */}
      <header className="intro-header">
        <div className="intro-glass-bar">
          <a href="#top" className="intro-brand" aria-label="KEYRA V3 Home">
            <img src="/brand/logo-mark.png" alt="KEYRA Mark" />
            <b>KEYRA V3</b>
            <span>Glenmarie Properties</span>
          </a>

          <nav className="intro-nav" aria-label="Showcase sections">
            <a href="#capabilities">Capabilities</a>
            <a href="#intelligence">Document &amp; AI Studio</a>
            <a href="#trust">Security &amp; PDPA</a>
            <a href="#faq">FAQ</a>
            <a href="/portal" onClick={(e) => { e.preventDefault(); navigate("/portal"); }}>Tenant QR Portal</a>
          </nav>

          <div className="row-actions">
            {user ? (
              <button type="button" className="btn btn-sm" onClick={() => navigate("/dashboard")}>
                Dashboard
              </button>
            ) : (
              <button type="button" className="btn btn-sm" onClick={() => navigate("/login")}>
                Staff Sign In
              </button>
            )}
            <button type="button" className="btn btn-primary btn-sm" onClick={launchKeyraCinema}>
              <Play size={13} fill="currentColor" /> Launch KEYRA
            </button>
          </div>
        </div>
      </header>

      <main id="main-content" className="intro-main">
        {/* KINETIC HERO STAGE */}
        <section id="top" className="intro-hero">
          <div className="intro-reveal is-visible">
            <div className="intro-eyebrow">
              <span className="intro-beacon" aria-hidden="true" />
              <span>Glenmarie Property Operating System · Local AI</span>
            </div>

            <h1 className="intro-h1">
              One intelligent brain. <em>Every property, lease &amp; RM ringgit.</em>
            </h1>

            <p className="intro-lead">
              Meet <strong>KEYRA V3</strong> — Glenmarie Property Group&apos;s private operational cockpit.
              Query live occupancy, compute exact deposit refunds, dispatch 4-hour emergency SLAs,
              and ask SOPs in English, Bahasa Melayu, or Manglish — running 100% on your own servers.
            </p>

            {/* LARGE PROMINENT KEYRA LAUNCH BUTTON -> VIDEO -> CHAT */}
            <div className="intro-cta-row">
              <div className="keyra-mega-wrap">
                <div className="keyra-mega-aura" aria-hidden="true" />
                <button
                  type="button"
                  className="keyra-mega-btn"
                  onClick={launchKeyraCinema}
                  aria-label="KEYRA — Watch opening animation and enter KEYRA Copilot Chat"
                >
                  <span className="keyra-mega-icon" aria-hidden="true">
                    <Play size={22} fill="currentColor" />
                  </span>
                  <span className="keyra-mega-text">
                    <span className="keyra-mega-word">KEYRA</span>
                    <span className="keyra-mega-sub">Play Intro Film &amp; Enter Chat →</span>
                  </span>
                </button>
              </div>

              <button
                type="button"
                className="btn"
                onClick={() => navigate(user ? "/dashboard" : "/login")}
              >
                {user ? "Open Management Console" : "Staff Sign In"} <ArrowRight size={15} />
              </button>
            </div>

            <ul className="intro-stats" aria-label="Platform Metrics">
              <li>
                <b>6</b>
                <span>RBAC Staff Roles</span>
              </li>
              <li>
                <b>4h SLA</b>
                <span>Emergency Escalation</span>
              </li>
              <li>
                <b>EN · BM</b>
                <span>Bilingual Hybrid RAG v3</span>
              </li>
              <li>
                <b>RM 0</b>
                <span>Monthly Cloud AI Fees</span>
              </li>
            </ul>
          </div>

          {/* Interactive 3D Floating Preview Deck */}
          <div
            ref={deckRef}
            className="intro-deck intro-reveal is-visible"
            onMouseMove={onDeckMove}
            onMouseLeave={() => setTilt({ rx: 0, ry: 0 })}
            aria-hidden="true"
          >
            <div
              className="deck-stage"
              style={{ transform: `rotateX(${tilt.rx}deg) rotateY(${tilt.ry}deg)` }}
            >
              <div className="deck-card deck-main">
                <div className="deck-top">
                  <span className="deck-dots">
                    <i />
                    <i />
                    <i />
                  </span>
                  <strong style={{ color: "var(--text-strong)" }}>KEYRA V3 Copilot</strong>
                  <em className="deck-live">● Live DB + RAG</em>
                </div>

                <div className="deck-query">Unit A-08-02 deposit refund &amp; arrears?</div>

                <div className="deck-answer">
                  <img src="/brand/keyra.webp" alt="" />
                  <div>
                    <p style={{ margin: 0, fontSize: "0.88rem", color: "var(--text-strong)", lineHeight: 1.55 }}>
                      Unit <strong>A-08-02</strong> (LSE-TA-A0802): Deposits held{" "}
                      <span className="tabular">RM 13,875.00</span>, arrears deduction{" "}
                      <span className="tabular">RM 5,633.25</span>, estimated net refund{" "}
                      <strong className="tabular" style={{ color: "var(--primary)" }}>RM 8,241.75</strong>.
                    </p>
                    <div className="row-actions" style={{ marginTop: "0.55rem", gap: "0.4rem" }}>
                      <span className="badge badge-ok">[1] Glenmarie_Tenancy_FAQ_SOP.md</span>
                      <span className="badge badge-warn">Level 2 HITL Gate</span>
                    </div>
                  </div>
                </div>
              </div>

              <div className="deck-card deck-float-kpi">
                <div className="kpi-label">Grounded Evidence</div>
                <div className="kpi-value" style={{ fontSize: "1.65rem" }}>100%</div>
                <svg viewBox="0 0 120 32" width="100%" height="28" style={{ color: "var(--primary)" }}>
                  <polyline
                    points="2,26 22,20 44,22 68,12 92,14 118,4"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2.4"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              </div>

              <div className="deck-card deck-float-sla">
                <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.35rem" }}>
                  <span className="badge badge-danger">Emergency 4h SLA</span>
                  <span className="mono" style={{ fontSize: "0.74rem", color: "var(--muted)" }}>A-12-03</span>
                </div>
                <div style={{ fontSize: "0.84rem", fontWeight: 600, color: "var(--text-strong)" }}>
                  HydroFix Plumbing · Dispatched
                </div>
                <div style={{ fontSize: "0.74rem", color: "var(--muted)", marginTop: "0.2rem" }}>
                  Auto-routed from BM “paip bocor”
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* KINETIC CAPABILITIES MARQUEE */}
        <div className="intro-marquee" aria-hidden="true">
          <div className="intro-marquee-track">
            {[...MARQUEE_ITEMS, ...MARQUEE_ITEMS].map((label, idx) => (
              <span key={idx} className="intro-marquee-item">
                <span className="intro-marquee-dot" />
                <span>{label}</span>
              </span>
            ))}
          </div>
        </div>

        {/* CAPABILITIES BENTO SHOWCASE */}
        <section id="capabilities" className="intro-section">
          <div className="intro-section-head intro-reveal">
            <div className="page-kicker">Core Operating System</div>
            <h2>
              Built for real property ROI. <em>Not another blank chatbox.</em>
            </h2>
            <p>
              Every question in KEYRA V3 connects directly to SQLite property records, department-scoped
              SOPs, and human-approved financial workflows.
            </p>
          </div>

          <div className="intro-bento">
            <article className="intro-card intro-card-wide intro-reveal">
              <span className="intro-card-tag">01 · Agentic Bilingual Copilot</span>
              <h3>Ask in English, Bahasa Melayu, or Manglish — get live RM math and cited SOPs.</h3>
              <p>
                Whether Leasing checks a 60-day notice or a technician types &ldquo;paip bocor A-12-03&rdquo;,
                KEYRA expands bilingual synonyms, searches FTS5 + local vector chunks within your RBAC tier,
                and renders interactive cards you can act on immediately.
              </p>
              <div className="voice-wave" aria-hidden="true">
                <i />
                <i />
                <i />
                <i />
                <i />
                <i />
                <i />
              </div>
            </article>

            <article className="intro-card intro-reveal">
              <span className="intro-card-tag">02 · Unit 360° &amp; Floor Matrix</span>
              <h3>Every Tower &amp; Retail Lot at a glance.</h3>
              <p>
                Visual Floor-Stack occupancy grid showing live tenants, active leases, deposits held, arrears,
                open work orders, and PDPA-masked owner details.
              </p>
            </article>

            <article className="intro-card intro-reveal">
              <span className="intro-card-tag">03 · Maintenance SLA Engine</span>
              <h3>Weekend-aware SLA &amp; Kanban.</h3>
              <p>
                4-hour Emergency, 24-hour Urgent, and 3-working-day Normal SLA timers, vendor panel directory,
                and automated Preventive Maintenance spawning.
              </p>
            </article>

            <article className="intro-card intro-reveal">
              <span className="intro-card-tag">04 · Finance &amp; Escrow Ledger</span>
              <h3>Zero-formula-injection XLSX Board Packs.</h3>
              <p>
                Idempotent monthly rent generation, payment receipts, 30/60/90+ day arrears aging bars,
                and one-click Executive Board Packs.
              </p>
            </article>

            <article className="intro-card intro-reveal">
              <span className="intro-card-tag">05 · Operations Concierge Desk</span>
              <h3>Permits, Facilities &amp; EV Passes.</h3>
              <p>
                6-step RM 3,000 renovation permit workflow, conflict-free Hall &amp; Meeting Pod bookings,
                RFID tags, and EV 11kW kWh metering.
              </p>
            </article>
          </div>
        </section>

        {/* DOCUMENT & AI STUDIO */}
        <section id="intelligence" className="intro-section">
          <div className="intro-section-head intro-reveal">
            <div className="page-kicker">Document &amp; Tool Studio</div>
            <h2>
              Drop a lease PDF or defect photo. <em>KEYRA does the heavy lifting.</em>
            </h2>
            <p>
              Every document stays on local storage inside GlenmarieV3Data with SHA-256 verification and automatic
              abstention when a question is outside approved company policies.
            </p>
          </div>

          <div className="format-grid intro-reveal">
            {[
              { tag: "PDF / DOCX", title: "Lease Extractor", desc: "Parses tenant, unit, dates, RM rent & deposits into a review draft." },
              { tag: "PNG / JPG", title: "Defect Photo Triage", desc: "Classifies SLA severity, responsibility & vendor callout." },
              { tag: "XLSX", title: "Board Pack & Rent Roll", desc: "Safe spreadsheet import/export with formula injection sanitization." },
              { tag: "RAG v3", title: "Scoped Knowledge Vault", desc: "General, Department & Super Admin Confidential chunk isolation." },
              { tag: "HITL", title: "Approval Inbox Gates", desc: "RM >500 vendor spend & deposit refunds require Finance/Admin sign-off." },
              { tag: "MCP", title: "Local MCP Bridge", desc: "Least-privilege Model Context Protocol tools for desktop AI agents." },
            ].map((item) => (
              <div key={item.title} className="format-pill">
                <span className="mono" style={{ fontSize: "0.74rem", color: "var(--primary)", fontWeight: 700 }}>
                  {item.tag}
                </span>
                <strong style={{ color: "var(--text-strong)", fontSize: "0.96rem" }}>{item.title}</strong>
                <span style={{ fontSize: "0.82rem", color: "var(--muted)" }}>{item.desc}</span>
              </div>
            ))}
          </div>
        </section>

        {/* TRUST, SECURITY & PDPA */}
        <section id="trust" className="intro-section">
          <div className="intro-section-head intro-reveal">
            <div className="page-kicker">Malaysian PDPA &amp; Security Architecture</div>
            <h2>
              Enterprise defense. <em>Built into every layer.</em>
            </h2>
          </div>

          <div className="intro-bento">
            <article className="intro-card intro-card-half intro-reveal">
              <div className="row-actions">
                <ShieldCheck size={18} style={{ color: "var(--ok)" }} />
                <span className="intro-card-tag" style={{ color: "var(--ok)" }}>Fernet PII Encryption &amp; Step-Up Auth</span>
              </div>
              <h3>NRICs and bank accounts masked by default.</h3>
              <p>
                Plaintext ID numbers are only revealed after explicit business reason logging into the tamper-evident
                audit trail. Executive payouts and confidential uploads enforce fresh password step-up re-authentication.
              </p>
            </article>

            <article className="intro-card intro-card-half intro-reveal">
              <div className="row-actions">
                <Sparkles size={18} style={{ color: "var(--accent)" }} />
                <span className="intro-card-tag" style={{ color: "var(--accent)" }}>AI Guardrails &amp; Golden Evals</span>
              </div>
              <h3>Prompt-injection firewall + abstention on unknowns.</h3>
              <p>
                Jailbreak attempts return HTTP 403 and log to the security console. Verified against an 18-case
                automated Golden Evaluation suite with 100% RBAC isolation and 100% red-team block rate.
              </p>
            </article>
          </div>
        </section>

        {/* FAQ */}
        <section id="faq" className="intro-section">
          <div className="intro-section-head intro-reveal">
            <div className="page-kicker">Before You Launch</div>
            <h2>Frequently Asked Questions</h2>
          </div>

          <div className="faq-list intro-reveal">
            <details className="faq-item">
              <summary>What happens when I press the large KEYRA button?</summary>
              <p>
                KEYRA plays the signature full-screen opening animation film and seamlessly transitions straight into
                the KEYRA Agentic Copilot Chat workspace (signing in once if your session isn&apos;t active yet).
              </p>
            </details>
            <details className="faq-item">
              <summary>Does KEYRA V3 send any Glenmarie tenant or financial data to external cloud APIs?</summary>
              <p>
                No. All SQLite ledgers, uploaded documents, FTS5 indexes, and local Ollama inference stay on your local
                Windows host at RM 0 monthly cloud AI cost.
              </p>
            </details>
            <details className="faq-item">
              <summary>Can I switch between Dark Obsidian and Light Alabaster themes?</summary>
              <p>
                Yes. Once inside the workspace, open Display Preferences (⚙) in the top bar to switch Obsidian/Alabaster
                themes, text scale (S to XL), or reduced-motion mode anytime.
              </p>
            </details>
          </div>
        </section>

        {/* CLOSING MONOLITH CTA */}
        <section className="intro-closing intro-reveal" aria-label="Launch KEYRA">
          <img src="/brand/logo-mark.png" alt="KEYRA Mark" style={{ width: "3.2rem", height: "3.2rem" }} />
          <h2>
            Ready to step inside <em>KEYRA V3?</em>
          </h2>
          <p style={{ margin: 0, maxWidth: "46ch", color: "var(--muted)" }}>
            Press below to play the KEYRA opening animation and go straight into your bilingual AI Property Copilot.
          </p>
          <div className="keyra-mega-wrap">
            <div className="keyra-mega-aura" aria-hidden="true" />
            <button
              type="button"
              className="keyra-mega-btn"
              onClick={launchKeyraCinema}
            >
              <span className="keyra-mega-icon" aria-hidden="true">
                <Play size={22} fill="currentColor" />
              </span>
              <span className="keyra-mega-text">
                <span className="keyra-mega-word">KEYRA</span>
                <span className="keyra-mega-sub">Launch Intro Video → Enter Chat</span>
              </span>
            </button>
          </div>
        </section>
      </main>
    </div>
  );
}
