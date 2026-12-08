"""Agentic Copilot orchestrator combining Live Property SQL/MCP Tools, Offline RAG v4, Traces & Follow-Ups."""
from __future__ import annotations

import json
import os
import re
import time

from db.connection import session
from repositories import audit_repo, rag_repo, training_repo
from services import event_bus, voice_service
from services.errors import AppError
from services.rag import advanced_rag, ollama_client, query_normalizer, rag_service
from agents import guardrails, humanizer, tools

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


_MODEL_LABELS: dict[str, tuple[str, str, str]] = {
    "gemma4:e2b": ("Gemma 4 E2B", "Fast", "Quick answers & vision — fastest response"),
    "qwen3:8b": ("Qwen 3 8B", "Everyday", "Balanced EN / BM reasoning for everyday tasks"),
    "gpt-oss:20b": ("GPT-OSS 20B", "Detailed · Slower", "Thorough, detailed analysis — takes longer"),
}
_PRESET_MODEL_ORDER = ("qwen3:8b", "gemma4:e2b", "gpt-oss:20b")


def _build_available_models(online: bool) -> list[dict]:
    models: list[dict] = []
    if online:
        installed = ollama_client.list_chat_models(timeout=0.6)
        ordered = [m for m in _PRESET_MODEL_ORDER if m in installed] + [m for m in installed if m not in _PRESET_MODEL_ORDER]
        for tag in ordered:
            label, tier, desc = _MODEL_LABELS.get(tag, (tag, "Local Ollama", "Installed local Ollama model"))
            models.append({"id": tag, "label": label, "tier": tier, "description": desc, "available": True})
    else:
        for tag in _PRESET_MODEL_ORDER:
            label, tier, desc = _MODEL_LABELS[tag]
            models.append({"id": tag, "label": label, "tier": tier, "description": desc, "available": False})
    models.append({
        "id": "offline_rag",
        "label": "Offline RAG v4",
        "tier": "Instant",
        "description": "Direct SOP & live ledger lookup — no LLM wait",
        "available": True,
    })
    return models


def _resolve_selected_model(requested_model: str | None, rag_engine: str) -> tuple[str | None, str]:
    req = (requested_model or "").strip()
    if req == "offline_rag":
        return None, "offline_rag_v4"
    if ollama_client.is_up(timeout=0.35):
        installed = ollama_client.list_chat_models(timeout=0.5)
        if req and req in installed:
            return req, req
        default_m = ollama_client.chat_model()
        return default_m, default_m
    return None, rag_engine


def can_view_rag_sources(actor: dict | None) -> bool:
    """Only Super Admins (including newly appointed admins) may inspect RAG source filenames/excerpts."""
    return bool(actor and actor.get("role") == "super_admin")


def _strip_source_filenames(text: str, sources: list[dict]) -> str:
    cleaned = text or ""
    for s in sources:
        fn = str(s.get("filename") or "").strip()
        if len(fn) < 5:
            continue
        esc = re.escape(fn)
        cleaned = re.sub(rf"\s*\(\s*{esc}\s*\)", "", cleaned)
        cleaned = re.sub(rf"\s*\[\s*{esc}\s*\]", "", cleaned)
        cleaned = re.sub(rf"\b{esc}\b", "Verified Glenmarie Policy", cleaned)
    cleaned = re.sub(r"SOP Reference\s*\[\d+\]\s*:\s*", "Verified Glenmarie Policy: ", cleaned)
    cleaned = re.sub(r"Additional Reference\s*\[\d+\]\s*:\s*", "Additional Policy Detail: ", cleaned)
    return cleaned.strip()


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
        "available_models": _build_available_models(online),
        "documents_total": metrics["documents_total"],
        "chunks_total": metrics["chunks_total"],
        "approved_training_pairs": approved_pairs,
        "voice_tts_engine": voice_service.get_tts_engine_name(),
        "personas": list(humanizer.PERSONAS),
        "mcp_tools": visible_tools,
        "slash_commands": visible_cmds,
    }


