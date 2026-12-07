"""Parameterized repository for invoices, payments, approval rules, and HITL approval requests."""
from __future__ import annotations

import sqlite3
import time
from datetime import date

from db.connection import session


def list_invoices(
    *,
    status: str | None = None,
    unit_id: int | None = None,
    billing_period: str | None = None,
) -> list[dict]:
    clauses = []
    params: list = []
    if status:
        clauses.append("i.status = ?")
        params.append(status)
    if unit_id is not None:
        clauses.append("i.unit_id = ?")
        params.append(unit_id)
    if billing_period:
        clauses.append("i.billing_period = ?")
        params.append(billing_period)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with session() as con:
        rows = con.execute(
            f"""
            SELECT i.*,
                   p.code AS property_code, p.name AS property_name,
                   u.unit_code,
                   l.lease_no,
                   t.full_name AS tenant_name, t.company_name AS tenant_company
            FROM invoices i
            JOIN properties p ON p.id = i.property_id
            JOIN units u ON u.id = i.unit_id
            LEFT JOIN leases l ON l.id = i.lease_id
            LEFT JOIN tenants t ON t.id = l.tenant_id
            {where}
            ORDER BY i.due_date DESC, i.id DESC
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def get_invoice(con: sqlite3.Connection, invoice_id: int) -> dict | None:
    row = con.execute(
        """
        SELECT i.*,
               p.code AS property_code, u.unit_code, l.lease_no,
               t.full_name AS tenant_name, t.company_name AS tenant_company
        FROM invoices i
        JOIN properties p ON p.id = i.property_id
        JOIN units u ON u.id = i.unit_id
        LEFT JOIN leases l ON l.id = i.lease_id
        LEFT JOIN tenants t ON t.id = l.tenant_id
        WHERE i.id = ?
        """,
        (invoice_id,),
    ).fetchone()
    return dict(row) if row else None


def next_invoice_no(con: sqlite3.Connection) -> str:
    seq = int(con.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM invoices").fetchone()[0])
    return f"INV-2026-{seq:04d}"


def has_monthly_rent_invoice(con: sqlite3.Connection, lease_id: int, billing_period: str) -> bool:
    row = con.execute(
        "SELECT 1 FROM invoices WHERE lease_id = ? AND billing_period = ? AND charge_type = 'rent' AND status != 'void' LIMIT 1",
        (lease_id, billing_period),
    ).fetchone()
    return row is not None


def create_invoice(
    con: sqlite3.Connection,
    *,
    invoice_no: str,
    property_id: int,
    unit_id: int,
    lease_id: int | None,
    charge_type: str,
    billing_period: str,
    due_date: str,
    subtotal_rm: float,
    late_interest_rm: float,
    waived_rm: float,
    total_rm: float,
    notes: str,
    created_by: int | None,
) -> int:
    cur = con.execute(
        """
        INSERT INTO invoices(
            invoice_no, property_id, unit_id, lease_id, charge_type, billing_period,
            due_date, subtotal_rm, late_interest_rm, waived_rm, total_rm, paid_rm,
            status, notes, created_by, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0.0, 'unpaid', ?, ?, ?)
        """,
        (
            invoice_no,
            property_id,
            unit_id,
            lease_id,
            charge_type,
            billing_period,
            due_date,
            subtotal_rm,
            late_interest_rm,
            waived_rm,
            total_rm,
            notes,
            created_by,
            time.time(),
        ),
    )
    return int(cur.lastrowid)


def update_invoice_amounts(
    con: sqlite3.Connection,
    invoice_id: int,
    *,
    late_interest_rm: float,
    waived_rm: float,
    total_rm: float,
    paid_rm: float,
    status: str,
) -> None:
    con.execute(
        """
        UPDATE invoices
        SET late_interest_rm = ?, waived_rm = ?, total_rm = ?, paid_rm = ?, status = ?
        WHERE id = ?
        """,
        (late_interest_rm, waived_rm, total_rm, paid_rm, status, invoice_id),
    )


def list_payments(con: sqlite3.Connection, invoice_id: int) -> list[dict]:
    rows = con.execute(
        """
        SELECT pm.*, u.name AS recorded_by_name
        FROM payments pm LEFT JOIN users u ON u.id = pm.recorded_by
        WHERE pm.invoice_id = ?
        ORDER BY pm.id ASC
        """,
        (invoice_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def get_payment_by_idempotency(con: sqlite3.Connection, key: str) -> dict | None:
    if not key:
        return None
    row = con.execute("SELECT * FROM payments WHERE idempotency_key = ?", (key,)).fetchone()
    return dict(row) if row else None


def next_receipt_no(con: sqlite3.Connection) -> str:
    seq = int(con.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM payments").fetchone()[0])
    return f"RCP-2026-{seq:04d}"


def insert_payment(
    con: sqlite3.Connection,
    *,
    receipt_no: str,
    invoice_id: int,
    amount_rm: float,
    method: str,
    reference_no: str,
    idempotency_key: str,
    paid_at: str,
    recorded_by: int | None,
) -> int:
    cur = con.execute(
        """
        INSERT INTO payments(
            receipt_no, invoice_id, amount_rm, method, reference_no,
            idempotency_key, paid_at, recorded_by, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (receipt_no, invoice_id, amount_rm, method, reference_no, idempotency_key, paid_at, recorded_by, time.time()),
    )
    return int(cur.lastrowid)


def list_active_leases_for_billing(con: sqlite3.Connection) -> list[dict]:
    rows = con.execute(
        """
        SELECT l.id, l.unit_id, l.monthly_rent_rm, l.service_charge_rm, l.billing_day, u.property_id
        FROM leases l JOIN units u ON u.id = l.unit_id
        WHERE l.status IN ('active','notice_given')
        """
    ).fetchall()
    return [dict(r) for r in rows]


def list_approval_rules() -> list[dict]:
    with session() as con:
        rows = con.execute("SELECT * FROM approval_rules WHERE is_active = 1 ORDER BY id ASC").fetchall()
    return [dict(r) for r in rows]


def list_approval_requests(*, status: str | None = None) -> list[dict]:
    clauses = []
    params: list = []
    if status:
        clauses.append("ar.status = ?")
        params.append(status)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with session() as con:
        rows = con.execute(
            f"""
            SELECT ar.*,
                   req.name AS requested_by_name,
                   rev.name AS reviewed_by_name
            FROM approval_requests ar
            LEFT JOIN users req ON req.id = ar.requested_by
            LEFT JOIN users rev ON rev.id = ar.reviewed_by
            {where}
            ORDER BY CASE ar.status WHEN 'pending' THEN 0 ELSE 1 END, ar.id DESC
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def get_approval_request(con: sqlite3.Connection, request_id: int) -> dict | None:
    row = con.execute(
        """
        SELECT ar.*, req.name AS requested_by_name, rev.name AS reviewed_by_name
        FROM approval_requests ar
        LEFT JOIN users req ON req.id = ar.requested_by
        LEFT JOIN users rev ON rev.id = ar.reviewed_by
        WHERE ar.id = ?
        """,
        (request_id,),
    ).fetchone()
    return dict(row) if row else None


def create_approval_request(
    con: sqlite3.Connection,
    *,
    rule_key: str,
    action_type: str,
    resource_type: str,
    resource_id: int,
    title: str,
    payload_json: str,
    amount_rm: float,
    requested_by: int | None,
    requested_by_ai: int,
) -> int:
    cur = con.execute(
        """
        INSERT INTO approval_requests(
            rule_key, action_type, resource_type, resource_id, title, payload_json,
            amount_rm, requested_by, requested_by_ai, status, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
        """,
        (
            rule_key,
            action_type,
            resource_type,
            resource_id,
            title,
            payload_json,
            amount_rm,
            requested_by,
            requested_by_ai,
            time.time(),
        ),
    )
    return int(cur.lastrowid)


def decide_approval_request(
    con: sqlite3.Connection,
    *,
    request_id: int,
    status: str,
    reviewed_by: int,
    decision_note: str,
) -> None:
    con.execute(
        """
        UPDATE approval_requests
        SET status = ?, reviewed_by = ?, reviewed_at = ?, decision_note = ?
        WHERE id = ?
        """,
        (status, reviewed_by, time.time(), decision_note, request_id),
    )


def get_finance_metrics(today_iso: str | None = None) -> dict:
    today_dt = date.fromisoformat(today_iso) if today_iso else date.today()
    with session() as con:
        inv_rows = con.execute(
            "SELECT due_date, total_rm, paid_rm, status FROM invoices WHERE status != 'void'"
        ).fetchall()
        pending_approvals = con.execute(
            "SELECT COUNT(*) FROM approval_requests WHERE status = 'pending'"
        ).fetchone()[0]

    total_billed = 0.0
    total_collected = 0.0
    buckets = {"current": 0.0, "days_1_30": 0.0, "days_31_60": 0.0, "days_61_90": 0.0, "days_90_plus": 0.0}
    total_arrears = 0.0

    for r in inv_rows:
        tot = float(r["total_rm"])
        paid = float(r["paid_rm"])
        total_billed += tot
        total_collected += paid
        bal = round(max(0.0, tot - paid), 2)
        if bal > 0 and r["status"] in ("unpaid", "partial"):
            days_over = (today_dt - date.fromisoformat(r["due_date"])).days
            if days_over <= 0:
                buckets["current"] = round(buckets["current"] + bal, 2)
            else:
                total_arrears = round(total_arrears + bal, 2)
                if days_over <= 30:
                    buckets["days_1_30"] = round(buckets["days_1_30"] + bal, 2)
                elif days_over <= 60:
                    buckets["days_31_60"] = round(buckets["days_31_60"] + bal, 2)
                elif days_over <= 90:
                    buckets["days_61_90"] = round(buckets["days_61_90"] + bal, 2)
                else:
                    buckets["days_90_plus"] = round(buckets["days_90_plus"] + bal, 2)

    rate = round((total_collected / total_billed) * 100.0, 1) if total_billed > 0 else 100.0
    return {
        "total_billed_rm": round(total_billed, 2),
        "total_collected_rm": round(total_collected, 2),
        "collection_rate_pct": rate,
        "total_arrears_rm": round(total_arrears, 2),
        "arrears_aging": buckets,
        "pending_approvals_count": int(pending_approvals),
    }
