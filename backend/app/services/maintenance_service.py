"""Maintenance work orders, Glenmarie SLA timer math, vendor directory, and recurring PM scheduler."""
from __future__ import annotations

import calendar
import json
import time
from datetime import date, datetime, timedelta

from db.connection import session
from repositories import audit_repo, maintenance_repo, portfolio_repo, users_repo
from services import security
from services.errors import AppError

TRADES = ("plumbing", "electrical", "lift", "aircond", "civil", "security", "cleaning", "fire_safety", "general")
SEVERITIES = ("emergency", "urgent", "normal")
RESPONSIBILITIES = ("landlord", "tenant", "common_area")
WO_STATUSES = ("open", "triaged", "awaiting_approval", "in_progress", "resolved", "closed")
FREQUENCIES = ("weekly", "monthly", "quarterly", "biannual", "annual")
VENDOR_APPROVAL_THRESHOLD_RM = 500.0


def compute_sla_due(created_ts: float, severity: str) -> tuple[int, float]:
    """Return (sla_hours, sla_due_timestamp). Normal skips Saturday & Sunday (3 working days)."""
    if severity == "emergency":
        return 4, created_ts + 4 * 3600.0
    if severity == "urgent":
        return 24, created_ts + 24 * 3600.0
    # Normal = 3 working days
    dt = datetime.fromtimestamp(created_ts)
    added = 0
    while added < 3:
        dt = dt + timedelta(days=1)
        if dt.weekday() < 5:
            added += 1
    return 72, dt.timestamp()


def enrich_work_order(wo: dict, now_ts: float | None = None) -> dict:
    now = now_ts if now_ts is not None else time.time()
    due = float(wo["sla_due_at"])
    sla_secs = float(wo["sla_hours"]) * 3600.0
    if wo["status"] in ("resolved", "closed"):
        res = wo.get("resolved_at")
        sla_state = "met" if (res is None or float(res) <= due) else "breached"
        remaining_min = 0
    else:
        diff = due - now
        remaining_min = int(diff // 60)
        if diff < 0:
            sla_state = "breached"
        elif diff <= sla_secs * 0.25:
            sla_state = "at_risk"
        else:
            sla_state = "on_track"
    return {**wo, "sla_state": sla_state, "sla_remaining_minutes": remaining_min}


def list_vendors(trade: str | None = None, approved_only: bool = False) -> list[dict]:
    if trade and trade not in TRADES:
        raise AppError(422, "Invalid vendor trade filter.", "INVALID_TRADE")
    return maintenance_repo.list_vendors(trade=trade, approved_only=approved_only)


def create_vendor(data: dict, actor: dict, ip: str = "") -> dict:
    comp = security.sanitize_cell(data.get("company_name", ""))
    trade = (data.get("trade") or "general").strip().lower()
    if not comp:
        raise AppError(422, "Company name is required.", "INVALID_NAME")
    if trade not in TRADES:
        raise AppError(422, "Invalid trade.", "INVALID_TRADE")
    fee = round(float(data.get("callout_fee_rm") or 0.0), 2)
    score = round(float(data.get("sla_score_pct") if data.get("sla_score_pct") is not None else 100.0), 1)
    if fee < 0 or score < 0 or score > 100:
        raise AppError(422, "Invalid fee or SLA score.", "INVALID_VALUE")

    with session(write=True) as con:
        vid = maintenance_repo.create_vendor(
            con,
            company_name=comp,
            trade=trade,
            contact_person=security.sanitize_cell(data.get("contact_person", "")),
            hotline_24h=security.sanitize_cell(data.get("hotline_24h", "")),
            email=security.sanitize_cell(data.get("email", "")),
            callout_fee_rm=fee,
            sla_score_pct=score,
            is_approved=1 if data.get("is_approved", True) else 0,
            notes=security.sanitize_cell(data.get("notes", "")),
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="vendor_created",
            resource_type="vendor",
            resource_id=vid,
            detail_redacted=f"trade={trade}",
            ip=ip,
        )
        return maintenance_repo.get_vendor(con, vid)


def update_vendor(vendor_id: int, data: dict, actor: dict, ip: str = "") -> dict:
    clean: dict = {}
    for k in ("company_name", "contact_person", "hotline_24h", "email", "notes"):
        if k in data and data[k] is not None:
            clean[k] = security.sanitize_cell(data[k])
    if "trade" in data and data["trade"] is not None:
        tr = str(data["trade"]).strip().lower()
        if tr not in TRADES:
            raise AppError(422, "Invalid trade.", "INVALID_TRADE")
        clean["trade"] = tr
    if "callout_fee_rm" in data and data["callout_fee_rm"] is not None:
        fee = round(float(data["callout_fee_rm"]), 2)
        if fee < 0:
            raise AppError(422, "callout_fee_rm cannot be negative.", "INVALID_AMOUNT")
        clean["callout_fee_rm"] = fee
    if "sla_score_pct" in data and data["sla_score_pct"] is not None:
        sc = round(float(data["sla_score_pct"]), 1)
        if sc < 0 or sc > 100:
            raise AppError(422, "sla_score_pct must be between 0 and 100.", "INVALID_VALUE")
        clean["sla_score_pct"] = sc
    if "is_approved" in data and data["is_approved"] is not None:
        clean["is_approved"] = 1 if data["is_approved"] else 0

    with session(write=True) as con:
        if not maintenance_repo.get_vendor(con, vendor_id):
            raise AppError(404, "Vendor not found.", "NOT_FOUND")
        maintenance_repo.update_vendor(con, vendor_id, clean)
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="vendor_updated",
            resource_type="vendor",
            resource_id=vendor_id,
            ip=ip,
        )
        return maintenance_repo.get_vendor(con, vendor_id)


