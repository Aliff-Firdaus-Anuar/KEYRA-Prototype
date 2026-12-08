"""24/7 Background Automation Engine: SLA/Lease Watchdog, Task Hub auto-triage & Outlook Sync heartbeat."""
from __future__ import annotations

import os
import threading
import time
from datetime import date, timedelta

import config
from db.connection import session
from repositories import audit_repo, rag_repo, tasks_repo
from services import event_bus, leasing_service, maintenance_service

_LOCK = threading.Lock()
_STOP = threading.Event()
_THREAD: threading.Thread | None = None
_STATE: dict = {
    "enabled": False,
    "interval_seconds": 900,
    "started_at": None,
    "last_run_at": None,
    "next_run_at": None,
    "last_summary": None,
    "last_error": None,
    "runs_total": 0,
}


def _create_auto_task_if_missing(
    existing_prefixes: set[str],
    *,
    prefix: str,
    title: str,
    description: str,
    category: str,
    priority: str,
    due_date: str,
    unit_code: str,
    actor_id: int | None,
) -> bool:
    if any(t.startswith(prefix) for t in existing_prefixes):
        return False
    sync_state = "ics_ready" if due_date else "local"
    with session(write=True) as con:
        tasks_repo.insert_task(
            con,
            title=title[:140],
            description=description[:400],
            category=category,
            priority=priority,
            status="todo",
            due_date=due_date,
            assignee_id=actor_id,
            created_by=actor_id,
            unit_code=unit_code,
            meeting_at="",
            meeting_link="",
            outlook_sync_state=sync_state,
        )
    existing_prefixes.add(prefix)
    return True


def run_cycle(actor: dict | None = None, *, trigger: str = "scheduled", ip: str = "") -> dict:
    """Execute one idempotent SLA + Lease/Refund + Outlook Sync monitoring cycle."""
    today = date.today()
    today_iso = today.isoformat()
    actor_id = int(actor["id"]) if actor and actor.get("id") is not None else None
    actor_email = str(actor.get("email") or "system_automation@glenmarieproperties.com") if actor else "system_automation@glenmarieproperties.com"

    open_tasks = tasks_repo.list_tasks()
    open_titles = {str(t.get("title") or "") for t in open_tasks if t.get("status") != "done"}
    overdue_tasks = sum(1 for t in open_tasks if t.get("due_date") and t["due_date"][:10] < today_iso and t.get("status") != "done")

    sla_created = 0
    for wo in maintenance_service.list_work_orders():
        if wo.get("status") in ("resolved", "closed"):
            continue
        if wo.get("sla_state") not in ("breached", "at_risk"):
            continue
        tno = str(wo.get("ticket_no") or wo["id"])
        prefix = f"[AUTO-SLA] {tno}"
        unit = str(wo.get("unit_code") or "")
        if _create_auto_task_if_missing(
            open_titles,
            prefix=prefix,
            title=f"{prefix} — {wo.get('title', 'Work Order SLA')}",
            description=f"Auto-escalated by 24/7 Watchdog ({wo.get('sla_state')} SLA, {wo.get('sla_remaining_minutes', 0)}m left).",
            category="maintenance",
            priority="high",
            due_date=today_iso,
            unit_code=unit,
            actor_id=actor_id,
        ):
            sla_created += 1

    lease_created = 0
    alerts = leasing_service.get_lifecycle_alerts()
    for rf in alerts.get("refunds_due_30d", []):
        days_rem = rf.get("days_remaining")
        if days_rem is not None and int(days_rem) > 7:
            continue
        lno = str(rf.get("lease_no") or rf.get("notice_id"))
        prefix = f"[AUTO-REFUND] {lno}"
        if _create_auto_task_if_missing(
            open_titles,
            prefix=prefix,
            title=f"{prefix} — {rf.get('unit_code', '')} 30-Day Refund Deadline",
            description=f"Deposit refund due {rf.get('refund_due_date', '')} ({days_rem}d remaining).",
            category="finance",
            priority="high",
            due_date=str(rf.get("refund_due_date") or today_iso)[:10],
            unit_code=str(rf.get("unit_code") or ""),
            actor_id=actor_id,
        ):
            lease_created += 1

    for exp in alerts.get("expiring_90d", []):
        if int(exp.get("days_to_expiry") or 999) > 45:
            continue
        lno = str(exp.get("lease_no") or exp.get("id"))
        prefix = f"[AUTO-LEASE] {lno}"
        if _create_auto_task_if_missing(
            open_titles,
            prefix=prefix,
            title=f"{prefix} — {exp.get('unit_code', '')} Renewal Outreach",
            description=f"Lease expires {exp.get('end_date', '')} ({exp.get('days_to_expiry')}d remaining).",
            category="leasing",
            priority="normal",
            due_date=(today + timedelta(days=3)).isoformat(),
            unit_code=str(exp.get("unit_code") or ""),
            actor_id=actor_id,
        ):
            lease_created += 1

    m365 = config.get_microsoft_sso_config()
    now = time.time()
    with session(write=True) as con:
        retention = rag_repo.run_conversation_retention(con, inactive_days=7, delete_after_days=14)
    summary = {
        "ran_at": now,
        "trigger": trigger,
        "sla_escalations_created": sla_created,
        "lease_tasks_created": lease_created,
        "overdue_tasks": overdue_tasks,
        "chats_archived": retention["archived_count"],
        "chats_deleted": retention["deleted_count"],
        "outlook_mode": m365.get("mode", "ics_and_domain_ready"),
        "outlook_configured": bool(m365.get("configured")),
    }
    with session(write=True) as con:
        audit_repo.record_audit(
            con,
            actor_id=actor_id,
            actor_email=actor_email,
            action="automation_cycle",
            resource_type="automation",
            resource_id="watchdog",
            detail_redacted=f"trigger={trigger} sla={sla_created} lease={lease_created} outlook={summary['outlook_mode']}",
            ip=ip,
        )
    with _LOCK:
        _STATE["last_run_at"] = now
        _STATE["next_run_at"] = now + _STATE["interval_seconds"] if _STATE["enabled"] else None
        _STATE["last_summary"] = summary
        _STATE["last_error"] = None
        _STATE["runs_total"] = int(_STATE.get("runs_total") or 0) + 1
    event_bus.publish("automation_cycle", summary)
    return summary


