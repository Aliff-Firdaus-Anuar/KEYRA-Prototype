# System Architecture (`docs/ARCHITECTURE.md`)

> **Design Principle:** Strict one-directional dependency hierarchy, 100% on-premise execution (`RM 0` cloud cost), and atomic vertical slices.

---

## 01 High-Level System Overview

```mermaid
flowchart TB
    subgraph FE["Frontend · React 19 + TypeScript + Vite"]
        SHELL["Unified Shell & Role-Aware Nav"]
        PAGES["Domain & Enterprise Modules<br/>Dashboard · Analytics BI · Properties · Tenancies · Finance<br/>Maintenance · Operations · Approvals · Workspaces · Tasks<br/>Vault · Copilot · Training · War Room · Security Ops · Profile"]
        DRAWER["Persistent Copilot Drawer + /copilot + Live SSE Stream<br/>Auto-Correct · Interactive Cards · Outlook/Teams .ics"]
    end

    subgraph BE["Backend · FastAPI (Python 3.14)"]
        ROUTES["app/routes/ — HTTP & SSE Endpoints, Pydantic v2, Auth/RBAC Guards"]
        SERVICES["app/services/ — SLA Engine, Billing, HITL Rules, Approvals, Exports"]
        AGENTS["app/agents/ — Level 2/3 Router, Read-Only SQL Tools, Draft Tools, Guardrails"]
        RAG["app/services/rag/ — Ingestion, Metadata Filter, Cache, Hybrid Search, Rerank, Abstain"]
        REPOS["app/repositories/ — Parameterized SQL, Department Scoping, Audit Logging"]
    end

    subgraph LOCAL["Protected Local Data & AI Runtime (GlenmarieV3Data/)"]
        DB[("SQLite (PRAGMA secure_delete=ON)<br/>or Local PostgreSQL")]
        VAULT["Department Document Vault + Confidential Vault"]
        OLLAMA["Local Ollama (127.0.0.1:11434)<br/>gemma4:e2b · qwen3:8b · bge-m3"]
        WHISPER["Offline faster-whisper (Voice & Media)"]
    end

    FE --> ROUTES
    ROUTES --> SERVICES --> REPOS --> DB
    ROUTES --> AGENTS
    AGENTS --> SERVICES
    AGENTS --> RAG --> VAULT
    AGENTS --> OLLAMA
    SERVICES --> WHISPER
```

### Dependency Rules
1. `routes` call `services` or `agents` — **never** SQL or `repositories` directly.
2. `services` and `agents` call `repositories` — **never** import FastAPI `Request`/`Response` or `routes`.
3. `repositories` own all SQL (`?` placeholders) and enforce `actor` department/role scope.
4. `agents` execute **read-only** or **draft-creating** operations; state-changing financial/legal actions flow through `services.approvals`.

---

## 02 Technology Stack

| Layer | Choice | Rationale |
| :--- | :--- | :--- |
| **Backend API** | Python 3.14 + **FastAPI** + **Pydantic v2** + Uvicorn | Preserves V2 ecosystem, typed schemas, SSE streaming, fast local startup |
| **Database** | **SQLite** (`PRAGMA secure_delete = ON`) with SQL dialect abstraction for **PostgreSQL** | Zero-ops single-machine deployment today; clean migration path for multi-server scale |
| **Frontend** | **React + TypeScript + Vite** + **Tailwind CSS v4** (bound to CSS custom properties) | Component reuse for complex Property/Unit 360°, Finance tables, Approval Inbox, and interactive AI cards |
| **Data & Charts** | **TanStack Query** + **React Router** + **Lucide React** + **Chart.js / Recharts** | Optimistic caching, strict accessible data tables paired with every chart |
| **Local LLM & VLM** | **Ollama** (`gemma4:e2b` default/vision, `qwen3:8b` fast EN/BM, `gpt-oss:20b` complex) | 100% offline inference, zero token bills, full data sovereignty |
| **Embeddings & Search** | **`bge-m3`** (multilingual EN/BM) + **SQLite FTS5 / BM25** + optional local cross-encoder reranker | Native cross-lingual Malay ↔ English SOP retrieval |
| **Voice & Media** | **`faster-whisper`** (`small`, CPU `int8` / CUDA `auto`) | Reuses V2 offline transcription with immediate media deletion |
| **Exports & Docs** | `openpyxl` (formula-safe), `reportlab` / `weasyprint` (PDF), `pypdf`, `python-docx`, `python-pptx` | Proven V2 document parsers and board-pack generators |
| **Optional Integrations** | Microsoft Entra ID OAuth2 + PKCE & Graph (`httpx`), internal SMTP, redacted Admin Telegram (`ops_telegram`) | Opt-in via `.env` (`docs/MICROSOFT_365_SETUP.md`); functions 100% offline without them |

