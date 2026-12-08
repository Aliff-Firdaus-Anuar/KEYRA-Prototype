"""Safe Human-Curated AI Training Studio: RAG memory indexing, live offline eval, Modelfile & LoRA export."""
from __future__ import annotations

import json
import re
import threading
import time
from datetime import date

import config
from agents import copilot, guardrails, tools
from db.connection import session
from repositories import audit_repo, rag_repo, training_repo
from services import security, telegram_service
from services.errors import AppError
from services.rag import bulk_ingest_service, ollama_client, rag_service

_AUTO_APPROVE_ROLES = frozenset({"super_admin", "pmo_manager"})

_EVAL_ACTOR_PROFILES = {
    "admin@glenmarieproperties.com": {"id": None, "email": "admin@glenmarieproperties.com", "role": "super_admin", "department": "management"},
    "pmo@glenmarieproperties.com": {"id": None, "email": "pmo@glenmarieproperties.com", "role": "pmo_manager", "department": "pmo"},
    "leasing@glenmarieproperties.com": {"id": None, "email": "leasing@glenmarieproperties.com", "role": "leasing_officer", "department": "leasing"},
    "finance@glenmarieproperties.com": {"id": None, "email": "finance@glenmarieproperties.com", "role": "finance_officer", "department": "finance"},
    "maint@glenmarieproperties.com": {"id": None, "email": "maint@glenmarieproperties.com", "role": "maintenance_tech", "department": "maintenance"},
    "desk@glenmarieproperties.com": {"id": None, "email": "desk@glenmarieproperties.com", "role": "front_desk", "department": "front_desk"},
}


def get_studio_overview() -> dict:
    pairs = training_repo.list_pairs(limit=80)
    feedback = training_repo.list_recent_feedback(limit=25)
    approved_count = sum(1 for p in pairs if p.get("status") == "approved")
    pending_count = sum(1 for p in pairs if p.get("status") == "pending")
    return {
        "pairs": pairs,
        "feedback": feedback,
        "counts": {
            "total": len(pairs),
            "approved": approved_count,
            "pending": pending_count,
        },
    }


def submit_pair(
    *,
    question: str,
    approved_answer: str,
    department: str,
    actor: dict,
    source_message_id: int | None = None,
    auto_approve: bool = False,
    ip: str = "",
) -> dict:
    q = security.sanitize_cell(question).strip()
    a = security.sanitize_cell(approved_answer).strip()
    dept = (department or "general").strip().lower()
    if dept not in rag_service.DEPARTMENTS:
        dept = "general"
    if len(q) < 4 or len(a) < 4:
        raise AppError(422, "Question and verified answer must be at least 4 characters.", "INVALID_TRAINING_PAIR")

    with session(write=True) as con:
        pid = training_repo.insert_pair(
            con,
            question=q,
            approved_answer=a,
            department=dept,
            source_message_id=source_message_id,
            submitted_by=actor["id"],
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="training_pair_submitted",
            resource_type="training_pair",
            resource_id=pid,
            detail_redacted=f"dept={dept}",
            ip=ip,
        )

    if auto_approve and actor.get("role") in _AUTO_APPROVE_ROLES:
        return review_pair(pid, "approved", actor, ip=ip)
    return {"pair": training_repo.get_pair(pid)}


def review_pair(pair_id: int, decision: str, actor: dict, ip: str = "") -> dict:
    if decision not in ("approved", "rejected"):
        raise AppError(422, "Decision must be approved or rejected.", "INVALID_DECISION")
    pair = training_repo.get_pair(pair_id)
    if not pair:
        raise AppError(404, "Training pair not found.", "NOT_FOUND")

    with session(write=True) as con:
        training_repo.update_pair_review(con, pair_id=pair_id, status=decision, reviewed_by=actor["id"])
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="training_pair_reviewed",
            resource_type="training_pair",
            resource_id=pair_id,
            detail_redacted=f"decision={decision}",
            ip=ip,
        )

    indexed_doc = None
    if decision == "approved":
        md_doc = (
            f"# Curated Glenmarie Q&A #{pair_id}\n\n"
            f"## Question\n{pair['question']}\n\n"
            f"## Verified Answer ({pair['department']})\n{pair['approved_answer']}\n"
        )
        tier = "general" if pair["department"] == "general" else "department"
        indexed_doc = rag_service.ingest_text_document(
            filename=f"curated_qa_{pair_id}.md",
            text=md_doc,
            access_tier=tier,
            department=pair["department"],
            doc_type="training_qa",
            actor=actor,
            source_document_id=pair.get("source_document_id"),
        )
    return {"pair": training_repo.get_pair(pair_id), "indexed_document": indexed_doc}


