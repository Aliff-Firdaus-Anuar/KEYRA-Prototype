"""Live Task Hub with inline shortcut parsing, overdue telemetry, and generic .ics calendar export."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

from db.connection import session
from repositories import audit_repo, tasks_repo
from services import event_bus, security
from services.errors import AppError

VALID_STATUSES = frozenset({"backlog", "todo", "in_progress", "review", "done"})
VALID_PRIORITIES = frozenset({"high", "normal", "low"})


def parse_shortcuts(raw_title: str) -> dict:
    """Extract #category, !priority, @due, and unit:CODE tokens from natural quick-add input."""
    text = " ".join((raw_title or "").split())
    category: str | None = None
    priority: str | None = None
    due_date: str | None = None
    unit_code: str | None = None

    def _consume_cat(m: re.Match[str]) -> str:
        nonlocal category
        category = m.group(1).lower()
        return ""

    def _consume_prio(m: re.Match[str]) -> str:
        nonlocal priority
        val = m.group(1).lower()
        if val in VALID_PRIORITIES:
            priority = val
        return ""

    def _consume_due(m: re.Match[str]) -> str:
        nonlocal due_date
        val = m.group(1).lower()
        today = date.today()
        if val == "today":
            due_date = today.isoformat()
        elif val == "tomorrow":
            due_date = (today + timedelta(days=1)).isoformat()
        elif val == "nextweek":
            due_date = (today + timedelta(days=7)).isoformat()
        elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", val):
            due_date = val
        return ""

    def _consume_unit(m: re.Match[str]) -> str:
        nonlocal unit_code
        unit_code = m.group(1).upper()
        return ""

    text = re.sub(r"#([A-Za-z0-9_-]{2,30})", _consume_cat, text)
    text = re.sub(r"!([A-Za-z]{3,10})", _consume_prio, text)
    text = re.sub(r"@([A-Za-z0-9_-]{3,12})", _consume_due, text)
    text = re.sub(r"\bunit:([A-Za-z0-9-]{2,24})", _consume_unit, text, flags=re.IGNORECASE)

    return {
        "title": " ".join(text.split()),
        "category": category,
        "priority": priority,
        "due_date": due_date,
        "unit_code": unit_code,
    }


def _enrich_task(t: dict, today_iso: str) -> dict:
    due = (t.get("due_date") or "").strip()
    days_remaining: int | None = None
    if due:
        try:
            due_d = date.fromisoformat(due[:10])
            today_d = date.fromisoformat(today_iso)
            days_remaining = (due_d - today_d).days
        except ValueError:
            days_remaining = None
    is_overdue = bool(days_remaining is not None and days_remaining < 0 and t.get("status") != "done")
    has_meeting = bool((t.get("meeting_at") or "").strip())
    out = {**t, "is_overdue": is_overdue, "has_meeting": has_meeting, "days_remaining": days_remaining}
    out["calendar_state"] = out.pop("outlook_sync_state", "local")
    return out


def list_tasks_with_reminders(*, status: str | None = None, category: str | None = None) -> dict:
    if status and status not in VALID_STATUSES:
        raise AppError(422, "Invalid status filter.", "INVALID_STATUS")
    today_iso = date.today().isoformat()
    raw_tasks = tasks_repo.list_tasks(status=status, category=category)
    tasks = [_enrich_task(t, today_iso) for t in raw_tasks]
    overdue_count = sum(1 for t in tasks if t["is_overdue"])
    meetings_count = sum(1 for t in tasks if t["has_meeting"] and t["status"] != "done")
    return {
        "tasks": tasks,
        "summary": {
            "total": len(tasks),
            "overdue_count": overdue_count,
            "upcoming_meetings_count": meetings_count,
        },
    }


def create_task(payload: dict, actor: dict, ip: str = "") -> dict:
    parsed = parse_shortcuts(payload.get("title", ""))
    clean_title = security.sanitize_cell(parsed["title"]).strip()
    if len(clean_title) < 2:
        raise AppError(422, "Task title is required after shortcuts.", "INVALID_TITLE")

    cat = security.sanitize_cell(parsed["category"] or payload.get("category") or "operations").strip().lower()[:40]
    prio = (parsed["priority"] or payload.get("priority") or "normal").strip().lower()
    if prio not in VALID_PRIORITIES:
        prio = "normal"
    st = (payload.get("status") or "todo").strip().lower()
    if st not in VALID_STATUSES:
        st = "todo"
    due = security.sanitize_cell(parsed["due_date"] or payload.get("due_date") or "").strip()[:20]
    unit = security.sanitize_cell(parsed["unit_code"] or payload.get("unit_code") or "").strip().upper()[:30]
    meeting_at = security.sanitize_cell(payload.get("meeting_at") or "").strip()[:30]
    meeting_link = security.sanitize_cell(payload.get("meeting_link") or "").strip()[:300]
    sync_state = "ics_ready" if (meeting_at or due) else "local"

    with session(write=True) as con:
        tid = tasks_repo.insert_task(
            con,
            title=clean_title,
            description=security.sanitize_cell(payload.get("description") or "").strip(),
            category=cat,
            priority=prio,
            status=st,
            due_date=due,
            assignee_id=actor["id"],
            created_by=actor["id"],
            unit_code=unit,
            meeting_at=meeting_at,
            meeting_link=meeting_link,
            calendar_state=sync_state,
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="task_created",
            resource_type="task",
            resource_id=tid,
            detail_redacted=f"cat={cat} prio={prio}",
            ip=ip,
        )
    task_out = _enrich_task(tasks_repo.get_task(tid), date.today().isoformat())
    event_bus.publish("task_created", {"task_id": tid})
    return {"task": task_out}


