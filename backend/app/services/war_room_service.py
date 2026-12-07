"""6-Agent AI Engineering & Security War Room with Human-in-the-Loop Approval Gate."""
from __future__ import annotations

from db.connection import session
from repositories import audit_repo, war_room_repo
from services import diagnostics_service, event_bus, security, system_ops_service, telegram_service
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


def get_live_diagnostics() -> dict:
    """Return real read-only engineering & security probe results for the 6 specialists."""
    return diagnostics_service.run_full_diagnostics()


def _probe_by_role(diag: dict, role_key: str) -> dict | None:
    for probe in diag.get("probes", []):
        if probe.get("specialist_role") == role_key:
            return probe
    return None


def _synthesize_agent_views(prompt: str, overview: dict, diag: dict) -> list[tuple[str, str, str, str]]:
    stance_map = {
        "solution_architect": "proposal",
        "senior_developer": "proposal",
        "ai_engineer": "proposal",
        "qa_tester": "check",
        "debugger": "check",
        "cybersecurity_auditor": "gate",
    }
    views: list[tuple[str, str, str, str]] = []
    for role_key, display_name, _ in _SPECIALISTS:
        probe = _probe_by_role(diag, role_key)
        if probe:
            evidence = " ".join(probe.get("findings", [])[:2])
            body = (
                f"[{probe['status'].upper()} · {probe['headline']}] "
                f"Mission '{prompt[:72]}': {evidence}"
            )
        else:
            body = f"Evaluated '{prompt[:72]}' across {overview['skills_count']} active skills."
        views.append((role_key, display_name, stance_map[role_key], body))
    return views


def run_mission(title: str, prompt: str, actor: dict, ip: str = "") -> dict:
    clean_title = security.sanitize_cell(title).strip()
    clean_prompt = security.sanitize_cell(prompt).strip()
    if len(clean_title) < 3 or len(clean_prompt) < 5:
        raise AppError(422, "Mission title and prompt are required.", "INVALID_MISSION")

    overview = system_ops_service.get_system_ops_overview()
    diag = diagnostics_service.run_full_diagnostics()
    views = _synthesize_agent_views(clean_prompt, overview, diag)
    counts = diag["summary_counts"]

    summary = (
        f"Live 6-specialist consensus (Overall: {diag['overall'].upper()} — "
        f"{counts['pass']} pass, {counts['warn']} warn, {counts['fail']} fail; "
        f"Vault: {overview['rag_stats']['documents_total']} docs). Awaiting Admin/PMO approval."
    )
    if overview["ollama"]["online"]:
        llm_note = ollama_client.chat(
            [
                {"role": "system", "content": "Summarize an engineering & security review plan in 2 concise sentences."},
                {"role": "user", "content": f"Task: {clean_title}. Scope: {clean_prompt}. Diagnostics: {summary}"},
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
            detail_redacted=f"title={clean_title[:80]} diag={diag['overall']}",
            ip=ip,
        )

    event_bus.publish("war_room_updated", {"mission_id": mission_id, "status": "awaiting_approval"})
    telegram_service.notify_admins(
        "war_room_mission",
        "info",
        f"New War Room mission #{mission_id}: {clean_title} (diag={diag['overall']}, awaiting approval).",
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

    event_bus.publish("war_room_updated", {"mission_id": mission_id, "status": decision})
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