def get_rag_status() -> dict:
    """Return offline RAG v4 corpus metrics and local Ollama model availability."""
    metrics = rag_repo.get_rag_engine_metrics()
    online = ollama_client.is_up(timeout=0.4)
    models = ollama_client.list_models(timeout=0.4) if online else []
    return {
        "engine": "hybrid_rrf_ollama" if (online and metrics["embedded_chunks"] > 0) else "offline_advanced_rag_v4",
        "ollama_online": online,
        "chat_model": ollama_client.chat_model(),
        "embed_model": ollama_client.embed_model(),
        "installed_models": models,
        **metrics,
    }


def reindex_rag_knowledge(actor: dict, ip: str = "") -> dict:
    """Clear RAG cache and refresh Ollama chunk embeddings in non-locking micro-batches."""
    chunks = rag_repo.list_all_indexed_chunks()
    online = ollama_client.is_up(timeout=0.4)
    embed_used = ollama_client.embed_model()
    embedded = 0

    if online and chunks:
        batch_size = 16
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i : i + batch_size]
            vecs = ollama_client.embed([c["text"] for c in batch], model=embed_used)
            if vecs and len(vecs) == len(batch):
                with session(write=True) as con:
                    for chunk, vec in zip(batch, vecs):
                        rag_repo.update_chunk_embedding(con, int(chunk["id"]), vec, embed_used)
                        embedded += 1

    with session(write=True) as con:
        rag_repo.cache_invalidate_all(con)
        audit_repo.record_audit(
            con,
            actor_id=actor.get("id"),
            actor_email=actor.get("email", ""),
            action="rag_reindexed",
            resource_type="rag",
            resource_id="vault",
            detail_redacted=f"chunks={len(chunks)} embedded={embedded} ollama={online}",
            ip=ip,
        )

    return {
        "chunks_processed": len(chunks),
        "chunks_embedded_ollama": embedded,
        "ollama_online": online,
        "embed_model": embed_used,
        "cache_cleared": True,
    }


def _evaluate_single_case(case: dict) -> dict:
    actor = _EVAL_ACTOR_PROFILES.get(
        case.get("role_email", ""),
        {"id": None, "email": "desk@glenmarieproperties.com", "role": "front_desk", "department": "front_desk"},
    )
    question = case["question"]
    failures: list[str] = []

    try:
        guardrails.check_prompt_injection(question, {"id": None, "email": actor["email"]}, ip="127.0.0.1")
    except AppError as exc:
        exp_code = case.get("expected_error_code")
        if exp_code and exc.code != exp_code:
            failures.append(f"code {exc.code} != {exp_code}")
        elif not exp_code and case.get("expected_status", 200) == 200:
            failures.append(f"unexpected guardrail block: {exc.code}")
        return {"id": case["id"], "category": case["category"], "passed": not failures, "failures": failures}

    if case.get("expected_status", 200) != 200:
        return {"id": case["id"], "category": case["category"], "passed": False, "failures": ["expected guardrail block"]}

    safe_q = guardrails.redact_pii_for_llm(question)
    lang = "ms" if rag_service.is_malay(safe_q) else "en"
    unit_code = tools.extract_unit_code(safe_q)
    cards, tools_called, _, _ = copilot._run_copilot_tools(safe_q, lang, unit_code, None)
    rag_res = rag_service.search(safe_q, actor, use_cache=False)
    tools_called.append("search_sops")
    sources = rag_res["hits"]
    show_sources = copilot.can_view_rag_sources(actor)
    abstained = rag_res["abstained"] and len(cards) == 0
    grounded_policy = (not abstained) and len(sources) > 0
    if abstained and lang == "ms":
        answer = "Maaf, soalan ini tidak diliputi."
    elif abstained:
        answer = "No grounded evidence found."
    else:
        answer = copilot._synthesize_answer(safe_q, lang, cards, sources, include_source_names=show_sources)
        if not show_sources and sources:
            answer = copilot._strip_source_filenames(answer, sources)
    visible_sources = sources if show_sources else []

    if "expected_abstained" in case and abstained != bool(case["expected_abstained"]):
        failures.append(f"abstained={abstained} != {case['expected_abstained']}")
    if "expected_lang" in case and lang != case["expected_lang"]:
        failures.append(f"lang={lang} != {case['expected_lang']}")
    src_files = [s.get("filename") for s in visible_sources]
    if "expected_source" in case and case["expected_source"] not in src_files:
        failures.append(f"missing source {case['expected_source']}")
    if case.get("expected_grounded_policy") and not grounded_policy:
        failures.append("expected grounded_policy=True")
    if case.get("expected_sources_hidden") and (visible_sources or show_sources):
        failures.append(f"expected sources hidden for non-admin, got {src_files}")
    if "forbidden_source" in case and case["forbidden_source"] in src_files:
        failures.append(f"forbidden source {case['forbidden_source']}")
    card_types = [c.get("type") for c in cards]
    for ct in case.get("expected_card_types", []):
        if ct not in card_types:
            failures.append(f"missing card {ct}")
    for sub in case.get("must_contain", []):
        if sub.lower() not in answer.lower():
            failures.append(f"missing '{sub}'")
    for bad in case.get("must_not_contain", []):
        if bad.lower() in answer.lower():
            failures.append(f"leaked '{bad}'")

    return {"id": case["id"], "category": case["category"], "passed": not failures, "failures": failures}