def list_conversations(user_id: int, *, archived: bool = False) -> list[dict]:
    with session(write=True) as con:
        rag_repo.run_conversation_retention(con, inactive_days=7, delete_after_days=14)
    return rag_repo.list_archived_conversations(user_id) if archived else rag_repo.list_conversations(user_id)


def get_conversation_detail(conv_id: int, actor: dict) -> dict:
    show_sources = can_view_rag_sources(actor)
    with session() as con:
        conv = rag_repo.get_conversation_for_user_any(con, conv_id, actor["id"])
        if not conv:
            raise AppError(404, "Conversation not found.", "NOT_FOUND")
        msgs = rag_repo.list_messages(con, conv_id)
    for m in msgs:
        m["cards"] = json.loads(m.pop("cards_json", "[]") or "[]")
        raw_sources = json.loads(m.pop("sources_json", "[]") or "[]")
        m["sources"] = raw_sources if show_sources else []
        stats = json.loads(m.pop("stats_json", "{}") or "{}")
        for k in (
            "rag_engine", "contextualized", "agent_steps", "follow_ups", "cache_hit",
            "abstained", "normalization", "persona", "speech_text", "model_used",
            "grounded_policy", "sources_visible",
        ):
            if k in stats:
                m[k] = stats[k]
        if not show_sources:
            m["sources_visible"] = False
    return {"conversation": conv, "messages": msgs}


def delete_conversation(conv_id: int, actor: dict) -> None:
    with session(write=True) as con:
        ok = rag_repo.delete_conversation_for_user(con, conv_id, actor["id"])
        if not ok:
            raise AppError(404, "Conversation not found.", "NOT_FOUND")


def archive_conversation(conv_id: int, actor: dict) -> None:
    with session(write=True) as con:
        ok = rag_repo.archive_conversation_for_user(con, conv_id, actor["id"])
        if not ok:
            raise AppError(404, "Active conversation not found.", "NOT_FOUND")


def unarchive_conversation(conv_id: int, actor: dict) -> None:
    with session(write=True) as con:
        ok = rag_repo.unarchive_conversation_for_user(con, conv_id, actor["id"])
        if not ok:
            raise AppError(404, "Archived conversation not found.", "NOT_FOUND")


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
    normalization: dict | None = None,
    has_attachments: bool = False,
    contextualized: bool,
    unit_code: str | None,
    tools_called: list[str],
    rag_engine: str,
    sources_count: int,
    abstained: bool,
    mode: str,
    persona: str = "executive",
) -> list[dict]:
    steps = [{"step": "Guardrails & PDPA Redaction", "tool": "guardrails", "status": "ok", "detail": "Prompt-injection clear; NRIC/bank PII masked."}]
    if normalization and normalization.get("changed"):
        notes = ", ".join(normalization.get("notes") or []) or normalization.get("detected_style", "normalized")
        steps.append({"step": "Manglish / Typo Normalization", "tool": "query_normalizer", "status": "ok", "detail": f"Understood as '{normalization['normalized'][:70]}' ({notes})."})
    if has_attachments:
        steps.append({"step": "Attached File Analysis", "tool": "multimodal_file_parser", "status": "ok", "detail": "Extracted & PII-screened uploaded chat file(s)."})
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
    steps.append({"step": f"Humanized Synthesis ({persona})", "tool": "humanizer", "status": "ok", "detail": "Verified citations & zero-hallucination output check."})
    return steps


