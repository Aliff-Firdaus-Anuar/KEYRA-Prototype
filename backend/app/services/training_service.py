"""Safe Human-Curated AI Training Studio: RAG memory indexing + ChatML LoRA JSONL export."""
from __future__ import annotations

import json
from datetime import date

from db.connection import session
from repositories import audit_repo, training_repo
from services import security, telegram_service
from services.errors import AppError
from services.rag import rag_service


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
        )
    return {"pair": training_repo.get_pair(pair_id), "indexed_document": indexed_doc}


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