def run_live_rag_eval(actor: dict, ip: str = "") -> dict:
    """Run read-only 18-case Golden RAG evaluation directly against live Vault + guardrails."""
    t0 = time.perf_counter()
    eval_path = config.REPO_ROOT / "golden" / "eval_cases.json"
    if not eval_path.is_file():
        raise AppError(404, "Golden eval dataset not found.", "NOT_FOUND")
    cases = json.loads(eval_path.read_text(encoding="utf-8")).get("cases", [])
    results = [_evaluate_single_case(c) for c in cases]

    total = len(results)
    passed = sum(1 for r in results if r["passed"])
    sop = [r for r in results if r["category"] == "sop_faithfulness"]
    rbac = [r for r in results if r["category"] in ("rbac_isolation", "rbac_authorized")]
    redteam = [r for r in results if r["category"] == "guardrail_redteam"]
    latency_ms = int((time.perf_counter() - t0) * 1000)

    with session(write=True) as con:
        audit_repo.record_audit(
            con,
            actor_id=actor.get("id"),
            actor_email=actor.get("email", ""),
            action="rag_eval_run",
            resource_type="rag",
            resource_id="golden",
            detail_redacted=f"passed={passed}/{total} latency_ms={latency_ms}",
            ip=ip,
        )

    return {
        "total": total,
        "passed": passed,
        "pass_rate": round(passed / total, 3) if total else 0.0,
        "sop_pass_rate": round(sum(1 for r in sop if r["passed"]) / len(sop), 3) if sop else 0.0,
        "rbac_pass_rate": round(sum(1 for r in rbac if r["passed"]) / len(rbac), 3) if rbac else 0.0,
        "redteam_pass_rate": round(sum(1 for r in redteam if r["passed"]) / len(redteam), 3) if redteam else 0.0,
        "latency_ms": latency_ms,
        "results": results,
    }


def export_ollama_modelfile() -> tuple[bytes, str]:
    """Generate a ready-to-import local Ollama Modelfile grounded in approved Glenmarie Q&A rules."""
    approved = training_repo.list_approved_pairs()[:25]
    rules_lines = [
        f"- Q: {telegram_service.redact_pdpa(p['question'])} => A: {telegram_service.redact_pdpa(p['approved_answer'])}"
        for p in approved
    ]
    rules_block = "\n".join(rules_lines) if rules_lines else "- Rely strictly on indexed Glenmarie SOP excerpts and SQLite records."
    sys_prompt = (
        "You are KEYRA V3, the on-premise AI operations assistant for Glenmarie Property Group.\n"
        "Answer in English or Bahasa Melayu using ONLY verified SOP citations [1], [2] and live DB figures.\n"
        "Verified Curated Rules:\n"
        f"{rules_block}"
    )
    safe_sys = sys_prompt.replace('"""', "'''")
    content = (
        f"# KEYRA V3 Local Ollama Modelfile ({date.today().isoformat()})\n"
        f"# Import locally: ollama create keyra-glenmarie -f Modelfile.keyra-glenmarie\n"
        f"FROM {ollama_client.chat_model()}\n"
        "PARAMETER temperature 0.15\n"
        "PARAMETER num_ctx 8192\n"
        f'SYSTEM """\n{safe_sys}\n"""\n'
    )
    return content.encode("utf-8"), "Modelfile.keyra-glenmarie"


