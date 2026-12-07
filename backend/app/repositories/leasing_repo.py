"""Parameterized repository for tenants, leases, onboarding checklists, deposits, and notices."""
from __future__ import annotations

import sqlite3
import time

from db.connection import session

_TENANT_SAFE_COLS = (
    "id, full_name, company_name, tenant_type, id_number_masked, "
    "email, phone, emergency_contact, pdpa_consent_at, status, created_at"
)


def list_tenants(search: str = "") -> list[dict]:
    clauses = []
    params: list = []
    if search.strip():
        like = f"%{search.strip()}%"
        clauses.append("(full_name LIKE ? OR company_name LIKE ? OR email LIKE ?)")
        params.extend([like, like, like])
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with session() as con:
        rows = con.execute(
            f"""
            SELECT t.id, t.full_name, t.company_name, t.tenant_type, t.id_number_masked,
                   t.email, t.phone, t.emergency_contact, t.pdpa_consent_at, t.status, t.created_at,
                   COUNT(CASE WHEN l.status IN ('active','notice_given') THEN 1 END) AS active_leases
            FROM tenants t
            LEFT JOIN leases l ON l.tenant_id = t.id
            {where}
            GROUP BY t.id
            ORDER BY t.full_name ASC
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def get_tenant(con: sqlite3.Connection, tenant_id: int) -> dict | None:
    row = con.execute(f"SELECT {_TENANT_SAFE_COLS} FROM tenants WHERE id = ?", (tenant_id,)).fetchone()
    return dict(row) if row else None


def create_tenant(
    con: sqlite3.Connection,
    *,
    full_name: str,
    company_name: str,
    tenant_type: str,
    id_number_masked: str,
    id_number_enc: str,
    email: str,
    phone: str,
    emergency_contact: str,
    pdpa_consent_at: float | None,
) -> int:
    cur = con.execute(
        """
        INSERT INTO tenants(
            full_name, company_name, tenant_type, id_number_masked, id_number_enc,
            email, phone, emergency_contact, pdpa_consent_at, status, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?)
        """,
        (
            full_name,
            company_name,
            tenant_type,
            id_number_masked,
            id_number_enc,
            email,
            phone,
            emergency_contact,
            pdpa_consent_at,
            time.time(),
        ),
    )
    return int(cur.lastrowid)


def update_tenant(con: sqlite3.Connection, tenant_id: int, fields: dict) -> None:
    allowed = (
        "full_name",
        "company_name",
        "tenant_type",
        "id_number_masked",
        "id_number_enc",
        "email",
        "phone",
        "emergency_contact",
        "status",
    )
    updates = [(k, fields[k]) for k in allowed if k in fields]
    if not updates:
        return
    sql = "UPDATE tenants SET " + ", ".join(f"{k} = ?" for k, _ in updates) + " WHERE id = ?"
    con.execute(sql, [v for _, v in updates] + [tenant_id])


def has_active_lease_for_unit(con: sqlite3.Connection, unit_id: int, exclude_lease_id: int | None = None) -> bool:
    if exclude_lease_id is not None:
        row = con.execute(
            "SELECT 1 FROM leases WHERE unit_id = ? AND status IN ('active','notice_given') AND id != ? LIMIT 1",
            (unit_id, exclude_lease_id),
        ).fetchone()
    else:
        row = con.execute(
            "SELECT 1 FROM leases WHERE unit_id = ? AND status IN ('active','notice_given') LIMIT 1",
            (unit_id,),
        ).fetchone()
    return row is not None


def list_leases(status: str | None = None, property_id: int | None = None) -> list[dict]:
    clauses = []
    params: list = []
    if status:
        clauses.append("l.status = ?")
        params.append(status)
    if property_id is not None:
        clauses.append("u.property_id = ?")
        params.append(property_id)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with session() as con:
        rows = con.execute(
            f"""
            SELECT l.*,
                   u.unit_code, u.property_id, p.code AS property_code, p.name AS property_name,
                   t.full_name AS tenant_name, t.company_name AS tenant_company, t.id_number_masked AS tenant_id_masked,
                   (SELECT COUNT(*) FROM lease_checklists c WHERE c.lease_id = l.id AND c.is_done = 1) AS checklist_done,
                   (SELECT COUNT(*) FROM lease_checklists c WHERE c.lease_id = l.id) AS checklist_total
            FROM leases l
            JOIN units u ON u.id = l.unit_id
            JOIN properties p ON p.id = u.property_id
            JOIN tenants t ON t.id = l.tenant_id
            {where}
            ORDER BY l.end_date ASC, l.id DESC
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def get_lease(con: sqlite3.Connection, lease_id: int) -> dict | None:
    row = con.execute(
        """
        SELECT l.*,
               u.unit_code, u.property_id, p.code AS property_code, p.name AS property_name,
               t.full_name AS tenant_name, t.company_name AS tenant_company,
               t.tenant_type, t.id_number_masked AS tenant_id_masked,
               t.email AS tenant_email, t.phone AS tenant_phone
        FROM leases l
        JOIN units u ON u.id = l.unit_id
        JOIN properties p ON p.id = u.property_id
        JOIN tenants t ON t.id = l.tenant_id
        WHERE l.id = ?
        """,
        (lease_id,),
    ).fetchone()
    return dict(row) if row else None


def get_lease_by_no(con: sqlite3.Connection, lease_no: str) -> dict | None:
    row = con.execute("SELECT * FROM leases WHERE lease_no = ?", (lease_no,)).fetchone()
    return dict(row) if row else None


def create_lease(
    con: sqlite3.Connection,
    *,
    lease_no: str,
    unit_id: int,
    tenant_id: int,
    start_date: str,
    end_date: str,
    monthly_rent_rm: float,
    service_charge_rm: float,
    security_deposit_rm: float,
    utility_deposit_rm: float,
    billing_day: int,
    sublet_allowed: int,
    status: str,
    created_by: int | None,
) -> int:
    cur = con.execute(
        """
        INSERT INTO leases(
            lease_no, unit_id, tenant_id, start_date, end_date,
            monthly_rent_rm, service_charge_rm, security_deposit_rm, utility_deposit_rm,
            billing_day, sublet_allowed, status, created_by, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            lease_no,
            unit_id,
            tenant_id,
            start_date,
            end_date,
            monthly_rent_rm,
            service_charge_rm,
            security_deposit_rm,
            utility_deposit_rm,
            billing_day,
            sublet_allowed,
            status,
            created_by,
            time.time(),
        ),
    )
    return int(cur.lastrowid)


def update_lease(con: sqlite3.Connection, lease_id: int, fields: dict) -> None:
    allowed = ("end_date", "monthly_rent_rm", "service_charge_rm", "billing_day", "sublet_allowed", "status")
    updates = [(k, fields[k]) for k in allowed if k in fields]
    if not updates:
        return
    sql = "UPDATE leases SET " + ", ".join(f"{k} = ?" for k, _ in updates) + " WHERE id = ?"
    con.execute(sql, [v for _, v in updates] + [lease_id])


def seed_lease_checklists(con: sqlite3.Connection, lease_id: int, steps: tuple[tuple[int, str, str], ...]) -> None:
    con.executemany(
        "INSERT INTO lease_checklists(lease_id, step_order, step_key, title, is_done) VALUES (?, ?, ?, ?, 0)",
        [(lease_id, order, key, title) for order, key, title in steps],
    )


def list_lease_checklists(con: sqlite3.Connection, lease_id: int) -> list[dict]:
    rows = con.execute(
        """
        SELECT c.*, u.name AS completed_by_name
        FROM lease_checklists c
        LEFT JOIN users u ON u.id = c.completed_by
        WHERE c.lease_id = ?
        ORDER BY c.step_order ASC
        """,
        (lease_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def update_checklist_step(
    con: sqlite3.Connection,
    *,
    lease_id: int,
    step_id: int,
    is_done: int,
    completed_by: int | None,
    notes: str | None,
) -> dict | None:
    completed_at = time.time() if is_done else None
    done_by = completed_by if is_done else None
    if notes is not None:
        con.execute(
            """
            UPDATE lease_checklists
            SET is_done = ?, completed_by = ?, completed_at = ?, notes = ?
            WHERE id = ? AND lease_id = ?
            """,
            (is_done, done_by, completed_at, notes, step_id, lease_id),
        )
    else:
        con.execute(
            """
            UPDATE lease_checklists
            SET is_done = ?, completed_by = ?, completed_at = ?
            WHERE id = ? AND lease_id = ?
            """,
            (is_done, done_by, completed_at, step_id, lease_id),
        )
    row = con.execute("SELECT * FROM lease_checklists WHERE id = ? AND lease_id = ?", (step_id, lease_id)).fetchone()
    return dict(row) if row else None


def list_deposits(con: sqlite3.Connection, lease_id: int) -> list[dict]:
    rows = con.execute(
        """
        SELECT d.*, u.name AS recorded_by_name
        FROM deposit_ledger d
        LEFT JOIN users u ON u.id = d.recorded_by
        WHERE d.lease_id = ?
        ORDER BY d.id ASC
        """,
        (lease_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def insert_deposit_entry(
    con: sqlite3.Connection,
    *,
    lease_id: int,
    unit_id: int,
    deposit_type: str,
    entry_type: str,
    amount_rm: float,
    description: str,
    recorded_by: int | None,
) -> int:
    cur = con.execute(
        """
        INSERT INTO deposit_ledger(
            lease_id, unit_id, deposit_type, entry_type, amount_rm, description, recorded_by, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (lease_id, unit_id, deposit_type, entry_type, amount_rm, description, recorded_by, time.time()),
    )
    return int(cur.lastrowid)


def list_notices(con: sqlite3.Connection, lease_id: int) -> list[dict]:
    rows = con.execute(
        "SELECT * FROM lease_notices WHERE lease_id = ? ORDER BY id DESC",
        (lease_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def insert_notice(
    con: sqlite3.Connection,
    *,
    lease_id: int,
    notice_type: str,
    notice_date: str,
    effective_date: str,
    move_out_inspection_at: str,
    refund_due_date: str,
    notes: str,
    created_by: int | None,
) -> int:
    cur = con.execute(
        """
        INSERT INTO lease_notices(
            lease_id, notice_type, notice_date, effective_date,
            move_out_inspection_at, refund_due_date, status, notes, created_by, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, 'open', ?, ?, ?)
        """,
        (
            lease_id,
            notice_type,
            notice_date,
            effective_date,
            move_out_inspection_at,
            refund_due_date,
            notes,
            created_by,
            time.time(),
        ),
    )
    return int(cur.lastrowid)


def list_expiring_leases(cutoff_iso: str) -> list[dict]:
    with session() as con:
        rows = con.execute(
            """
            SELECT l.id, l.lease_no, l.unit_id, l.end_date, l.monthly_rent_rm, l.status,
                   u.unit_code, p.code AS property_code,
                   t.full_name AS tenant_name, t.company_name AS tenant_company
            FROM leases l
            JOIN units u ON u.id = l.unit_id
            JOIN properties p ON p.id = u.property_id
            JOIN tenants t ON t.id = l.tenant_id
            WHERE l.status IN ('active','notice_given') AND l.end_date <= ?
            ORDER BY l.end_date ASC
            """,
            (cutoff_iso,),
        ).fetchall()
    return [dict(r) for r in rows]


def list_pending_handovers() -> list[dict]:
    with session() as con:
        rows = con.execute(
            """
            SELECT l.id, l.lease_no, l.unit_id, l.start_date, u.unit_code, p.code AS property_code,
                   t.full_name AS tenant_name,
                   SUM(CASE WHEN c.is_done = 1 THEN 1 ELSE 0 END) AS done_steps,
                   COUNT(c.id) AS total_steps
            FROM leases l
            JOIN units u ON u.id = l.unit_id
            JOIN properties p ON p.id = u.property_id
            JOIN tenants t ON t.id = l.tenant_id
            JOIN lease_checklists c ON c.lease_id = l.id
            WHERE l.status IN ('active','notice_given')
            GROUP BY l.id
            HAVING done_steps < total_steps
            ORDER BY l.start_date ASC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def list_refunds_due() -> list[dict]:
    with session() as con:
        rows = con.execute(
            """
            SELECT n.id AS notice_id, n.lease_id, n.notice_date, n.effective_date,
                   n.refund_due_date, n.status,
                   l.lease_no, l.unit_id, l.security_deposit_rm, l.utility_deposit_rm,
                   u.unit_code, p.code AS property_code,
                   t.full_name AS tenant_name
            FROM lease_notices n
            JOIN leases l ON l.id = n.lease_id
            JOIN units u ON u.id = l.unit_id
            JOIN properties p ON p.id = u.property_id
            JOIN tenants t ON t.id = l.tenant_id
            WHERE n.notice_type = 'termination_60d' AND n.status IN ('open','approved')
            ORDER BY n.refund_due_date ASC
            """
        ).fetchall()
    return [dict(r) for r in rows]