---

## 03 Repository Layout

```text
KEYRA V3/
├── CLAUDE.md                        # Mandatory AI & developer engineering contract
├── README.md                        # Project overview & module index
├── .gitignore                       # Blocks GlenmarieV3Data/, .env, DBs, build outputs
├── .env.example                     # Safe documented environment template
├── docs/                            # Phase 0 specs + MICROSOFT_365_SETUP.md + PRODUCTION_ROLLOUT.md
├── deploy/                          # Caddyfile, nginx-keyra.conf & Windows Task Scheduler PS1 pack
├── backend/
│   ├── pyproject.toml
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py                  # FastAPI lifespan, security headers, SPA static serving
│   │   ├── config.py                # Env + settings loader, GlenmarieV3Data path resolver
│   │   ├── db/                      # Connection manager, migrations, seeders
│   │   ├── repositories/            # Domain SQL modules (portfolio, leasing, maintenance, finance, ...)
│   │   ├── services/                # Business logic (SLA, billing, approvals, diagnostics, microsoft_sso, exports)
│   │   │   └── rag/                 # Ingestion, chunker, metadata filter, cache, hybrid search, rerank
│   │   ├── agents/                  # Copilot router, read-only SQL tools, draft tools, guardrails, PII masker
│   │   ├── routes/                  # Thin HTTP & SSE routers with Auth/RBAC dependencies
│   │   ├── tools/                   # bootstrap_production.py, hourly_backup.py, restore_data.py, seed_demo.py, run_golden_eval.py
│   │   └── mcp/                     # Least-privilege local MCP server (stdio / localhost HTTP)
│   └── tests/                       # Isolated pytest unit, API, RBAC/IDOR, security & golden eval tests
├── frontend/
│   ├── package.json
│   ├── vite.config.ts
│   ├── index.html
│   └── src/
│       ├── styles/                  # tokens.css, base.css, components.css (Architectural Luxury v3)
│       ├── api/                     # Typed fetch client + TanStack Query hooks
│       ├── components/              # Shell, Nav, DataTable, StatusBadge, SlaTimer, InteractiveAiCards
│       ├── features/                # dashboard, analytics, workspaces, tasks, vault, warroom, training, systemops, profile, admin, copilot, intro
│       └── types/                   # Shared TypeScript interfaces matching Pydantic schemas
├── .agents/skills/                  # 20 installed governance, audit, bug-hunter, export & department skills
├── golden/                          # Bilingual EN/BM RAG & SQL-tool golden benchmark dataset
└── sample_data/                     # Synthetic Glenmarie SOPs (.docx, .xlsx, .pdf, .md) auto-indexed as Markdown
```

---

## 04 Production RAG v3 Pipeline (Zero-Hallucination Design)

Synthesized from V2's strengths plus the scaling and gating patterns in `Keyra_V3.zip` (`#20–#25`, `#56`):

```mermaid
flowchart LR
    Q["User Query (EN / BM)<br/>+ Actor Role & Scope"] --> GUARD["Input Guardrail &<br/>PII Redaction"]
    GUARD --> META["1. Metadata Pre-Filter<br/>(access_tier, department, property_id, doc_type)"]
    META --> CACHE["2. Multi-Layer Cache<br/>(FAQ Answer Cache + Retrieval Cache)"]
    CACHE -- "Cache Hit" --> ANS["Return Grounded Answer + [n] Citations"]
    CACHE -- "Cache Miss" --> RET["3. Hybrid Retrieval<br/>bge-m3 Vector + FTS5/BM25 (RRF)"]
    RET --> RERANK["4. Rerank & Abstention Gate<br/>(Top 5–10 chunks max)"]
    RERANK -- "Score < Threshold" --> ABSTAIN["Abstain: Not Covered in Approved Docs"]
    RERANK -- "Grounded" --> LLM["5. Local LLM Synthesis<br/>+ Grounding Check + Cache Write"]
```