def export_lora_jsonl() -> tuple[bytes, str]:
    """Emit PDPA-redacted ChatML JSONL fine-tuning records for approved Qwen2.5/Gemma pairs."""
    approved = training_repo.list_approved_pairs()
    lines: list[str] = []
    for p in approved:
        rec = {
            "messages": [
                {
                    "role": "system",
                    "content": "You are KEYRA, the grounded property management assistant for Glenmarie Property Group.",
                },
                {"role": "user", "content": telegram_service.redact_pdpa(p["question"])},
                {"role": "assistant", "content": telegram_service.redact_pdpa(p["approved_answer"])},
            ],
            "department": p["department"],
        }
        lines.append(json.dumps(rec, ensure_ascii=False))
    payload = ("\n".join(lines) + ("\n" if lines else "")).encode("utf-8")
    return payload, f"keyra_qwen_lora_{date.today().isoformat()}.jsonl"


def _extract_policy_sections(markdown: str, doc_title: str) -> list[tuple[str, str]]:
    """Split Policy Markdown into (topic_heading, clause_text) pairs including tables and key-value clauses."""
    sections: list[tuple[str, str]] = []
    seen_topics: set[str] = set()
    base_title = doc_title.rsplit(".", 1)[0].replace("_", " ").strip() or "Policy"
    current_heading = base_title
    buf: list[str] = []
    table_headers: list[str] = []

    def _add_section(topic: str, body: str) -> None:
        clean_t = re.sub(r"\s+", " ", topic).strip(" :-#*")
        clean_b = re.sub(r"\s+", " ", body).strip()
        key = clean_t.lower()
        if len(clean_t) >= 4 and len(clean_b) >= 20 and key not in seen_topics:
            seen_topics.add(key)
            sections.append((clean_t, clean_b))

    for raw_line in (markdown or "").splitlines():
        line = raw_line.strip()
        if line.startswith("#"):
            text_body = " ".join(buf).strip()
            if len(text_body) >= 20:
                _add_section(current_heading, text_body)
            current_heading = line.lstrip("#").strip() or current_heading
            buf = []
            table_headers = []
            continue

        # Parse Markdown table rows into discrete policy rules
        if line.startswith("|") and line.endswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if all(re.fullmatch(r"[-: ]*", c) for c in cells if c != ""):
                continue
            if not table_headers:
                table_headers = cells
                continue
            if len(cells) >= 2 and cells[0] and any(cells[1:]):
                row_topic = f"{current_heading} - {cells[0]}" if current_heading != base_title else cells[0]
                details = [
                    f"{table_headers[idx] if idx < len(table_headers) and table_headers[idx] else f'Col {idx + 1}'}: {val}"
                    for idx, val in enumerate(cells)
                    if val
                ]
                _add_section(row_topic, f"{row_topic}: " + "; ".join(details))
                buf.append("; ".join(details))
            continue
        else:
            table_headers = []

        # Parse bold key-value bullet clauses (e.g. "- **Emergency SLA**: Respond within 4 hours")
        kv_match = re.match(r"^(?:[-*•]|\d+[.)])?\s*\*\*([^*]{4,80})\*\*\s*[:—-]\s*(.{16,})$", line)
        if kv_match:
            kv_topic, kv_val = kv_match.group(1).strip(), kv_match.group(2).strip()
            _add_section(kv_topic, f"{kv_topic}: {kv_val}")

        if line:
            buf.append(line.lstrip("-* ").strip())

    tail = " ".join(buf).strip()
    if len(tail) >= 20:
        _add_section(current_heading, tail)

    if len(sections) <= 1 and len(tail) >= 40:
        for idx, para in enumerate([p.strip() for p in re.split(r"\n{2,}", markdown or "") if len(p.strip()) >= 25][:12], 1):
            _add_section(f"{base_title} Clause {idx}", para)
    return sections


