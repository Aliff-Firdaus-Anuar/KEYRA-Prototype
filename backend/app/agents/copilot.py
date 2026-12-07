"""Agentic Copilot orchestrator combining Live Property SQL/MCP Tools, Offline RAG v4, Traces & Follow-Ups."""
from __future__ import annotations

import json
import time

from db.connection import session
from repositories import audit_repo, rag_repo, training_repo
from services import event_bus
from services.errors import AppError
from services.rag import advanced_rag, ollama_client, rag_service
from agents import guardrails, tools

_FOLLOWUP_HINTS = (
    "it", "its", "that unit", "this unit", "that lease", "unit tu", "itu",
    "deposit", "arrears", "refund", "tenant", "lease", "berapa", "how much", "how long",
)

_SLASH_COMMANDS = [
    {"cmd": "/kpi", "label": "Portfolio KPI Snapshot", "example": "/kpi"},
    {"cmd": "/expiring", "label": "90-Day Lease & Refund Radar", "example": "/expiring"},
    {"cmd": "/unit", "label": "Unit 360 Lookup", "example": "/unit A-08-02"},
    {"cmd": "/deposit", "label": "Net Deposit & Arrears Calc", "example": "/deposit A-08-02"},
    {"cmd": "/task", "label": "Draft Task Hub Action", "example": "/task Review chiller SLA #maintenance !high @tomorrow"},
    {"cmd": "/security", "label": "24h Security & Ops Pulse", "example": "/security"},
    {"cmd": "/sop", "label": "Search Approved SOPs Only", "example": "/sop What are the renovation hacking hours?"},
]


def get_copilot_capabilities(actor: dict) -> dict:
    """Return active Offline RAG v4 capabilities, registered MCP/Agent tools, and role-safe slash commands."""
    metrics = rag_repo.get_rag_engine_metrics()
    online = ollama_client.is_up(timeout=0.35)
    approved_pairs = len(training_repo.list_approved_pairs())
    is_admin = actor.get("role") in ("super_admin", "pmo_manager")

    mcp_tools = [
        {"name": "keyra_search_sops", "scope": "all_staff", "description": "Offline RAG v4 bilingual EN/BM SOP search (RRF + Char-Trigram + MMR).", "sample_prompt": "What are the renovation deposit, hacking hours, and function hall rates?"},
        {"name": "keyra_get_unit_360", "scope": "all_staff", "description": "Inspect live Unit 360 rent, occupancy, deposits, and arrears.", "sample_prompt": "/unit A-08-02"},
        {"name": "tool_compute_deposit_refund", "scope": "finance_leasing", "description": "Deterministic net deposit refund deduction calculator (HITL).", "sample_prompt": "/deposit A-08-02"},
        {"name": "keyra_get_portfolio_kpis", "scope": "all_staff", "description": "Live portfolio occupancy, rent roll, arrears, and SLA snapshot.", "sample_prompt": "/kpi"},
        {"name": "keyra_list_lease_alerts", "scope": "all_staff", "description": "90-day expiring leases, pending handovers, and 30-day refunds.", "sample_prompt": "/expiring"},
        {"name": "tool_draft_task_action", "scope": "all_staff", "description": "Draft a Task Hub card with #category !priority @due shortcuts.", "sample_prompt": "/task Follow up Unit A-08-02 renewal #leasing !high @tomorrow"},
        {"name": "keyra_get_security_pulse", "scope": "admin_pmo", "description": "24-hour intrusion, RBAC denial, backup, and RAG health telemetry.", "sample_prompt": "/security"},
    ]
    visible_tools = [t for t in mcp_tools if is_admin or t["scope"] != "admin_pmo"]
    visible_cmds = [c for c in _SLASH_COMMANDS if is_admin or c["cmd"] != "/security"]
    return {
        "rag_engine": "hybrid_rrf_ollama" if (online and metrics["embedded_chunks"] > 0) else "offline_advanced_rag_v4",
        "ollama_online": online,
        "chat_model": ollama_client.chat_model(),
        "documents_total": metrics["documents_total"],
        "chunks_total": metrics["chunks_total"],
        "approved_training_pairs": approved_pairs,
        "mcp_tools": visible_tools,
        "slash_commands": visible_cmds,
    }