def list_work_orders(
    *,
    property_id: int | None = None,
    unit_id: int | None = None,
    status: str | None = None,
    severity: str | None = None,
) -> list[dict]:
    if status and status not in WO_STATUSES:
        raise AppError(422, "Invalid status filter.", "INVALID_STATUS")
    if severity and severity not in SEVERITIES:
        raise AppError(422, "Invalid severity filter.", "INVALID_SEVERITY")
    rows = maintenance_repo.list_work_orders(
        property_id=property_id, unit_id=unit_id, status=status, severity=severity
    )
    now = time.time()
    return [enrich_work_order(r, now) for r in rows]


def get_work_order_detail(work_order_id: int) -> dict:
    with session() as con:
        wo = maintenance_repo.get_work_order(con, work_order_id)
        if not wo:
            raise AppError(404, "Work order not found.", "NOT_FOUND")
        comments = maintenance_repo.list_comments(con, work_order_id)
    return {"work_order": enrich_work_order(wo), "comments": comments}


def create_work_order(data: dict, actor: dict, ip: str = "") -> dict:
    property_id = int(data["property_id"])
    unit_id = int(data["unit_id"]) if data.get("unit_id") is not None else None
    vendor_id = int(data["vendor_id"]) if data.get("vendor_id") is not None else None
    assigned_to = int(data["assigned_to"]) if data.get("assigned_to") is not None else None
    pm_id = int(data["pm_schedule_id"]) if data.get("pm_schedule_id") is not None else None

    category = (data.get("category") or "general").strip().lower()
    severity = (data.get("severity") or "normal").strip().lower()
    responsibility = (data.get("responsibility") or "landlord").strip().lower()
    title = security.sanitize_cell(data.get("title", ""))
    desc = security.sanitize_cell(data.get("description", ""))
    est_cost = round(float(data.get("estimated_cost_rm") or 0.0), 2)

    if not title:
        raise AppError(422, "Work order title is required.", "INVALID_TITLE")
    if category not in TRADES:
        raise AppError(422, "Invalid trade category.", "INVALID_CATEGORY")
    if severity not in SEVERITIES:
        raise AppError(422, "Severity must be emergency, urgent, or normal.", "INVALID_SEVERITY")
    if responsibility not in RESPONSIBILITIES:
        raise AppError(422, "Responsibility must be landlord, tenant, or common_area.", "INVALID_RESPONSIBILITY")
    if est_cost < 0:
        raise AppError(422, "estimated_cost_rm cannot be negative.", "INVALID_AMOUNT")

    requires_approval = 1 if est_cost > VENDOR_APPROVAL_THRESHOLD_RM else 0
    initial_status = "awaiting_approval" if requires_approval else "open"
    now = time.time()
    sla_hours, sla_due = compute_sla_due(now, severity)

    with session(write=True) as con:
        if not portfolio_repo.get_property(con, property_id):
            raise AppError(404, "Property not found.", "PROPERTY_NOT_FOUND")
        if unit_id is not None:
            u = portfolio_repo.get_unit(con, unit_id)
            if not u or u["property_id"] != property_id:
                raise AppError(404, "Unit not found in selected property.", "UNIT_NOT_FOUND")
        if vendor_id is not None and not maintenance_repo.get_vendor(con, vendor_id):
            raise AppError(404, "Vendor not found.", "VENDOR_NOT_FOUND")
        if assigned_to is not None and not users_repo.get_by_id(con, assigned_to):
            raise AppError(404, "Assigned user not found.", "USER_NOT_FOUND")

        tno = maintenance_repo.next_ticket_no(con)
        wid = maintenance_repo.create_work_order(
            con,
            ticket_no=tno,
            property_id=property_id,
            unit_id=unit_id,
            vendor_id=vendor_id,
            category=category,
            severity=severity,
            responsibility=responsibility,
            title=title,
            description=desc,
            sla_hours=sla_hours,
            sla_due_at=sla_due,
            estimated_cost_rm=est_cost,
            requires_approval=requires_approval,
            status=initial_status,
            assigned_to=assigned_to,
            pm_schedule_id=pm_id,
            created_by=actor["id"],
            created_at=now,
        )
        msg = f"Ticket {tno} created ({severity} · {sla_hours}h SLA)."
        if requires_approval:
            msg += f" Estimated spend RM {est_cost:.2f} exceeds RM 500.00; queued for PMO/Admin approval."
        maintenance_repo.add_comment(
            con,
            work_order_id=wid,
            author_id=actor["id"],
            author_name=actor["name"],
            kind="status_change",
            body=msg,
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="work_order_created",
            resource_type="work_order",
            resource_id=wid,
            detail_redacted=f"ticket={tno} severity={severity} approval={bool(requires_approval)}",
            ip=ip,
        )
    return get_work_order_detail(wid)