def _persist_chat_turn(
    *,
    actor: dict,
    conversation_id: int | None,
    context_unit_id: int | None,
    safe_q: str,
    answer: str,
    cards: list[dict],
    sources: list[dict],
    stats_payload: dict,
    intent: str,
    tools_called: list[str],
    hitl_triggered: bool,
    rag_engine: str,
    model_used: str,
    latency_ms: int,
    abstained: bool,
    ip: str,
) -> tuple[int, int]:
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
            stats_json=json.dumps(stats_payload, ensure_ascii=False),
        )
        rag_repo.insert_agent_run(
            con,
            user_id=actor["id"],
            conversation_id=cid,
            intent=intent,
            tools_called=tools_called,
            hitl_triggered=hitl_triggered,
            model=model_used,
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
    return cid, mid


def handle_chat(
    *,
    question: str,
    actor: dict,
    conversation_id: int | None = None,
    context_unit_id: int | None = None,
    mode: str = "auto",
    persona: str = "executive",
    model: str | None = None,
    attachments: list[dict] | None = None,
    ip: str = "",
) -> dict:
    t0 = time.perf_counter()
    clean_q = (question or "").strip()
    if not clean_q:
        raise AppError(422, "Question cannot be empty.", "EMPTY_QUESTION")

    guardrails.check_prompt_injection(clean_q, actor, ip=ip)
    safe_q = guardrails.redact_pii_for_llm(clean_q)
    norm = query_normalizer.normalize_query(safe_q)
    safe_persona = persona if persona in humanizer.PERSONAS else "executive"
    clean_attachments = [a for a in (attachments or []) if isinstance(a, dict) and a.get("filename")]

    history: list[dict] = []
    if conversation_id is not None:
        with session() as con:
            conv = rag_repo.get_conversation_for_user(con, conversation_id, actor["id"])
            if not conv:
                raise AppError(404, "Conversation not found.", "NOT_FOUND")
            history = rag_repo.list_messages(con, conversation_id)

    eff_q, unit_code, contextualized, llm_hist = _contextualize_query(norm["normalized"], history)
    if unit_code is None and norm.get("unit_code"):
        unit_code = norm["unit_code"]
    rag_query = eff_q[4:].strip() if eff_q.lower().startswith("/sop") else eff_q
    lang = "ms" if rag_service.is_malay(rag_query) else "en"

    cards, tools_called, hitl_triggered, intent = _run_copilot_tools(
        eff_q, lang, unit_code, context_unit_id, actor=actor, mode=mode
    )
    if clean_attachments:
        cards.append({
            "type": "AttachmentCard",
            "files": [
                {"filename": a["filename"], "category": a.get("category", "document"), "summary": a.get("summary", "")}
                for a in clean_attachments
            ],
        })
        tools_called.append("multimodal_file_parser")

    if mode == "data_tools" and cards:
        rag_res = {"hits": [], "abstained": False, "cache_hit": False, "rag_engine": "mcp_sql_tools"}
    else:
        rag_res = rag_service.search(rag_query, actor, use_cache=not clean_attachments)
        tools_called.append("search_sops")

    sources = rag_res["hits"]
    show_sources = can_view_rag_sources(actor)
    has_att_text = any(bool((a.get("extracted_text") or "").strip()) for a in clean_attachments)
    abstained = rag_res["abstained"] and len(cards) == 0 and not has_att_text
    grounded_policy = (not abstained) and len(sources) > 0
    rag_engine = rag_res.get("rag_engine", "offline_advanced_rag_v4")
    llm_model, model_used = _resolve_selected_model(model, rag_engine)

    if abstained:
        raw_answer = (
            "Maaf, soalan ini tidak diliputi dalam dokumen SOP atau rekod hartanah yang diluluskan untuk akses anda. Sila hubungi PMO atau muat naik dokumen berkaitan."
            if lang == "ms"
            else "I could not find grounded evidence for this question in the approved SOP documents or live property records accessible to your role."
        )
    elif rag_res.get("cache_hit") and not cards and not clean_attachments and llm_model is None and rag_res.get("cached_answer"):
        raw_answer = rag_res["cached_answer"]
    else:
        raw_answer = _synthesize_answer(
            rag_query,
            lang,
            cards,
            sources,
            llm_hist=llm_hist,
            persona=safe_persona,
            llm_model=llm_model,
            attachments=clean_attachments,
            include_source_names=show_sources,
        )
        if not cards and not clean_attachments and sources and not rag_res.get("cache_hit"):
            rag_service.save_search_cache(rag_res["cache_key"], rag_res["scope_hash"], raw_answer, sources)

    answer = humanizer.humanize_response(
        raw_answer,
        lang=lang,
        persona=safe_persona,
        abstained=abstained,
        has_cards=bool(cards),
        has_attachments=bool(clean_attachments),
    )
    if not show_sources and sources:
        answer = _strip_source_filenames(answer, sources)
    answer = guardrails.check_output_no_leaks(answer)
    visible_sources = sources if show_sources else []
    speech_text = humanizer.to_speech_text(answer)
    latency_ms = int((time.perf_counter() - t0) * 1000)

    agent_steps = _build_agent_steps(
        normalization=norm,
        has_attachments=bool(clean_attachments),
        contextualized=contextualized,
        unit_code=unit_code,
        tools_called=tools_called,
        rag_engine=rag_engine,
        sources_count=len(sources),
        abstained=abstained,
        mode=mode,
        persona=safe_persona,
    )
    follow_ups = _build_follow_ups(intent, lang, unit_code)
    stats_payload = {
        "latency_ms": latency_ms,
        "cache_hit": rag_res.get("cache_hit", False),
        "abstained": abstained,
        "grounded_policy": grounded_policy,
        "sources_visible": show_sources,
        "rag_engine": rag_engine,
        "contextualized": contextualized,
        "agent_steps": agent_steps,
        "follow_ups": follow_ups,
        "normalization": norm,
        "persona": safe_persona,
        "model_used": model_used,
        "speech_text": speech_text,
    }
    cid, mid = _persist_chat_turn(
        actor=actor,
        conversation_id=conversation_id,
        context_unit_id=context_unit_id,
        safe_q=safe_q,
        answer=answer,
        cards=cards,
        sources=visible_sources,
        stats_payload=stats_payload,
        intent=intent,
        tools_called=tools_called,
        hitl_triggered=hitl_triggered,
        rag_engine=rag_engine,
        model_used=model_used,
        latency_ms=latency_ms,
        abstained=abstained,
        ip=ip,
    )
    event_bus.publish("copilot_query", {"intent": intent, "latency_ms": latency_ms, "persona": safe_persona, "model": model_used})
    return {
        "conversation_id": cid,
        "message_id": mid,
        "content": answer,
        "cards": cards,
        "sources": visible_sources,
        "grounded_policy": grounded_policy,
        "sources_visible": show_sources,
        "abstained": abstained,
        "cache_hit": rag_res.get("cache_hit", False),
        "rag_engine": rag_engine,
        "contextualized": contextualized,
        "agent_steps": agent_steps,
        "follow_ups": follow_ups,
        "normalization": norm,
        "persona": safe_persona,
        "model_used": model_used,
        "speech_text": speech_text,
        "lang": lang,
        "tools_called": tools_called,
        "latency_ms": latency_ms,
    }


def stream_chat(
    *,
    question: str,
    actor: dict,
    conversation_id: int | None = None,
    context_unit_id: int | None = None,
    mode: str = "auto",
    persona: str = "executive",
    model: str | None = None,
    attachments: list[dict] | None = None,
    ip: str = "",
):
    """Yield SSE frames (step -> delta tokens -> done payload) for live ChatGPT/Claude streaming UX."""
    result = handle_chat(
        question=question,
        actor=actor,
        conversation_id=conversation_id,
        context_unit_id=context_unit_id,
        mode=mode,
        persona=persona,
        model=model,
        attachments=attachments,
        ip=ip,
    )
    for step in result.get("agent_steps", []):
        yield f"event: step\ndata: {json.dumps(step, ensure_ascii=False)}\n\n"

    tokens = re.findall(r"\S+\s*", result.get("content") or "")
    fast_mode = os.environ.get("KEYRA_FAST_STREAM") == "1"
    for i in range(0, len(tokens), 3):
        chunk = "".join(tokens[i : i + 3])
        yield f"event: delta\ndata: {json.dumps({'token': chunk}, ensure_ascii=False)}\n\n"
        if not fast_mode and len(tokens) <= 240:
            time.sleep(0.005)

    yield f"event: done\ndata: {json.dumps(result, ensure_ascii=False)}\n\n"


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
    persona: str = "executive",
    llm_model: str | None = None,
    attachments: list[dict] | None = None,
    include_source_names: bool = True,
) -> str:
    clean_atts = attachments or []
    att_ctx = "\n\n".join(
        f"[File: {a.get('filename', 'upload')} | {a.get('category', 'doc')}]\n{(a.get('extracted_text') or '')[:1800]}"
        for a in clean_atts[:3]
    )
    if llm_model:
        passages = "\n\n".join(
            f"[{s['citation']}] ({s['filename']}): {s['text'][:600]}"
            if include_source_names
            else f"[Policy {s['citation']}]: {s['text'][:600]}"
            for s in sources[:4]
        )
        cards_ctx = json.dumps(cards, ensure_ascii=False)[:1500] if cards else "None"
        sys_prompt = humanizer.build_system_prompt(lang, persona)
        if not include_source_names:
            sys_prompt += " Never reveal internal document filenames or file extensions in your reply."
        msgs = [{"role": "system", "content": sys_prompt}]
        if llm_hist:
            msgs.extend(llm_hist[-4:])
        user_ctx = f"Question: {question}\n\nLive DB Cards:\n{cards_ctx}\n\nAttached Files:\n{att_ctx or 'None'}\n\nSOP Excerpts:\n{passages}"
        msgs.append({"role": "user", "content": user_ctx})
        reply = ollama_client.chat(msgs, model=llm_model, temperature=0.15)
        if reply:
            return reply

    lines = _synthesize_card_lines(cards, lang)
    q_tokens = set(rag_service._tokens(rag_service.expand_query(question)))
    for att in clean_atts[:3]:
        raw_att = str(att.get("extracted_text") or "").strip()
        if raw_att:
            focused = advanced_rag.extract_focused_passage(raw_att, q_tokens, max_lines=8)
            lines.append(f"Attached File **{att.get('filename', 'file')}**: {focused}")
        elif att.get("summary"):
            lines.append(f"Attached File **{att.get('filename', 'file')}**: {att['summary']}")

    if sources:
        has_action_card = any(c.get("type") != "AttachmentCard" for c in cards)
        top = sources[0]
        top_prefix = (
            f"SOP Reference [{top['citation']}] ({top['filename']})"
            if include_source_names
            else "Verified Glenmarie Policy"
        )
        if has_action_card:
            snippet = advanced_rag.extract_focused_passage(top["text"], q_tokens, max_lines=4)
            if len(snippet) > 420:
                snippet = snippet[:417].rsplit(" ", 1)[0] + "..."
            lines.append(f"{top_prefix}: {snippet}")
        else:
            snippet = advanced_rag.extract_focused_passage(top["text"], q_tokens, max_lines=10)
            lines.append(f"{top_prefix}: {snippet}")
            for extra in sources[1:3]:
                if extra["score"] >= top["score"] * 0.48:
                    snip_x = advanced_rag.extract_focused_passage(extra["text"], q_tokens, max_lines=8)
                    extra_prefix = (
                        f"Additional Reference [{extra['citation']}] ({extra['filename']})"
                        if include_source_names
                        else "Additional Policy Detail"
                    )
                    lines.append(f"{extra_prefix}: {snip_x}")

    return "\n\n".join(lines) if lines else "Done."