def _loop(interval_s: int) -> None:
    if _STOP.wait(timeout=8.0):
        return
    while not _STOP.is_set():
        try:
            if _STATE.get("enabled"):
                run_cycle(None, trigger="scheduled")
        except Exception as exc:
            with _LOCK:
                _STATE["last_error"] = str(exc)[:200]
        if _STOP.wait(timeout=float(interval_s)):
            break


def start_scheduler() -> None:
    global _THREAD
    if os.environ.get("KEYRA_AUTOMATION_SCHEDULER", "1").strip() == "0":
        return
    interval = max(60, int(os.environ.get("KEYRA_AUTOMATION_INTERVAL_SEC", "900") or 900))
    with _LOCK:
        if _THREAD is not None and _THREAD.is_alive():
            return
        _STOP.clear()
        now = time.time()
        _STATE["enabled"] = True
        _STATE["interval_seconds"] = interval
        _STATE["started_at"] = now
        _STATE["next_run_at"] = now + 8.0
        _THREAD = threading.Thread(target=_loop, args=(interval,), name="keyra-24x7-automation", daemon=True)
        _THREAD.start()


def stop_scheduler() -> None:
    global _THREAD
    _STOP.set()
    with _LOCK:
        _STATE["enabled"] = False
        _STATE["next_run_at"] = None
        t = _THREAD
        _THREAD = None
    if t is not None and t.is_alive():
        t.join(timeout=2.0)


def set_enabled(enabled: bool, actor: dict, ip: str = "") -> dict:
    with _LOCK:
        _STATE["enabled"] = bool(enabled)
        _STATE["next_run_at"] = (time.time() + _STATE["interval_seconds"]) if enabled else None
    with session(write=True) as con:
        audit_repo.record_audit(
            con,
            actor_id=actor.get("id"),
            actor_email=actor.get("email", ""),
            action="automation_toggled",
            resource_type="automation",
            resource_id="watchdog",
            detail_redacted=f"enabled={bool(enabled)}",
            ip=ip,
        )
    if enabled and (_THREAD is None or not _THREAD.is_alive()):
        start_scheduler()
    return get_status()


def get_status() -> dict:
    m365 = config.get_microsoft_sso_config()
    with _LOCK:
        return {
            **_STATE,
            "outlook_mode": m365.get("mode", "ics_and_domain_ready"),
            "outlook_configured": bool(m365.get("configured")),
        }
