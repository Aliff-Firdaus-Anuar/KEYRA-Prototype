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
  ShieldCheck,
  SlidersHorizontal,
  Sun,
  CheckCircle2,
} from "lucide-react";
import { useAuth } from "../auth/AuthContext";

type FrameTabKey = "ask" | "tasks" | "policies";

const TASK_SAMPLE = [
  { unit: "Unit 1-02", title: "Tenancy Renewal Follow-Up", status: "Due Today", badge: "badge-warn" },
  { unit: "Lobby", title: "AC & Chiller Inspection", status: "In Progress", badge: "badge-info" },
  { unit: "Finance", title: "Monthly Rent Roll Pack", status: "Completed", badge: "badge-ok" },
  { unit: "Unit 2-01", title: "Fit-Out Deposit Check", status: "Scheduled", badge: "badge-ok" },
];

const POLICY_SAMPLE = [
  { title: "Renovation & Fit-Out Guidelines", scope: "Working hours, deposits & contractor rules", tag: "Updated", badge: "badge-ok" },
  { title: "Facility Booking & Access Rules", scope: "Loading bay, EV charger & after-hours access", tag: "Approved", badge: "badge-info" },
  { title: "Tenancy Renewal & Refund Guide", scope: "60-day notice & 30-day deposit refund", tag: "Policy", badge: "badge-ok" },
];

const THESIS_TOKENS: Array<{ text: string; accent?: boolean }> = [
  { text: "One" },
  { text: "calm" },
  { text: "workspace" },
  { text: "for" },
  { text: "PAC" },
  { text: "teams", accent: true },
  { text: "to" },
  { text: "find" },
  { text: "trusted" },
  { text: "policies,", accent: true },
  { text: "stay" },
  { text: "on" },
  { text: "top" },
  { text: "of" },
  { text: "daily" },
  { text: "tasks,", accent: true },
  { text: "and" },
  { text: "work" },
  { text: "faster" },
  { text: "together." },
];