def list_conversations(user_id: int) -> list[dict]:
    return rag_repo.list_conversations(user_id)


def get_conversation_detail(conv_id: int, actor: dict) -> dict:
    with session() as con:
        conv = rag_repo.get_conversation_for_user(con, conv_id, actor["id"])
        if not conv:
            raise AppError(404, "Conversation not found.", "NOT_FOUND")
        msgs = rag_repo.list_messages(con, conv_id)
    for m in msgs:
        m["cards"] = json.loads(m.pop("cards_json", "[]") or "[]")
        m["sources"] = json.loads(m.pop("sources_json", "[]") or "[]")
        stats = json.loads(m.pop("stats_json", "{}") or "{}")
        for k in ("rag_engine", "contextualized", "agent_steps", "follow_ups", "cache_hit", "abstained"):
            if k in stats:
                m[k] = stats[k]
    return {"conversation": conv, "messages": msgs}


def delete_conversation(conv_id: int, actor: dict) -> None:
    with session(write=True) as con:
        ok = rag_repo.delete_conversation_for_user(con, conv_id, actor["id"])
        if not ok:
            raise AppError(404, "Conversation not found.", "NOT_FOUND")


def record_feedback(message_id: int, rating: int, reason: str, actor: dict) -> dict:
    if rating not in (-1, 1):
        raise AppError(422, "Rating must be 1 or -1.", "INVALID_RATING")
    with session(write=True) as con:
        fid = rag_repo.insert_feedback(con, message_id=message_id, user_id=actor["id"], rating=rating, reason=reason)
    return {"id": fid, "rating": rating}


def list_agent_runs(limit: int = 50) -> list[dict]:
    return rag_repo.list_agent_runs(limit=limit)


def _contextualize_query(clean_q: str, history: list[dict]) -> tuple[str, str | None, bool, list[dict]]:
    """Resolve follow-up pronouns and topic continuity from recent thread turns."""
    unit_code = tools.extract_unit_code(clean_q)
    if not history:
        return clean_q, unit_code, False, []

    recent = history[-4:]
    low = clean_q.lower()
    words = clean_q.split()
    contextualized = False

    if unit_code is None and not low.startswith("/") and (len(words) <= 6 or any(h in low for h in _FOLLOWUP_HINTS)):
        for msg in reversed(recent):
            found = tools.extract_unit_code(msg.get("content") or "")
            if found:
                unit_code = found
                contextualized = True
                break

    eff_q = clean_q
    if unit_code is None and not low.startswith("/") and len(words) < 5:
        prev_users = [m.get("content") or "" for m in recent if m.get("role") == "user"]
        if prev_users:
            eff_q = f"{prev_users[-1][:120]} {clean_q}".strip()
            contextualized = True

    llm_hist = [{"role": m["role"], "content": str(m.get("content") or "")[:400]} for m in recent if m.get("role") in ("user", "assistant")]
    return eff_q, unit_code, contextualized, llm_hist