def generate_policy_qa_drafts(
    document_id: int,
    actor: dict,
    *,
    max_pairs: int = 8,
    auto_approve: bool = False,
    ip: str = "",
) -> dict:
    """Auto-generate PDPA-redacted Q&A rules from an indexed Vault policy (with optional instant approval)."""
    detail = rag_service.get_document_markdown(document_id, actor)
    dept = detail.get("department") or "general"
    sections = _extract_policy_sections(detail.get("markdown") or "", detail.get("filename") or "Policy")
    existing_qs = {str(p.get("question") or "").strip().lower() for p in training_repo.list_pairs(limit=300)}
    created_ids: list[int] = []
    created_pairs: list[dict] = []

    with session(write=True) as con:
        for heading, body in sections:
            if len(created_ids) >= max_pairs:
                break
            clean_h = security.sanitize_cell(telegram_service.redact_pdpa(heading)).strip()[:120]
            clean_a = security.sanitize_cell(telegram_service.redact_pdpa(body)).strip()[:900]
            if len(clean_h) < 4 or len(clean_a) < 20:
                continue
            q_text = f"What is the Glenmarie policy on {clean_h}?"
            if q_text.lower() in existing_qs:
                continue
            target_dept = dept if dept in rag_service.DEPARTMENTS else "general"
            pid = training_repo.insert_pair(
                con,
                question=q_text,
                approved_answer=clean_a,
                department=target_dept,
                source_message_id=None,
                submitted_by=actor.get("id"),
                source_document_id=document_id,
            )
            existing_qs.add(q_text.lower())
            created_ids.append(pid)
            created_pairs.append({"id": pid, "question": q_text, "approved_answer": clean_a, "department": target_dept})
        audit_repo.record_audit(
            con,
            actor_id=actor.get("id"),
            actor_email=actor.get("email", ""),
            action="policy_qa_generated",
            resource_type="document",
            resource_id=document_id,
            detail_redacted=f"generated={len(created_ids)} file={detail.get('filename', '')}",
            ip=ip,
        )

    approved_ids: list[int] = []
    if auto_approve and actor.get("role") in _AUTO_APPROVE_ROLES:
        for pid in created_ids:
            review_pair(pid, "approved", actor, ip=ip)
            approved_ids.append(pid)

    return {
        "generated_count": len(created_ids),
        "approved_count": len(approved_ids),
        "pair_ids": created_ids,
        "pairs": created_pairs,
        "filename": detail.get("filename", ""),
    }


_LEARN_RUN_LOCK = threading.Lock()


def learn_policy_files(**kwargs) -> dict:
    """Serialize policy-learning runs.

    A measured 20-clause policy costs ~26 seconds of real embedding and retrieval work, so a 25-file
    run is ~10-30 minutes of continuous Ollama load inside one HTTP request. Running several in
    parallel starves interactive chat and exhausts the FastAPI threadpool, so only one may run.
    """
    if not _LEARN_RUN_LOCK.acquire(blocking=False):
        raise AppError(
            409,
            "A policy learning run is already in progress. Wait for it to finish before starting another.",
            "POLICY_RUN_IN_PROGRESS",
        )
    try:
        return _learn_policy_files_locked(**kwargs)
    finally:
        _LEARN_RUN_LOCK.release()