export function IntroPage() {
  const navigate = useNavigate();
  const { user } = useAuth();

  const [activeTab, setActiveTab] = useState<FrameTabKey>("ask");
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

  const tabIndex = activeTab === "ask" ? 0 : activeTab === "tasks" ? 1 : 2;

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
          <Link to="/" className="intro-brand" aria-label="PAC KEYRA Home">
            <img src="/brand/logo-mark.png" alt="PAC Logo" />
            <div className="intro-brand-text">
              <b>KEYRA</b>
              <span>PAC AI Assistant</span>
            </div>
          </Link>

          <nav className="intro-nav" aria-label="Landing Navigation">
            <a href="#workspace">Meet KEYRA</a>
            <a href="#thesis">Why KEYRA</a>
            <a href="#capabilities">How It Helps</a>
            <a href="#faq">Common Questions</a>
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
              <span>PAC · Private Internal AI Assistant</span>
            </div>

            <h1 id="hero-heading" className="intro-h1">
              <span className="hero-line-mask">
                <span className="hero-line-inner hero-line-1">Meet KEYRA, your everyday</span>
              </span>
              <span className="hero-line-mask">
                <span className="hero-line-inner hero-line-2">
                  <em>PAC</em> workplace
                </span>
              </span>
              <span className="hero-line-mask">
                <span className="hero-line-inner hero-line-3">assistant.</span>
              </span>
            </h1>

            <p className="intro-lead hero-fade-1">
              KEYRA helps every PAC team member find company policies, check unit and tenancy updates, and organize
              daily tasks in seconds — all privately inside our own office network.
            </p>

            <div className="intro-launch-block hero-fade-2">
              <button
                type="button"
                className="keyra-launch-btn"
                onClick={enterCopilotChat}
                aria-label="Launch KEYRA"
              >
                <span className="keyra-launch-left">
                  <span className="keyra-launch-mark" aria-hidden="true">
                    <Play size={18} fill="currentColor" />
                  </span>
                  <span>
                    <span className="keyra-launch-title">Launch KEYRA</span>
                    <span className="keyra-launch-sub">Start a conversation with KEYRA</span>
                  </span>
                </span>
                <span className="keyra-launch-arrow" aria-hidden="true">
                  <ArrowRight size={17} />
                </span>
              </button>

              <div className="intro-secondary-links">
                <Link to={user ? "/copilot" : "/login?next=/copilot"} className="intro-text-link">
                  <MessageSquare size={14} />
                  <span>Open Copilot Chat</span>
                </Link>
              </div>
            </div>
          </div>

          <div className="hero-app-enter">
            <div className="intro-mascot-banner">
              <img src="/brand/keyra.webp" alt="KEYRA AI Robot Mascot" className="intro-mascot-img" />
              <div className="intro-mascot-copy">
                <strong>Meet KEYRA, Ready Whenever You Are</strong>
                <span>
                  Ask a question in English or Bahasa Melayu, draft a task, or look up any PAC policy in seconds.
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

            <div id="workspace" className="app-frame" aria-label="PAC KEYRA Interactive Preview">
              <div className="app-frame-bar">
                <div className="app-frame-title">
                  <div className="app-frame-dots" aria-hidden="true">
                    <span />
                    <span />
                    <span />
                  </div>
                  <span>PAC · KEYRA Workspace</span>
                </div>
                <span className="badge badge-ok">Private &amp; Ready</span>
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
                  aria-selected={activeTab === "ask"}
                  onClick={() => setActiveTab("ask")}
                >
                  Ask Anything
                </button>
                <button
                  type="button"
                  role="tab"
                  className="app-tab-btn"
                  aria-selected={activeTab === "tasks"}
                  onClick={() => setActiveTab("tasks")}
                >
                  Organize Tasks
                </button>
                <button
                  type="button"
                  role="tab"
                  className="app-tab-btn"
                  aria-selected={activeTab === "policies"}
                  onClick={() => setActiveTab("policies")}
                >
                  Find Policies
                </button>
              </div>

              <div className="app-frame-body" role="tabpanel">
                {activeTab === "ask" && (
                  <>
                    <div className="app-chat-msg app-chat-user">
                      What are the renovation working hours and deposit needed for Unit 1-02?
                    </div>
                    <div className="app-chat-msg app-chat-ai">
                      <strong>PAC Policy Answer:</strong> Renovation work is permitted Monday to Friday, 9:00 AM – 5:00 PM
                      (no noisy hacking after hours), with a refundable RM 500 security deposit. Unit 1-02 currently
                      has an active tenancy on file.
                      <div className="app-cite-row">
                        <span className="app-cite-chip">PAC Renovation &amp; Fit-Out Policy</span>
                        <span className="app-cite-chip">Unit 1-02 Active Tenancy</span>
                      </div>
                    </div>
                  </>
                )}

                {activeTab === "tasks" && (
                  <div className="app-floor-grid">
                    {TASK_SAMPLE.map((item) => (
                      <div key={item.unit} className="app-unit-tile">
                        <div className="app-unit-head">
                          <span>{item.unit}</span>
                          <span className={`badge ${item.badge}`}>{item.status}</span>
                        </div>
                        <div className="app-unit-name">{item.title}</div>
                      </div>
                    ))}
                  </div>
                )}

                {activeTab === "policies" && (
                  <div className="app-sla-list">
                    {POLICY_SAMPLE.map((row) => (
                      <div key={row.title} className="app-sla-row">
                        <div>
                          <strong>{row.title}</strong>
                          <span>{row.scope}</span>
                        </div>
                        <span className={`badge ${row.badge}`}>{row.tag}</span>
                      </div>
                    ))}
                  </div>
                )}

                <div className="app-frame-foot">
                  <span>Ready to try it? Open KEYRA anytime.</span>
                  <button type="button" className="btn btn-primary" onClick={enterCopilotChat}>
                    <MessageSquare size={13} />
                    <span>Launch KEYRA</span>
                  </button>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section id="thesis" ref={momentRef} className="moment-section" aria-label="Why KEYRA Exists">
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
            <div className="section-kicker">How KEYRA Helps</div>
            <h2 id="cap-heading" className="section-title">
              Every department connected to one trusted source of truth.
            </h2>
            <p className="section-desc">
              Built around PAC&apos;s own handbooks, unit records, and daily team workflows so staff spend less time
              searching and more time getting things done.
            </p>
          </div>

          <div className="intro-grid-3">
            <article className="arch-card">
              <div className="arch-card-icon">
                <FileCheck2 size={18} />
              </div>
              <h3>Instant Policy Answers</h3>
              <p>
                Get clear answers from approved PAC handbooks and SOPs in seconds, with the exact document named so
                you can double-check anytime.
              </p>
              <div className="arch-card-meta">Always Cited</div>
            </article>

            <article className="arch-card">
              <div className="arch-card-icon">
                <Building2 size={18} />
              </div>
              <h3>Live Portfolio &amp; Tenancy Clarity</h3>
              <p>
                Check unit status, deposits, renewals, and arrears without digging through multiple spreadsheets or
                waiting on email threads.
              </p>
              <div className="arch-card-meta">Real-Time PAC Records</div>
            </article>

            <article className="arch-card">
              <div className="arch-card-icon">
                <CheckCircle2 size={18} />
              </div>
              <h3>Effortless Daily Task Tracking</h3>
              <p>
                Turn any conversation into a tracked task, assign follow-ups across departments, and keep your team
                aligned.
              </p>
              <div className="arch-card-meta">Built-In Task Hub</div>
            </article>
          </div>
        </section>

        <section className="intro-section" aria-labelledby="sec-heading">
          <div className="section-header">
            <div className="section-kicker">Privacy &amp; Trust</div>
            <h2 id="sec-heading" className="section-title">
              Private PAC data stays on our own hardware.
            </h2>
          </div>

          <div className="intro-grid-2">
            <article className="arch-card">
              <div className="arch-card-icon">
                <Lock size={18} />
              </div>
              <h3>Private by Design</h3>
              <p>
                Every conversation, policy, and tenant record stays strictly inside PAC&apos;s own server. Nothing is
                ever sent to public AI clouds.
              </p>
              <div className="arch-card-meta">100% Internal Network</div>
            </article>

            <article className="arch-card">
              <div className="arch-card-icon">
                <ShieldCheck size={18} />
              </div>
              <h3>Right Access for Every Team</h3>
              <p>
                Each staff member sees only the workspaces and documents relevant to their department, keeping sensitive
                records protected.
              </p>
              <div className="arch-card-meta">Department-Scoped Access</div>
            </article>
          </div>
        </section>

        <section id="faq" className="intro-section" aria-labelledby="faq-heading">
          <div className="section-header">
            <div className="section-kicker">Common Questions</div>
            <h2 id="faq-heading" className="section-title">
              Everything you need to know to get started.
            </h2>
          </div>

          <div className="faq-grid">
            <div className="faq-item">
              <h3>How do I start using KEYRA?</h3>
              <p>
                Click Launch KEYRA, sign in with your PAC email, and ask a question in plain English or Bahasa Melayu.
                You can also switch between Chat, Task, and SOP modes anytime.
              </p>
            </div>

            <div className="faq-item">
              <h3>Which AI model should I pick inside KEYRA?</h3>
              <p>
                Everyday (Qwen 3 8B) is selected by default for balanced daily work. Pick Fast (Gemma 4 E2B) for quick
                lookups, or Detailed (GPT-OSS 20B) when you want deeper analysis.
              </p>
            </div>

            <div className="faq-item">
              <h3>Is our company data safe and private?</h3>
              <p>
                Yes. KEYRA runs 100% inside PAC&apos;s own office server, so your documents, tenant records, and
                conversations never leave our internal network.
              </p>
            </div>

            <div className="faq-item">
              <h3>How do I keep my chats organized?</h3>
              <p>
                Use the Active and Archived tabs in Copilot to archive finished conversations or restore them later.
                Inactive chats are automatically archived after 7 days.
              </p>
            </div>
          </div>
        </section>

        <section className="intro-closing" aria-label="Launch KEYRA Workspace">
          <img src="/brand/keyra.webp" alt="KEYRA AI Mascot" className="closing-mascot-img" />
          <div className="intro-eyebrow">
            <SlidersHorizontal size={13} />
            <span>Ready When You Are</span>
          </div>
          <h2>
            Launch <em>KEYRA</em> and get back time in your day.
          </h2>
          <p>
            Step straight into KEYRA to ask policy questions, check live PAC records, and organize your team&apos;s
            daily tasks.
          </p>
          <button type="button" className="keyra-launch-btn" onClick={enterCopilotChat}>
            <span className="keyra-launch-left">
              <span className="keyra-launch-mark" aria-hidden="true">
                <MessageSquare size={18} />
              </span>
              <span>
                <span className="keyra-launch-title">Launch KEYRA</span>
                <span className="keyra-launch-sub">Start a conversation with KEYRA</span>
              </span>
            </span>
            <span className="keyra-launch-arrow" aria-hidden="true">
              <ArrowRight size={17} />
            </span>
          </button>
        </section>

        <footer className="intro-footer">
          <span>PAC · KEYRA</span>
          <span>Private Internal AI Assistant</span>
        </footer>
      </main>
    </div>
  );
}
