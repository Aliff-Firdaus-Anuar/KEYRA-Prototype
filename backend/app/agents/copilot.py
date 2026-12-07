"""Level 2/3 Agentic Copilot orchestrator combining Live Property DB, Hybrid RAG v3, and Interactive Cards."""
from __future__ import annotations

import json
import time

from db.connection import session
from repositories import audit_repo, rag_repo
from services.errors import AppError
from services.rag import advanced_rag, ollama_client, rag_service
from agents import guardrails, tools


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


_FOLLOWUP_HINTS = (
    "it", "its", "that unit", "this unit", "that lease", "unit tu", "itu",
    "deposit", "arrears", "refund", "tenant", "lease", "berapa", "how much", "how long",
)


def _contextualize_query(clean_q: str, history: list[dict]) -> tuple[str, str | None, bool, list[dict]]:
    """Resolve follow-up pronouns and topic continuity from recent thread turns."""
    unit_code = tools.extract_unit_code(clean_q)
    if not history:
        return clean_q, unit_code, False, []

    recent = history[-4:]
    low = clean_q.lower()
    words = clean_q.split()
    contextualized = False

    if unit_code is None and (len(words) <= 6 or any(h in low for h in _FOLLOWUP_HINTS)):
        for msg in reversed(recent):
            found = tools.extract_unit_code(msg.get("content") or "")
            if found:
                unit_code = found
                contextualized = True
                break

    eff_q = clean_q
    if unit_code is None and len(words) < 5:
        prev_users = [m.get("content") or "" for m in recent if m.get("role") == "user"]
        if prev_users:
            eff_q = f"{prev_users[-1][:120]} {clean_q}".strip()
            contextualized = True

    llm_hist = [{"role": m["role"], "content": str(m.get("content") or "")[:400]} for m in recent if m.get("role") in ("user", "assistant")]
    return eff_q, unit_code, contextualized, llm_hist


def _run_copilot_tools(safe_q: str, lang: str, unit_code: str | None, context_unit_id: int | None) -> tuple[list[dict], list[str], bool, str | None]:
    low = safe_q.lower()
    cards: list[dict] = []
    tools_called: list[str] = []
    hitl_triggered = False

    wants_deposit = any(w in low for w in ("deposit", "refund", "pulangan", "deduct", "potong", "arrears", "tunggakan"))
    wants_notice = any(w in low for w in ("draft", "draf", "notice", "notis", "letter", "surat"))
    wants_maint = any(w in low for w in ("leak", "bocor", "paip", "pipe", "trip", "aircond", "lift", "lif", "rosak", "broken", "repair", "fault", "triage"))
    wants_approvals = any(w in low for w in ("approval", "approve", "hitl", "pending", "kelulusan"))
    wants_unit = unit_code is not None or context_unit_id is not None

    if wants_unit:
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

    if wants_maint:
        cards.append(tools.tool_triage_maintenance(safe_q, unit_code=unit_code, unit_id=context_unit_id if unit_code is None else None))
        tools_called.append("triage_maintenance")

    if wants_approvals:
        cards.append(tools.tool_approval_gate_summary())
        tools_called.append("approval_gate_summary")
        hitl_triggered = True

    intent = (
        "deposit_refund" if wants_deposit and wants_unit else
        "draft_notice" if wants_notice else
        "maintenance_triage" if wants_maint else
        "approvals" if wants_approvals else
        "unit_360" if cards else
        "sop_rag"
    )
    return cards, tools_called, hitl_triggered, intent


def handle_chat(
    *,
    question: str,
    actor: dict,
    conversation_id: int | None = None,
    context_unit_id: int | None = None,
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
    lang = "ms" if rag_service.is_malay(eff_q) else "en"

    cards, tools_called, hitl_triggered, intent = _run_copilot_tools(eff_q, lang, unit_code, context_unit_id)

    rag_res = rag_service.search(eff_q, actor)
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
        answer = _synthesize_answer(eff_q, lang, cards, sources, llm_hist=llm_hist)
        if not cards and sources and not rag_res.get("cache_hit"):
            rag_service.save_search_cache(rag_res["cache_key"], rag_res["scope_hash"], answer, sources)

    answer = guardrails.check_output_no_leaks(answer)
    latency_ms = int((time.perf_counter() - t0) * 1000)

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
            stats_json=json.dumps({"latency_ms": latency_ms, "cache_hit": rag_res.get("cache_hit", False), "abstained": abstained, "rag_engine": rag_engine}),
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
        "lang": lang,
        "tools_called": tools_called,
        "latency_ms": latency_ms,
    }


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

    lines: list[str] = []
    for c in cards:
        ctype = c.get("type")
        if ctype == "DepositRefundCard":
            if lang == "ms":
                lines.append(
                    f"Unit **{c['unit_code']}** ({c['lease_no']}): Deposit dipegang RM {c['total_held_rm']:,.2f}, tunggakan RM {c['arrears_deduction_rm']:,.2f}, anggaran pulangan bersih **RM {c['net_refund_rm']:,.2f}**."
                )
            else:
                lines.append(
                    f"Unit **{c['unit_code']}** ({c['lease_no']}): Deposits held RM {c['total_held_rm']:,.2f}, arrears deduction RM {c['arrears_deduction_rm']:,.2f}, net refund **RM {c['net_refund_rm']:,.2f}**."
                )
        elif ctype == "SlaStatusCard":
            if lang == "ms":
                lines.append(
                    f"Triage Penyelenggaraan: Kategori **{c['category']}**, tahap **{c['severity'].upper()} ({c['sla_hours']} jam SLA)**, vendor disyorkan **{c['suggested_vendor']}**."
                )
            else:
                lines.append(
                    f"Maintenance Triage: **{c['category']}** classified as **{c['severity'].upper()} ({c['sla_hours']}h SLA)**, responsibility **{c['responsibility']}**, suggested vendor **{c['suggested_vendor']}**."
                )
        elif ctype == "Unit360Card" and not any(x.get("type") == "DepositRefundCard" for x in cards):
            lines.append(
                f"Unit **{c['property_code']} · {c['unit_code']}** ({c['occupancy_status']}): Rent RM {float(c['monthly_rent_rm']):,.2f}/mo, deposits RM {c['deposits_held_rm']:,.2f}, arrears RM {c['unpaid_arrears_rm']:,.2f}."
            )
        elif ctype == "ApprovalGateCard":
            lines.append(f"HITL Approval Inbox currently has **{c['pending_count']}** pending request(s) awaiting review.")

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