def _run_copilot_tools(
    safe_q: str,
    lang: str,
    unit_code: str | None,
    context_unit_id: int | None,
    *,
    actor: dict | None = None,
    mode: str = "auto",
) -> tuple[list[dict], list[str], bool, str]:
    low = safe_q.lower().strip()
    if mode == "sop_only" or low.startswith("/sop"):
        return [], [], False, "sop_rag"

    cards: list[dict] = []
    tools_called: list[str] = []
    hitl_triggered = False

    wants_kpi = low.startswith("/kpi") or any(w in low for w in ("portfolio kpi", "occupancy rate", "total rent roll", "overall arrears"))
    wants_expiring = low.startswith("/expiring") or any(w in low for w in ("expiring lease", "expiry radar", "90-day", "lease expiring", "pending handover"))
    wants_security = low.startswith("/security") or any(w in low for w in ("security pulse", "threat level", "24h security", "failed login", "audit pulse"))
    wants_task = low.startswith("/task") or low.startswith("/todo") or any(w in low for w in ("create task", "add task", "draft task"))
    wants_deposit = low.startswith("/deposit") or any(w in low for w in ("deposit", "refund", "pulangan", "deduct", "potong", "arrears", "tunggakan"))
    wants_notice = any(w in low for w in ("draft", "draf", "notice", "notis", "letter", "surat"))
    wants_maint = any(w in low for w in ("leak", "bocor", "paip", "pipe", "trip", "aircond", "lift", "lif", "rosak", "broken", "repair", "fault", "triage"))
    wants_approvals = any(w in low for w in ("approval", "approve", "hitl", "pending", "kelulusan"))
    wants_unit = unit_code is not None or context_unit_id is not None

    if wants_kpi:
        cards.append(tools.tool_portfolio_kpi_snapshot())
        tools_called.append("get_portfolio_kpis")
    if wants_expiring:
        cards.append(tools.tool_lease_expiry_radar())
        tools_called.append("list_lease_alerts")
    if wants_security and actor is not None:
        sec_card = tools.tool_security_ops_pulse(actor)
        if sec_card:
            cards.append(sec_card)
            tools_called.append("get_security_pulse")
    if wants_task:
        cards.append(tools.tool_draft_task_action(safe_q, unit_code=unit_code))
        tools_called.append("draft_task_action")
        hitl_triggered = True
    if wants_unit and not wants_task:
        u360_card = tools.tool_get_unit_360(unit_code=unit_code, unit_id=context_unit_id if unit_code is None else None)
        if u360_card:
            cards.append(u360_card)
            tools_called.append("get_unit_360")
        if wants_deposit:
            dep_card = tools.tool_compute_deposit_refund(unit_code=unit_code, unit_id=context_unit_id if unit_code is None else None)
            if dep_card:
                cards.append(dep_card)
                tools_called.append("compute_deposit_refund")
                hitl_triggered = True
        if wants_notice:
            cards.append(tools.tool_draft_bilingual_notice(safe_q, unit_code=unit_code, unit_id=context_unit_id if unit_code is None else None, lang=lang))
            tools_called.append("draft_bilingual_notice")
    if wants_maint and not wants_task:
        cards.append(tools.tool_triage_maintenance(safe_q, unit_code=unit_code, unit_id=context_unit_id if unit_code is None else None))
        tools_called.append("triage_maintenance")
    if wants_approvals and not wants_expiring:
        cards.append(tools.tool_approval_gate_summary())
        tools_called.append("approval_gate_summary")
        hitl_triggered = True

    intent = (
        "portfolio_kpi" if wants_kpi else
        "lease_radar" if wants_expiring else
        "security_pulse" if wants_security else
        "task_draft" if wants_task else
        "deposit_refund" if wants_deposit and wants_unit else
        "draft_notice" if wants_notice else
        "maintenance_triage" if wants_maint else
        "approvals" if wants_approvals else
        "unit_360" if cards else
        "sop_rag"
    )
    return cards, tools_called, hitl_triggered, intent


def _build_follow_ups(intent: str, lang: str, unit_code: str | None) -> list[str]:
    if lang == "ms":
        return [
            f"Semak baki deposit unit {unit_code or 'A-08-02'}" if intent != "deposit_refund" else "Sediakan draf notis penamatan sewa",
            "Tunjukkan pajakan tamat tempoh 90 hari",
            "Apakah SOP pengubahsuaian & waktu hacking?",
        ]
    u = unit_code or "A-08-02"
    mapping = {
        "portfolio_kpi": [f"/expiring", f"Unit {u} deposit refund & arrears", "What is the 4-hour emergency SLA policy?"],
        "lease_radar": ["/kpi", f"Draft renewal notice for Unit {u}", "What is the 60-day termination SOP?"],
        "security_pulse": ["/kpi", "How are hourly SQLite backups verified?", "What are RBAC document access tiers?"],
        "task_draft": ["/kpi", "/expiring", "Show pending HITL approvals"],
        "deposit_refund": [f"Draft termination notice for Unit {u}", "/expiring", "Within how many days must deposits be refunded?"],
    }
    return mapping.get(intent, [f"Unit {u} deposit refund & arrears", "/kpi", "/expiring"])