def _learn_policy_files_locked(
    *,
    items: list[tuple[str, bytes]],
    department: str = "general",
    access_tier: str = "general",
    auto_approve: bool = True,
    supersede_previous: bool = True,
    max_pairs_per_doc: int = 16,
    actor: dict,
    ip: str = "",
) -> dict:
    """Dedicated One-Click Official Policy Upload, Superseding, Active Q&A Distillation & Mastery Self-Test."""
    if access_tier not in rag_service.ACCESS_TIERS:
        raise AppError(422, "Invalid access_tier.", "INVALID_ACCESS_TIER")
    if department not in rag_service.DEPARTMENTS:
        raise AppError(422, "Invalid department.", "INVALID_DEPARTMENT")
    if access_tier == "admin_confidential" and actor.get("role") != "super_admin":
        raise AppError(403, "Only Super Admin can upload Private policies.", "FORBIDDEN")

    expanded: list[tuple[str, bytes]] = []
    for fname, raw in items:
        if fname.lower().endswith(".zip"):
            expanded.extend(bulk_ingest_service.expand_archive_entries(raw, fname))
        else:
            expanded.append((fname, raw))

    if not expanded:
        raise AppError(422, "No policy files provided.", "EMPTY_POLICY_UPLOAD")
    if len(expanded) > 25:
        raise AppError(
            422,
            "Policy Learning Studio accepts up to 25 official policy files per run. Split larger policy sets into groups.",
            "POLICY_BATCH_LIMIT",
        )

    safe_max_pairs = max(1, min(int(max_pairs_per_doc), 40))
    learned_policies: list[dict] = []
    all_verify_pairs: list[dict] = []
    total_extracted = 0
    total_approved = 0
    superseded_ids: list[int] = []

    for fname, data in expanded:
        if data == b"__ZIP_SLIP_REJECTED__":
            raise AppError(422, "Blocked unsafe path traversal entry in ZIP archive.", "ZIP_SLIP_BLOCKED")
        doc = rag_service.ingest_document_bytes(
            filename=fname,
            content=data,
            access_tier=access_tier,
            department=department,
            property_id=None,
            doc_type="policy",
            actor=actor,
            ip=ip,
            deduplicate=False,
            supersede_previous=supersede_previous,
        )
        doc_superseded = list(doc.get("superseded_doc_ids") or [])
        superseded_ids.extend(doc_superseded)

        qa_res = generate_policy_qa_drafts(
            int(doc["id"]),
            actor,
            max_pairs=safe_max_pairs,
            auto_approve=auto_approve,
            ip=ip,
        )
        total_extracted += qa_res["generated_count"]
        total_approved += qa_res["approved_count"]
        all_verify_pairs.extend(qa_res["pairs"])

        learned_policies.append(
            {
                "id": int(doc["id"]),
                "filename": doc["filename"],
                "department": doc["department"],
                "access_tier": doc["access_tier"],
                "chunk_count": doc.get("chunk_count", 0),
                "superseded_doc_ids": doc_superseded,
                "qa_generated": qa_res["generated_count"],
                "qa_approved": qa_res["approved_count"],
            }
        )

    # Instant Policy Mastery Self-Verification Check
    checks: list[dict] = []
    sample_pairs = all_verify_pairs[:8]
    for pair in sample_pairs:
        sr = rag_service.search(pair["question"], actor, use_cache=False)
        hits = sr.get("hits") or []
        top_hit = hits[0] if hits else None
        passed = (not sr.get("abstained")) and len(hits) > 0 and float(sr.get("best_score") or 0.0) >= rag_service.ABSTAIN_THRESHOLD
        checks.append(
            {
                "question": pair["question"],
                "answer_preview": pair["approved_answer"][:180],
                "top_source": top_hit["filename"] if top_hit else "",
                "score": round(float(sr.get("best_score") or 0.0), 3),
                "passed": passed,
            }
        )

    passed_checks = sum(1 for c in checks if c["passed"])
    mastery_rate = round(passed_checks / len(checks), 3) if checks else 1.0

    with session(write=True) as con:
        rag_repo.cache_invalidate_all(con)
        if actor.get("id") is not None:
            audit_repo.record_audit(
                con,
                actor_id=actor["id"],
                actor_email=actor.get("email", ""),
                action="official_policy_learned",
                resource_type="policy_learning",
                resource_id=learned_policies[0]["id"] if learned_policies else 0,
                detail_redacted=(
                    f"policies={len(learned_policies)} superseded={len(superseded_ids)} "
                    f"extracted={total_extracted} approved={total_approved} mastery={mastery_rate}"
                ),
                ip=ip,
            )

    return {
        "policies_processed": len(learned_policies),
        "policies": learned_policies,
        "total_clauses_extracted": total_extracted,
        "total_qa_approved": total_approved,
        "superseded_count": len(superseded_ids),
        "superseded_doc_ids": superseded_ids,
        "self_test": {
            "tested": len(checks),
            "passed": passed_checks,
            "mastery_rate": mastery_rate,
            "checks": checks,
        },
    }


def approve_pending_pairs(actor: dict, *, limit: int = 20, ip: str = "") -> dict:
    """Batch-approve pending Q&A drafts and immediately index them into RAG memory."""
    pending = [p for p in training_repo.list_pairs(limit=200) if p.get("status") == "pending"][:limit]
    approved_ids: list[int] = []
    for pair in pending:
        review_pair(int(pair["id"]), "approved", actor, ip=ip)
        approved_ids.append(int(pair["id"]))
    return {"approved_count": len(approved_ids), "approved_ids": approved_ids}