def update_work_order(work_order_id: int, data: dict, actor: dict, ip: str = "") -> dict:
    with session(write=True) as con:
        wo = maintenance_repo.get_work_order(con, work_order_id)
        if not wo:
            raise AppError(404, "Work order not found.", "NOT_FOUND")

        is_manager = actor["role"] in ("super_admin", "pmo_manager")
        if not is_manager:
            # maintenance_tech anti-IDOR: only unassigned or self-assigned tickets
            if wo["assigned_to"] is not None and wo["assigned_to"] != actor["id"]:
                raise AppError(403, "You can only update work orders assigned to you.", "FORBIDDEN")
            if "vendor_id" in data or "assigned_to" in data:
                raise AppError(403, "Only PMO/Admin can assign vendors or technicians.", "FORBIDDEN")

        clean: dict = {}
        if "vendor_id" in data:
            vid = data["vendor_id"]
            if vid is not None and not maintenance_repo.get_vendor(con, int(vid)):
                raise AppError(404, "Vendor not found.", "VENDOR_NOT_FOUND")
            clean["vendor_id"] = int(vid) if vid is not None else None
        if "assigned_to" in data:
            uid = data["assigned_to"]
            if uid is not None and not users_repo.get_by_id(con, int(uid)):
                raise AppError(404, "Assignee user not found.", "USER_NOT_FOUND")
            clean["assigned_to"] = int(uid) if uid is not None else None
        if "actual_cost_rm" in data and data["actual_cost_rm"] is not None:
            ac = round(float(data["actual_cost_rm"]), 2)
            if ac < 0:
                raise AppError(422, "actual_cost_rm cannot be negative.", "INVALID_AMOUNT")
            clean["actual_cost_rm"] = ac
        if "responsibility" in data and data["responsibility"] is not None:
            resp = str(data["responsibility"]).strip().lower()
            if resp not in RESPONSIBILITIES:
                raise AppError(422, "Invalid responsibility.", "INVALID_RESPONSIBILITY")
            clean["responsibility"] = resp

        new_status = data.get("status")
        if new_status is not None:
            if new_status not in WO_STATUSES:
                raise AppError(422, "Invalid work order status.", "INVALID_STATUS")
            if wo["status"] == "awaiting_approval" and not is_manager:
                raise AppError(403, "Work order requires PMO/Admin approval before proceeding.", "APPROVAL_REQUIRED")
            if wo["requires_approval"] and wo["status"] == "awaiting_approval" and new_status in ("in_progress", "resolved", "closed"):
                raise AppError(409, "Use the approve endpoint before starting an awaiting_approval ticket.", "APPROVAL_REQUIRED")
            clean["status"] = new_status
            now = time.time()
            if new_status == "in_progress" and not wo.get("responded_at"):
                clean["responded_at"] = now
            if new_status in ("resolved", "closed") and not wo.get("resolved_at"):
                clean["resolved_at"] = now

        maintenance_repo.update_work_order(con, work_order_id, clean)
        if new_status and new_status != wo["status"]:
            maintenance_repo.add_comment(
                con,
                work_order_id=work_order_id,
                author_id=actor["id"],
                author_name=actor["name"],
                kind="status_change",
                body=f"Status updated from {wo['status']} to {new_status}.",
            )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="work_order_updated",
            resource_type="work_order",
            resource_id=work_order_id,
            detail_redacted=f"status={clean.get('status', wo['status'])}",
            ip=ip,
        )
    return get_work_order_detail(work_order_id)