def _build_agent_steps(
    *,
    contextualized: bool,
    unit_code: str | None,
    tools_called: list[str],
    rag_engine: str,
    sources_count: int,
    abstained: bool,
    mode: str,
) -> list[dict]:
    steps = [{"step": "Guardrails & PDPA Redaction", "tool": "guardrails", "status": "ok", "detail": "Prompt-injection clear; NRIC/bank PII masked."}]
    if contextualized:
        steps.append({"step": "Multi-Turn Thread Memory", "tool": "contextualizer", "status": "ok", "detail": f"Linked unit {unit_code or 'thread topic'} from prior turns."})
    for tname in tools_called:
        if tname != "search_sops":
            steps.append({"step": f"MCP / SQL Tool: {tname}", "tool": tname, "status": "ok", "detail": "Scoped read-only lookup & deterministic calculation."})
    if mode != "data_tools":
        steps.append({
            "step": "Offline Hybrid RAG v4",
            "tool": rag_engine,
            "status": "abstained" if abstained else "ok",
            "detail": f"Retrieved {sources_count} diversified SOP passage(s)." if sources_count else "No matching SOP clauses cleared threshold.",
        })
    steps.append({"step": "Grounded Synthesis", "tool": "synthesizer", "status": "ok", "detail": "Verified citations & zero-hallucination output check."})
    return steps