1. **Offline Async Ingestion:** Document upload writes atomically to `GlenmarieV3Data/vault/`, queues parsing (`pypdf` text-layer, `docx`, `xlsx`, `pptx`, `md`), chunks procedures intact, and stores vectors + rich metadata (`access_tier`, `department`, `property_id`, `unit_id`, `doc_type`, `effective_date`) directly in the database (replacing V2's flat JSON RAM file). Embeddings are computed in bounded batches (`KEYRA_EMBED_BATCH_SIZE`, default 32) so a 300-chunk SOP never rides on one long HTTP call; any chunk that could not be embedded is counted and reported (`unembedded_chunks`) instead of being stored silently. Image-only / scanned PDFs carry no text layer and are rejected with `EMPTY_DOCUMENT`, surfacing in the ingestion job's `failed_files` rather than being indexed as empty documents.
2. **Metadata-First Pre-Filter:** Access tier and department filters run *before* similarity scoring so unauthorized chunks are mathematically unreachable.
3. **Multi-Layer Caching:** Caches high-frequency tenant/staff SOP answers and top-k chunk sets, invalidated automatically whenever a document in that scope is uploaded, updated, or archived.
4. **Rerank + Abstention Gate:** Limits LLM context to `5–10` top reranked chunks. If evidence falls below `abstain_threshold`, KEYRA refuses to guess and offers to escalate or search a different scope.
5. **Policy Learning Studio (Official Policy Distillation):** `POST /api/training/learn-policy` ingests official policies as `doc_type = "policy"` (authority boost in ranking), archives older versions of the same policy together with their derived `training_qa` documents, distills headings/bullet clauses/RM-and-SLA table rows into verified Q&A rules, and runs an immediate mastery self-test that reports grounded `policy mastery_rate`.
6. **2,500-File Batch Ingestion:** Bulk/ZIP uploads commit `document` + `chunk` + `ingestion_job_item` rows in transactional batches of `25` files (no per-file fsync for batches `> 50`), narrow candidate chunks with **RBAC-scoped FTS5** before scoring, and re-embed via Ollama in non-locking micro-batches so a large corpus never blocks the SQLite write path.

---

## 05 KEYRA V2 (`Aliff-Firdaus-Anuar/keyra`) Reuse vs. Retire Matrix

| Component from KEYRA V2 | Decision | Plan for KEYRA V3 |
| :--- | :---: | :--- |
| PBKDF2-SHA256 auth, lockouts, `HttpOnly`/`SameSite=Strict` sessions, step-up re-auth | **KEEP & PORT** | Port core auth & extend with 6-role department RBAC (`backend/app/services/auth.py`) |
| Bilingual EN/BM query expansion, shorthand correction, procedure chunker | **KEEP & UPGRADE** | Port into `backend/app/services/rag/` with DB-backed chunks, metadata filters & caching |
| Confidential Policy Vault (30-min unlock, atomic writes) | **KEEP & PORT** | Preserve for `super_admin` sensitive circulars, legal disputes, and board docs |
| Formula-safe `.xlsx` workbook, `.docx` brief & PDF generator | **KEEP & EXPAND** | Serves Board Packs across `.xlsx`, `.docx`, and `.pdf` with `Cache-Control: no-store` |
| SHA-256 verified GFS automated backups & restore | **KEEP & PORT** | Runs hourly automated GFS snapshots (`backup_service.py`) + live `/system-ops` monitoring |
| Offline `faster-whisper` voice & media attachment transcription | **KEEP & PORT** | Preserve for Live Voice and voice-note maintenance intake |
| Microsoft 365 Entra/Outlook Calendar & Telegram redacted digest | **KEEP (OPT-IN)** | Entra OAuth2 + PKCE (`microsoft_sso_service.py`), Graph unread/calendar sync, `.ics` invites & redacted Telegram |
| Task Hub, Curated AI Training Studio & HITL AI War Room | **EVOLVED V3.5+** | Kanban + Week Calendar Task Hub, live SSE, AST/SAST War Room probes (`diagnostics_service.py`), Q&A Studio |