def approve_work_order(work_order_id: int, actor: dict, note: str = "", ip: str = "") -> dict:
    with session(write=True) as con:
        wo = maintenance_repo.get_work_order(con, work_order_id)
        if not wo:
            raise AppError(404, "Work order not found.", "NOT_FOUND")
        if wo["status"] != "awaiting_approval":
            raise AppError(409, "Work order is not awaiting approval.", "NOT_AWAITING_APPROVAL")
        now = time.time()
        maintenance_repo.update_work_order(
            con,
            work_order_id,
            {"status": "in_progress", "requires_approval": 0, "responded_at": wo.get("responded_at") or now},
        )
        maintenance_repo.add_comment(
            con,
            work_order_id=work_order_id,
            author_id=actor["id"],
            author_name=actor["name"],
            kind="status_change",
            body=f"Spend RM {wo['estimated_cost_rm']:.2f} approved by {actor['name']}. {security.sanitize_cell(note)}".strip(),
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="work_order_approved",
            resource_type="work_order",
            resource_id=work_order_id,
            detail_redacted=f"est_rm={wo['estimated_cost_rm']:.2f}",
            ip=ip,
        )
    return get_work_order_detail(work_order_id)


def add_comment(work_order_id: int, body: str, actor: dict, ip: str = "") -> dict:
    clean_body = security.sanitize_cell(body)
    if not clean_body:
        raise AppError(422, "Comment body cannot be empty.", "INVALID_COMMENT")
    with session(write=True) as con:
        if not maintenance_repo.get_work_order(con, work_order_id):
            raise AppError(404, "Work order not found.", "NOT_FOUND")
        maintenance_repo.add_comment(
            con,
            work_order_id=work_order_id,
            author_id=actor["id"],
            author_name=actor["name"],
            kind="comment",
            body=clean_body,
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="work_order_commented",
            resource_type="work_order",
            resource_id=work_order_id,
            ip=ip,
        )
    return get_work_order_detail(work_order_id)


def advance_next_due(iso_date: str, frequency: str) -> str:
    d = date.fromisoformat(iso_date)
    if frequency == "weekly":
        return (d + timedelta(days=7)).isoformat()
    months_map = {"monthly": 1, "quarterly": 3, "biannual": 6, "annual": 12}
    months = months_map[frequency]
    total_months = (d.month - 1) + months
    year = d.year + (total_months // 12)
    month = (total_months % 12) + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day).isoformat()