def update_task(task_id: int, payload: dict, actor: dict, ip: str = "") -> dict:
    existing = tasks_repo.get_task(task_id)
    if not existing:
        raise AppError(404, "Task not found.", "NOT_FOUND")
    clean: dict = {}
    if payload.get("status") is not None:
        st = str(payload["status"]).strip().lower()
        if st not in VALID_STATUSES:
            raise AppError(422, "Invalid task status.", "INVALID_STATUS")
        clean["status"] = st
    if payload.get("priority") is not None:
        pr = str(payload["priority"]).strip().lower()
        if pr not in VALID_PRIORITIES:
            raise AppError(422, "Invalid priority.", "INVALID_PRIORITY")
        clean["priority"] = pr
    for field in ("title", "description", "due_date", "meeting_at", "meeting_link"):
        if payload.get(field) is not None:
            clean[field] = security.sanitize_cell(str(payload[field])).strip()
    if clean.get("due_date"):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", clean["due_date"]):
            raise AppError(422, "Due date must follow YYYY-MM-DD format.", "INVALID_DUE_DATE")
    if clean.get("meeting_at") or clean.get("due_date"):
        clean["calendar_state"] = "ics_ready"

    with session(write=True) as con:
        tasks_repo.update_task(con, task_id, clean)
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="task_updated",
            resource_type="task",
            resource_id=task_id,
            detail_redacted=",".join(sorted(clean.keys())),
            ip=ip,
        )
    event_bus.publish("task_updated", {"task_id": task_id, "fields": sorted(clean.keys())})
    return {"task": _enrich_task(tasks_repo.get_task(task_id), date.today().isoformat())}


def delete_task(task_id: int, actor: dict, ip: str = "") -> None:
    existing = tasks_repo.get_task(task_id)
    if not existing:
        raise AppError(404, "Task not found.", "NOT_FOUND")
    is_manager = actor.get("role") in ("super_admin", "pmo_manager")
    is_owner = actor.get("id") in (existing.get("created_by"), existing.get("assignee_id"))
    if not (is_manager or is_owner):
        raise AppError(403, "Forbidden: you can only delete your own tasks.", "FORBIDDEN")

    with session(write=True) as con:
        tasks_repo.delete_task(con, task_id)
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="task_deleted",
            resource_type="task",
            resource_id=task_id,
            ip=ip,
        )
    event_bus.publish("task_deleted", {"task_id": task_id})


def _format_ics_dt(raw: str) -> tuple[str, str]:
    cleaned = (raw or "").strip()
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(cleaned, fmt)
            end = dt + timedelta(hours=1)
            return dt.strftime("%Y%m%dT%H%M%SZ"), end.strftime("%Y%m%dT%H%M%SZ")
        except ValueError:
            continue
    dt = datetime.now(timezone.utc).replace(minute=0, second=0)
    end = dt + timedelta(hours=1)
    return dt.strftime("%Y%m%dT%H%M%SZ"), end.strftime("%Y%m%dT%H%M%SZ")


def build_task_ics(task_id: int) -> tuple[bytes, str]:
    t = tasks_repo.get_task(task_id)
    if not t:
        raise AppError(404, "Task not found.", "NOT_FOUND")
    dt_start, dt_end = _format_ics_dt(t.get("meeting_at") or t.get("due_date") or "")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    loc = t.get("meeting_link") or f"Glenmarie Operations ({t.get('unit_code') or 'HQ'})"
    desc = f"KEYRA V3 Task #{t['id']} | Category: {t['category']} | Priority: {t['priority']}"
    if t.get("description"):
        desc += f" | {t['description']}"
    ics_lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Glenmarie Properties//KEYRA V3 Task Hub//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:keyra-task-{t['id']}@glenmarieproperties.com",
        f"DTSTAMP:{stamp}",
        f"DTSTART:{dt_start}",
        f"DTEND:{dt_end}",
        f"SUMMARY:{t['title'].replace(',', ' ')}",
        f"LOCATION:{loc.replace(',', ' ')}",
        f"DESCRIPTION:{desc.replace(',', ' ')}",
        "END:VEVENT",
        "END:VCALENDAR",
        "",
    ]
    return "\r\n".join(ics_lines).encode("utf-8"), f"keyra_task_{t['id']}.ics"