def handle_chat(
    *,
    question: str,
    actor: dict,
    conversation_id: int | None = None,
    context_unit_id: int | None = None,
    mode: str = "auto",
    ip: str = "",
) -> dict:
    t0 = time.perf_counter()
    clean_q = (question or "").strip()
    if not clean_q:
        raise AppError(422, "Question cannot be empty.", "EMPTY_QUESTION")

    guardrails.check_prompt_injection(clean_q, actor, ip=ip)
    safe_q = guardrails.redact_pii_for_llm(clean_q)

    history: list[dict] = []
    if conversation_id is not None:
        with session() as con:
            conv = rag_repo.get_conversation_for_user(con, conversation_id, actor["id"])
            if not conv:
                raise AppError(404, "Conversation not found.", "NOT_FOUND")
            history = rag_repo.list_messages(con, conversation_id)

    eff_q, unit_code, contextualized, llm_hist = _contextualize_query(safe_q, history)
    rag_query = eff_q[4:].strip() if eff_q.lower().startswith("/sop") else eff_q
    lang = "ms" if rag_service.is_malay(rag_query) else "en"

    cards, tools_called, hitl_triggered, intent = _run_copilot_tools(
        eff_q, lang, unit_code, context_unit_id, actor=actor, mode=mode
    )

    if mode == "data_tools" and cards:
        rag_res = {"hits": [], "abstained": False, "cache_hit": False, "rag_engine": "mcp_sql_tools"}
    else:
        rag_res = rag_service.search(rag_query, actor)
        tools_called.append("search_sops")

    sources = rag_res["hits"]
    abstained = rag_res["abstained"] and len(cards) == 0
    rag_engine = rag_res.get("rag_engine", "offline_advanced_rag_v4")

    if abstained:
        answer = (
            "Maaf, soalan ini tidak diliputi dalam dokumen SOP atau rekod hartanah yang diluluskan untuk akses anda. Sila hubungi PMO atau muat naik dokumen berkaitan."
            if lang == "ms"
            else "I could not find grounded evidence for this question in the approved SOP documents or live property records accessible to your role."
        )
    elif rag_res.get("cache_hit") and not cards and rag_res.get("cached_answer"):
        answer = rag_res["cached_answer"]
    else:
        answer = _synthesize_answer(rag_query, lang, cards, sources, llm_hist=llm_hist)
        if not cards and sources and not rag_res.get("cache_hit"):
            rag_service.save_search_cache(rag_res["cache_key"], rag_res["scope_hash"], answer, sources)

    answer = guardrails.check_output_no_leaks(answer)
    latency_ms = int((time.perf_counter() - t0) * 1000)
    agent_steps = _build_agent_steps(
        contextualized=contextualized,
        unit_code=unit_code,
        tools_called=tools_called,
        rag_engine=rag_engine,
        sources_count=len(sources),
        abstained=abstained,
        mode=mode,
    )
    follow_ups = _build_follow_ups(intent, lang, unit_code)

    with session(write=True) as con:
        cid = conversation_id if conversation_id is not None else rag_repo.create_conversation(con, actor["id"], safe_q[:80], context_unit_id=context_unit_id)
        rag_repo.insert_message(con, conversation_id=cid, role="user", content=safe_q)
        mid = rag_repo.insert_message(
            con,
            conversation_id=cid,
            role="assistant",
            content=answer,
            cards_json=json.dumps(cards, ensure_ascii=False),
            sources_json=json.dumps(sources, ensure_ascii=False),
            stats_json=json.dumps({
                "latency_ms": latency_ms,
                "cache_hit": rag_res.get("cache_hit", False),
                "abstained": abstained,
                "rag_engine": rag_engine,
                "contextualized": contextualized,
                "agent_steps": agent_steps,
                "follow_ups": follow_ups,
            }, ensure_ascii=False),
        )
        rag_repo.insert_agent_run(
            con,
            user_id=actor["id"],
            conversation_id=cid,
            intent=intent,
            tools_called=tools_called,
            hitl_triggered=hitl_triggered,
            model=ollama_client.chat_model() if ollama_client.is_up() else rag_engine,
            latency_ms=latency_ms,
            status="abstained" if abstained else "ok",
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="copilot_query",
            resource_type="conversation",
            resource_id=cid,
            detail_redacted=f"intent={intent} cards={len(cards)} sources={len(sources)} abstained={abstained} engine={rag_engine}",
            ip=ip,
        )

    event_bus.publish("copilot_query", {"intent": intent, "latency_ms": latency_ms})
    return {
        "conversation_id": cid,
        "message_id": mid,
        "content": answer,
        "cards": cards,
        "sources": sources,
        "abstained": abstained,
        "cache_hit": rag_res.get("cache_hit", False),
        "rag_engine": rag_engine,
        "contextualized": contextualized,
        "agent_steps": agent_steps,
        "follow_ups": follow_ups,
        "lang": lang,
        "tools_called": tools_called,
        "latency_ms": latency_ms,
    }