def list_pm_schedules(property_id: int | None = None) -> list[dict]:
    rows = maintenance_repo.list_pm_schedules(property_id=property_id)
    for r in rows:
        try:
            r["checklist"] = json.loads(r.get("checklist_json") or "[]")
        except ValueError:
            r["checklist"] = []
    return rows


def create_pm_schedule(data: dict, actor: dict, ip: str = "") -> dict:
    property_id = int(data["property_id"])
    title = security.sanitize_cell(data.get("title", ""))
    cat = (data.get("category") or "general").strip().lower()
    freq = (data.get("frequency") or "").strip().lower()
    next_due = (data.get("next_due_at") or "").strip()
    if not title:
        raise AppError(422, "PM schedule title is required.", "INVALID_TITLE")
    if cat not in TRADES:
        raise AppError(422, "Invalid category.", "INVALID_CATEGORY")
    if freq not in FREQUENCIES:
        raise AppError(422, "Invalid frequency.", "INVALID_FREQUENCY")
    try:
        date.fromisoformat(next_due)
    except ValueError:
        raise AppError(422, "next_due_at must be YYYY-MM-DD.", "INVALID_DATE")

    checklist = [security.sanitize_cell(x) for x in (data.get("checklist") or []) if str(x).strip()]
    vendor_id = int(data["vendor_id"]) if data.get("vendor_id") is not None else None

    with session(write=True) as con:
        if not portfolio_repo.get_property(con, property_id):
            raise AppError(404, "Property not found.", "PROPERTY_NOT_FOUND")
        if vendor_id is not None and not maintenance_repo.get_vendor(con, vendor_id):
            raise AppError(404, "Vendor not found.", "VENDOR_NOT_FOUND")
        pid = maintenance_repo.create_pm_schedule(
            con,
            property_id=property_id,
            title=title,
            category=cat,
            vendor_id=vendor_id,
            frequency=freq,
            checklist_json=json.dumps(checklist),
            next_due_at=next_due,
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="pm_schedule_created",
            resource_type="pm_schedule",
            resource_id=pid,
            ip=ip,
        )
        row = maintenance_repo.get_pm_schedule(con, pid)
    row["checklist"] = checklist
    return row


def spawn_work_order_from_pm(pm_id: int, actor: dict, ip: str = "") -> dict:
    with session() as con:
        pm = maintenance_repo.get_pm_schedule(con, pm_id)
        if not pm:
            raise AppError(404, "PM schedule not found.", "NOT_FOUND")
    try:
        steps = json.loads(pm.get("checklist_json") or "[]")
    except ValueError:
        steps = []
    desc = "Preventive Maintenance Checklist:\n" + "\n".join(f"- {s}" for s in steps) if steps else pm["title"]
    return create_work_order(
        {
            "property_id": pm["property_id"],
            "vendor_id": pm.get("vendor_id"),
            "category": pm["category"],
            "severity": "normal",
            "responsibility": "common_area",
            "title": f"[PM] {pm['title']}",
            "description": desc,
            "estimated_cost_rm": 0.0,
            "pm_schedule_id": pm_id,
        },
        actor,
        ip=ip,
    )


def complete_pm_cycle(pm_id: int, actor: dict, ip: str = "") -> dict:
    with session(write=True) as con:
        pm = maintenance_repo.get_pm_schedule(con, pm_id)
        if not pm:
            raise AppError(404, "PM schedule not found.", "NOT_FOUND")
        next_due = advance_next_due(pm["next_due_at"], pm["frequency"])
        maintenance_repo.update_pm_schedule(con, pm_id, next_due_at=next_due, last_completed_at=time.time())
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="pm_cycle_completed",
            resource_type="pm_schedule",
            resource_id=pm_id,
            detail_redacted=f"next_due={next_due}",
            ip=ip,
        )
        updated = maintenance_repo.get_pm_schedule(con, pm_id)
    try:
        updated["checklist"] = json.loads(updated.get("checklist_json") or "[]")
    except ValueError:
        updated["checklist"] = []
    return updated
