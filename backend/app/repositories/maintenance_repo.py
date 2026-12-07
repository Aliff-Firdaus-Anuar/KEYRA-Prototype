"""Parameterized repository for vendors, work orders, comments, and preventive maintenance schedules."""
from __future__ import annotations

import sqlite3
import time

from db.connection import session


def list_vendors(*, trade: str | None = None, approved_only: bool = False) -> list[dict]:
    clauses = []
    params: list = []
    if trade:
        clauses.append("trade = ?")
        params.append(trade)
    if approved_only:
        clauses.append("is_approved = 1")
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with session() as con:
        rows = con.execute(
            f"SELECT * FROM vendors {where} ORDER BY is_approved DESC, sla_score_pct DESC, company_name ASC",
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def get_vendor(con: sqlite3.Connection, vendor_id: int) -> dict | None:
    row = con.execute("SELECT * FROM vendors WHERE id = ?", (vendor_id,)).fetchone()
    return dict(row) if row else None


def create_vendor(
    con: sqlite3.Connection,
    *,
    company_name: str,
    trade: str,
    contact_person: str,
    hotline_24h: str,
    email: str,
    callout_fee_rm: float,
    sla_score_pct: float,
    is_approved: int,
    notes: str,
) -> int:
    cur = con.execute(
        """
        INSERT INTO vendors(
            company_name, trade, contact_person, hotline_24h, email,
            callout_fee_rm, sla_score_pct, is_approved, notes, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (company_name, trade, contact_person, hotline_24h, email, callout_fee_rm, sla_score_pct, is_approved, notes, time.time()),
    )
    return int(cur.lastrowid)


def update_vendor(con: sqlite3.Connection, vendor_id: int, fields: dict) -> None:
    allowed = (
        "company_name",
        "trade",
        "contact_person",
        "hotline_24h",
        "email",
        "callout_fee_rm",
        "sla_score_pct",
        "is_approved",
        "notes",
    )
    updates = [(k, fields[k]) for k in allowed if k in fields]
    if not updates:
        return
    sql = "UPDATE vendors SET " + ", ".join(f"{k} = ?" for k, _ in updates) + " WHERE id = ?"
    con.execute(sql, [v for _, v in updates] + [vendor_id])


def list_work_orders(
    *,
    property_id: int | None = None,
    unit_id: int | None = None,
    status: str | None = None,
    severity: str | None = None,
    assigned_to: int | None = None,
) -> list[dict]:
    clauses = []
    params: list = []
    if property_id is not None:
        clauses.append("w.property_id = ?")
        params.append(property_id)
    if unit_id is not None:
        clauses.append("w.unit_id = ?")
        params.append(unit_id)
    if status:
        clauses.append("w.status = ?")
        params.append(status)
    if severity:
        clauses.append("w.severity = ?")
        params.append(severity)
    if assigned_to is not None:
        clauses.append("w.assigned_to = ?")
        params.append(assigned_to)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with session() as con:
        rows = con.execute(
            f"""
            SELECT w.*,
                   p.code AS property_code, p.name AS property_name,
                   u.unit_code,
                   v.company_name AS vendor_name, v.hotline_24h AS vendor_hotline,
                   au.name AS assigned_to_name
            FROM work_orders w
            JOIN properties p ON p.id = w.property_id
            LEFT JOIN units u ON u.id = w.unit_id
            LEFT JOIN vendors v ON v.id = w.vendor_id
            LEFT JOIN users au ON au.id = w.assigned_to
            {where}
            ORDER BY
                CASE w.status WHEN 'awaiting_approval' THEN 0 WHEN 'open' THEN 1 WHEN 'triaged' THEN 2 WHEN 'in_progress' THEN 3 ELSE 4 END,
                CASE w.severity WHEN 'emergency' THEN 0 WHEN 'urgent' THEN 1 ELSE 2 END,
                w.sla_due_at ASC
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def get_work_order(con: sqlite3.Connection, work_order_id: int) -> dict | None:
    row = con.execute(
        """
        SELECT w.*,
               p.code AS property_code, p.name AS property_name,
               u.unit_code,
               v.company_name AS vendor_name, v.hotline_24h AS vendor_hotline,
               au.name AS assigned_to_name
        FROM work_orders w
        JOIN properties p ON p.id = w.property_id
        LEFT JOIN units u ON u.id = w.unit_id
        LEFT JOIN vendors v ON v.id = w.vendor_id
        LEFT JOIN users au ON au.id = w.assigned_to
        WHERE w.id = ?
        """,
        (work_order_id,),
    ).fetchone()
    return dict(row) if row else None


def next_ticket_no(con: sqlite3.Connection) -> str:
    row = con.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM work_orders").fetchone()
    seq = int(row[0])
    return f"WO-2026-{seq:04d}"


def create_work_order(
    con: sqlite3.Connection,
    *,
    ticket_no: str,
    property_id: int,
    unit_id: int | None,
    vendor_id: int | None,
    category: str,
    severity: str,
    responsibility: str,
    title: str,
    description: str,
    sla_hours: int,
    sla_due_at: float,
    estimated_cost_rm: float,
    requires_approval: int,
    status: str,
    assigned_to: int | None,
    pm_schedule_id: int | None,
    created_by: int | None,
    created_at: float,
) -> int:
    cur = con.execute(
        """
        INSERT INTO work_orders(
            ticket_no, property_id, unit_id, vendor_id, category, severity, responsibility,
            title, description, sla_hours, sla_due_at, estimated_cost_rm, actual_cost_rm,
            requires_approval, status, assigned_to, pm_schedule_id, created_by, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0.0, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            ticket_no,
            property_id,
            unit_id,
            vendor_id,
            category,
            severity,
            responsibility,
            title,
            description,
            sla_hours,
            sla_due_at,
            estimated_cost_rm,
            requires_approval,
            status,
            assigned_to,
            pm_schedule_id,
            created_by,
            created_at,
            created_at,
        ),
    )
    return int(cur.lastrowid)


def update_work_order(con: sqlite3.Connection, work_order_id: int, fields: dict) -> None:
    allowed = (
        "vendor_id",
        "assigned_to",
        "severity",
        "responsibility",
        "status",
        "estimated_cost_rm",
        "actual_cost_rm",
        "requires_approval",
        "responded_at",
        "resolved_at",
    )
    updates = [(k, fields[k]) for k in allowed if k in fields]
    if not updates:
        return
    updates.append(("updated_at", time.time()))
    sql = "UPDATE work_orders SET " + ", ".join(f"{k} = ?" for k, _ in updates) + " WHERE id = ?"
    con.execute(sql, [v for _, v in updates] + [work_order_id])


def list_comments(con: sqlite3.Connection, work_order_id: int) -> list[dict]:
    rows = con.execute(
        "SELECT * FROM work_order_comments WHERE work_order_id = ? ORDER BY id ASC",
        (work_order_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def add_comment(
    con: sqlite3.Connection,
    *,
    work_order_id: int,
    author_id: int | None,
    author_name: str,
    kind: str,
    body: str,
) -> int:
    cur = con.execute(
        """
        INSERT INTO work_order_comments(work_order_id, author_id, author_name, kind, body, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (work_order_id, author_id, author_name, kind, body, time.time()),
    )
    return int(cur.lastrowid)


def list_pm_schedules(*, property_id: int | None = None) -> list[dict]:
    clauses = []
    params: list = []
    if property_id is not None:
        clauses.append("pm.property_id = ?")
        params.append(property_id)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with session() as con:
        rows = con.execute(
            f"""
            SELECT pm.*, p.code AS property_code, p.name AS property_name,
                   v.company_name AS vendor_name
            FROM pm_schedules pm
            JOIN properties p ON p.id = pm.property_id
            LEFT JOIN vendors v ON v.id = pm.vendor_id
            {where}
            ORDER BY pm.is_active DESC, pm.next_due_at ASC
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def get_pm_schedule(con: sqlite3.Connection, pm_id: int) -> dict | None:
    row = con.execute(
        """
        SELECT pm.*, p.code AS property_code, p.name AS property_name, v.company_name AS vendor_name
        FROM pm_schedules pm
        JOIN properties p ON p.id = pm.property_id
        LEFT JOIN vendors v ON v.id = pm.vendor_id
        WHERE pm.id = ?
        """,
        (pm_id,),
    ).fetchone()
    return dict(row) if row else None


def create_pm_schedule(
    con: sqlite3.Connection,
    *,
    property_id: int,
    title: str,
    category: str,
    vendor_id: int | None,
    frequency: str,
    checklist_json: str,
    next_due_at: str,
) -> int:
    cur = con.execute(
        """
        INSERT INTO pm_schedules(
            property_id, title, category, vendor_id, frequency, checklist_json, next_due_at, is_active, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
        """,
        (property_id, title, category, vendor_id, frequency, checklist_json, next_due_at, time.time()),
    )
    return int(cur.lastrowid)


def update_pm_schedule(con: sqlite3.Connection, pm_id: int, *, next_due_at: str, last_completed_at: float) -> None:
    con.execute(
        "UPDATE pm_schedules SET next_due_at = ?, last_completed_at = ? WHERE id = ?",
        (next_due_at, last_completed_at, pm_id),
    )


def get_maintenance_metrics(now_ts: float | None = None) -> dict:
    now = now_ts if now_ts is not None else time.time()
    with session() as con:
        rows = con.execute(
            "SELECT status, severity, sla_due_at, resolved_at FROM work_orders"
        ).fetchall()
    open_statuses = {"open", "triaged", "awaiting_approval", "in_progress"}
    open_count = 0
    emergency_open = 0
    breached_open = 0
    total_tracked = len(rows)
    compliant = 0
    for r in rows:
        st = r["status"]
        due = float(r["sla_due_at"])
        res_at = r["resolved_at"]
        if st in open_statuses:
            open_count += 1
            if r["severity"] == "emergency":
                emergency_open += 1
            if now > due:
                breached_open += 1
            else:
                compliant += 1
        else:
            if res_at is None or float(res_at) <= due:
                compliant += 1
    pct = round((compliant / total_tracked) * 100.0, 1) if total_tracked > 0 else 100.0
    return {
        "open_work_orders": open_count,
        "emergency_open_count": emergency_open,
        "sla_breached_count": breached_open,
        "sla_compliance_pct": pct,
    }
