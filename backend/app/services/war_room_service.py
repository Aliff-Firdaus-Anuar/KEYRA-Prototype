"""6-Agent AI Engineering & Security War Room with Human-in-the-Loop Approval Gate."""
from __future__ import annotations

from db.connection import session
from repositories import audit_repo, war_room_repo
from services import security, system_ops_service, telegram_service
from services.errors import AppError
from services.rag import ollama_client

_SPECIALISTS = (
    ("solution_architect", "Solution Architect", "architecture"),
    ("senior_developer", "Senior Developer", "implementation"),
    ("ai_engineer", "AI Engineer", "rag_llm"),
    ("qa_tester", "QA Tester", "verification"),
    ("debugger", "Debugger", "diagnostics"),
    ("cybersecurity_auditor", "Cybersecurity Auditor", "security"),
)


def _synthesize_agent_views(prompt: str, overview: dict) -> list[tuple[str, str, str, str]]:
    sec = overview["security_24h"]
    bkp = overview["backup_scheduler"]
    rag = overview["rag_stats"]
    ollama_state = "online" if overview["ollama"]["online"] else "deterministic_fallback"
    model_name = overview["ollama"]["chat_model"]

    views = [
        (
            "solution_architect",
            "Solution Architect",
            "proposal",
            f"Scoped mission '{prompt[:90]}': enforce routes -> services -> repositories -> db boundaries and schema migration safety without breaking existing endpoints.",
        ),
        (
            "senior_developer",
            "Senior Developer",
            "proposal",
            f"Target cohesive functions (<65 lines), shared UI tokens from tokens.css, and clean TypeScript interfaces across {overview['skills_count']} active skills.",
        ),
        (
            "ai_engineer",
            "AI Engineer",
            "proposal",
            f"Vault holds {rag['documents_total']} docs ({rag['chunks_total']} Markdown chunks). Local model '{model_name}' status: {ollama_state}; prioritize curated Q&A memory over unsupervised weights.",
        ),
        (
            "qa_tester",
            "QA Tester",
            "check",
            "Require pytest RBAC + edge-case assertions, tsc --noEmit, Vite production chunk check (<500 kB), and HTTP 200 verification before release.",
        ),
        (
            "debugger",
            "Debugger",
            "check",
            f"Checked recent runs ({len(overview['recent_agent_runs'])} traces) and backup scheduler ({bkp['total_snapshots']} snapshots). Confirm no background thread leaks or silent N+1 queries.",
        ),
        (
            "cybersecurity_auditor",
            "Cybersecurity Auditor",
            "gate",
            f"24h Threat Level: {sec['threat_level'].upper()} ({sec['failed_logins_24h']} failed logins, {sec['rbac_denials_24h']} RBAC denials). Mandate HITL approval, CSRF protection & PDPA redaction.",
        ),
    ]
    return views


def run_mission(title: str, prompt: str, actor: dict, ip: str = "") -> dict:
    clean_title = security.sanitize_cell(title).strip()
    clean_prompt = security.sanitize_cell(prompt).strip()
    if len(clean_title) < 3 or len(clean_prompt) < 5:
        raise AppError(422, "Mission title and prompt are required.", "INVALID_MISSION")

    overview = system_ops_service.get_system_ops_overview()
    views = _synthesize_agent_views(clean_prompt, overview)

    summary = (
        f"Consensus ready from 6 specialists (Threat: {overview['security_24h']['threat_level']}, "
        f"Vault: {overview['rag_stats']['documents_total']} docs). Awaiting Admin/PMO approval."
    )
    if overview["ollama"]["online"]:
        llm_note = ollama_client.chat(
            [
                {"role": "system", "content": "Summarize an engineering & security review plan in 2 concise sentences."},
                {"role": "user", "content": f"Task: {clean_title}. Scope: {clean_prompt}"},
            ],
            temperature=0.2,
        )
        if llm_note:
            summary = llm_note.strip()[:500]

    with session(write=True) as con:
        mission_id = war_room_repo.insert_mission(
            con,
            title=clean_title,
            prompt=clean_prompt,
            requested_by=actor["id"],
            status="awaiting_approval",
            decision_summary=summary,
        )
        for role_key, name, stance, body in views:
            war_room_repo.insert_message(
                con,
                mission_id=mission_id,
                agent_role=role_key,
                agent_name=name,
                stance=stance,
                content=body,
            )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="war_room_mission_created",
            resource_type="war_room",
            resource_id=mission_id,
            detail_redacted=f"title={clean_title[:80]}",
            ip=ip,
        )

    telegram_service.notify_admins(
        "war_room_mission",
        "info",
        f"New War Room mission #{mission_id}: {clean_title} (6 specialist reviews ready for approval).",
    )
    return get_mission_detail(mission_id)


def decide_mission(mission_id: int, decision: str, note: str, actor: dict, ip: str = "") -> dict:
    if decision not in ("approved", "rejected"):
        raise AppError(422, "Decision must be approved or rejected.", "INVALID_DECISION")
    mission = war_room_repo.get_mission(mission_id)
    if not mission:
        raise AppError(404, "War Room mission not found.", "NOT_FOUND")
    clean_note = security.sanitize_cell(note).strip() or f"Marked {decision} by {actor['name']}."

    with session(write=True) as con:
        war_room_repo.update_mission_decision(
            con,
            mission_id=mission_id,
            status=decision,
            decision_summary=clean_note,
            approved_by=actor["id"],
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="war_room_mission_decided",
            resource_type="war_room",
            resource_id=mission_id,
            detail_redacted=f"status={decision}",
            ip=ip,
        )

    telegram_service.notify_admins(
        "war_room_decision",
        "info" if decision == "approved" else "warn",
        f"War Room mission #{mission_id} ({mission['title']}) {decision.upper()} by {actor['email']}.",
    )
    return get_mission_detail(mission_id)


def list_missions() -> list[dict]:
    return war_room_repo.list_missions(limit=30)


def get_mission_detail(mission_id: int) -> dict:
    mission = war_room_repo.get_mission(mission_id)
    if not mission:
        raise AppError(404, "War Room mission not found.", "NOT_FOUND")
    messages = war_room_repo.list_messages(mission_id)
    return {"mission": mission, "messages": messages, "specialists": [s[1] for s in _SPECIALISTS]}