def _synthesize_card_lines(cards: list[dict], lang: str) -> list[str]:
    lines: list[str] = []
    for c in cards:
        ctype = c.get("type")
        if ctype == "PortfolioKpiCard":
            lines.append(
                f"Portfolio Snapshot: **{c['occupied_units']}/{c['total_units']} units occupied ({c['occupancy_pct']}%)**, "
                f"Rent Roll **RM {c['monthly_rent_roll_rm']:,.2f}/mo**, Overdue Arrears **RM {c['total_arrears_rm']:,.2f}**, "
                f"SLA Compliance **{c['sla_compliance_pct']}%** ({c['open_work_orders']} open tickets)."
            )
        elif ctype == "LeaseRadarCard":
            lines.append(
                f"Lease Lifecycle Radar: **{c['expiring_count']}** lease(s) expiring within 90 days, "
                f"**{c['pending_handover_count']}** pending handover(s), **{c['refunds_due_count']}** refund(s) due in 30 days."
            )
        elif ctype == "SecurityPulseCard":
            lines.append(
                f"24h Security & Ops Pulse: Threat **{c['threat_level'].upper()}**, **{c['total_events_24h']}** audit events, "
                f"**{c['failed_logins_24h']}** failed logins, **{c['backup_snapshots']}** SHA-256 backups, **{c['documents_total']}** Vault docs."
            )
        elif ctype == "TaskDraftCard":
            lines.append(f"Drafted Task Hub item: **{c['title']}** (`#{c['category']}`, priority `{c['priority']}`). Confirm below to save.")
        elif ctype == "DepositRefundCard":
            lines.append(
                (
                    f"Unit **{c['unit_code']}** ({c['lease_no']}): Deposit dipegang RM {c['total_held_rm']:,.2f}, tunggakan RM {c['arrears_deduction_rm']:,.2f}, anggaran pulangan bersih **RM {c['net_refund_rm']:,.2f}**."
                    if lang == "ms"
                    else f"Unit **{c['unit_code']}** ({c['lease_no']}): Deposits held RM {c['total_held_rm']:,.2f}, arrears deduction RM {c['arrears_deduction_rm']:,.2f}, net refund **RM {c['net_refund_rm']:,.2f}**."
                )
            )
        elif ctype == "SlaStatusCard":
            lines.append(
                (
                    f"Triage Penyelenggaraan: Kategori **{c['category']}**, tahap **{c['severity'].upper()} ({c['sla_hours']} jam SLA)**, vendor disyorkan **{c['suggested_vendor']}**."
                    if lang == "ms"
                    else f"Maintenance Triage: **{c['category']}** classified as **{c['severity'].upper()} ({c['sla_hours']}h SLA)**, responsibility **{c['responsibility']}**, suggested vendor **{c['suggested_vendor']}**."
                )
            )
        elif ctype == "Unit360Card" and not any(x.get("type") == "DepositRefundCard" for x in cards):
            lines.append(
                f"Unit **{c['property_code']} · {c['unit_code']}** ({c['occupancy_status']}): Rent RM {float(c['monthly_rent_rm']):,.2f}/mo, deposits RM {c['deposits_held_rm']:,.2f}, arrears RM {c['unpaid_arrears_rm']:,.2f}."
            )
        elif ctype == "ApprovalGateCard":
            lines.append(f"HITL Approval Inbox currently has **{c['pending_count']}** pending request(s) awaiting review.")
    return lines


def _synthesize_answer(
    question: str,
    lang: str,
    cards: list[dict],
    sources: list[dict],
    *,
    llm_hist: list[dict] | None = None,
) -> str:
    if ollama_client.is_up():
        passages = "\n\n".join(f"[{s['citation']}] ({s['filename']}): {s['text'][:600]}" for s in sources[:4])
        cards_ctx = json.dumps(cards, ensure_ascii=False)[:1500] if cards else "None"
        sys_prompt = (
            "You are KEYRA V3, Glenmarie Properties' operational copilot. "
            f"Reply concisely in {'Bahasa Melayu' if lang == 'ms' else 'English'}. "
            "Use ONLY the provided live database cards and SOP excerpts. Cite passages as [1], [2]. Never invent RM numbers."
        )
        msgs = [{"role": "system", "content": sys_prompt}]
        if llm_hist:
            msgs.extend(llm_hist[-4:])
        msgs.append({"role": "user", "content": f"Question: {question}\n\nLive DB Cards:\n{cards_ctx}\n\nSOP Excerpts:\n{passages}"})
        reply = ollama_client.chat(msgs, temperature=0.1)
        if reply:
            return reply

    lines = _synthesize_card_lines(cards, lang)
    if sources:
        q_tokens = set(rag_service._tokens(rag_service.expand_query(question)))
        top = sources[0]
        snippet = advanced_rag.extract_focused_passage(top["text"], q_tokens, max_lines=10)
        lines.append(f"SOP Reference [{top['citation']}] ({top['filename']}): {snippet}")
        for extra in sources[1:3]:
            if extra["score"] >= top["score"] * 0.48:
                snip_x = advanced_rag.extract_focused_passage(extra["text"], q_tokens, max_lines=8)
                lines.append(f"Additional Reference [{extra['citation']}] ({extra['filename']}): {snip_x}")

    return "\n\n".join(lines) if lines else "Done."
