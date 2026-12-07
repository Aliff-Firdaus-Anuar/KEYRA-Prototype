"""Parameterized repository for renovation permits, facilities, bookings, and parking/access passes."""
from __future__ import annotations

import sqlite3
import time
from datetime import date

from db.connection import session


def list_permits(*, unit_id: int | None = None, step_status: str | None = None) -> list[dict]:
    clauses = []
    params: list = []
    if unit_id is not None:
        clauses.append("rp.unit_id = ?")
        params.append(unit_id)
    if step_status:
        clauses.append("rp.step_status = ?")
        params.append(step_status)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with session() as con:
        rows = con.execute(
            f"""
            SELECT rp.id, rp.permit_no, rp.unit_id, rp.lease_id, rp.contractor_name,
                   rp.contractor_ic_masked, rp.scope_summary, rp.hacking_hours,
                   rp.start_date, rp.end_date, rp.deposit_rm, rp.admin_fee_rm,
                   rp.penalty_rm, rp.violation_count, rp.step_status, rp.notes,
                   rp.created_at, rp.updated_at,
                   u.unit_code, u.property_id, p.code AS property_code
            FROM renovation_permits rp
            JOIN units u ON u.id = rp.unit_id
            JOIN properties p ON p.id = u.property_id
            {where}
            ORDER BY rp.id DESC
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def get_permit(con: sqlite3.Connection, permit_id: int) -> dict | None:
    row = con.execute(
        """
        SELECT rp.id, rp.permit_no, rp.unit_id, rp.lease_id, rp.contractor_name,
               rp.contractor_ic_masked, rp.scope_summary, rp.hacking_hours,
               rp.start_date, rp.end_date, rp.deposit_rm, rp.admin_fee_rm,
               rp.penalty_rm, rp.violation_count, rp.step_status, rp.notes,
               rp.created_at, rp.updated_at,
               u.unit_code, u.property_id, p.code AS property_code
        FROM renovation_permits rp
        JOIN units u ON u.id = rp.unit_id
        JOIN properties p ON p.id = u.property_id
        WHERE rp.id = ?
        """,
        (permit_id,),
    ).fetchone()
    return dict(row) if row else None


def next_permit_no(con: sqlite3.Connection) -> str:
    seq = int(con.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM renovation_permits").fetchone()[0])
    return f"RENO-2026-{seq:03d}"


def create_permit(
    con: sqlite3.Connection,
    *,
    permit_no: str,
    unit_id: int,
    lease_id: int | None,
    contractor_name: str,
    contractor_ic_masked: str,
    contractor_ic_enc: str,
    scope_summary: str,
    hacking_hours: str,
    start_date: str,
    end_date: str,
    deposit_rm: float,
    admin_fee_rm: float,
    notes: str,
    created_by: int | None,
) -> int:
    now = time.time()
    cur = con.execute(
        """
        INSERT INTO renovation_permits(
            permit_no, unit_id, lease_id, contractor_name, contractor_ic_masked, contractor_ic_enc,
            scope_summary, hacking_hours, start_date, end_date, deposit_rm, admin_fee_rm,
            penalty_rm, violation_count, step_status, notes, created_by, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0.0, 0, 'submitted', ?, ?, ?, ?)
        """,
        (
            permit_no,
            unit_id,
            lease_id,
            contractor_name,
            contractor_ic_masked,
            contractor_ic_enc,
            scope_summary,
            hacking_hours,
            start_date,
            end_date,
            deposit_rm,
            admin_fee_rm,
            notes,
            created_by,
            now,
            now,
        ),
    )
    return int(cur.lastrowid)


def update_permit_step(con: sqlite3.Connection, permit_id: int, step_status: str, notes: str | None) -> None:
    if notes is not None:
        con.execute(
            "UPDATE renovation_permits SET step_status = ?, notes = ?, updated_at = ? WHERE id = ?",
            (step_status, notes, time.time(), permit_id),
        )
    else:
        con.execute(
            "UPDATE renovation_permits SET step_status = ?, updated_at = ? WHERE id = ?",
            (step_status, time.time(), permit_id),
        )


def add_permit_violation(con: sqlite3.Connection, permit_id: int, penalty_delta: float, note_line: str) -> None:
    con.execute(
        """
        UPDATE renovation_permits
        SET violation_count = violation_count + 1,
            penalty_rm = ROUND(penalty_rm + ?, 2),
            notes = CASE WHEN notes = '' THEN ? ELSE notes || ' | ' || ? END,
            updated_at = ?
        WHERE id = ?
        """,
        (penalty_delta, note_line, note_line, time.time(), permit_id),
    )


def list_facilities(*, property_id: int | None = None) -> list[dict]:
    clauses = []
    params: list = []
    if property_id is not None:
        clauses.append("f.property_id = ?")
        params.append(property_id)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with session() as con:
        rows = con.execute(
            f"""
            SELECT f.*, p.code AS property_code, p.name AS property_name
            FROM facilities f
            JOIN properties p ON p.id = f.property_id
            {where}
            ORDER BY p.code ASC, f.name ASC
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def get_facility(con: sqlite3.Connection, facility_id: int) -> dict | None:
    row = con.execute("SELECT * FROM facilities WHERE id = ?", (facility_id,)).fetchone()
    return dict(row) if row else None


def create_facility(
    con: sqlite3.Connection,
    *,
    property_id: int,
    name: str,
    facility_type: str,
    hourly_rate_rm: float,
    deposit_rm: float,
    max_capacity: int,
) -> int:
    cur = con.execute(
        """
        INSERT INTO facilities(property_id, name, facility_type, hourly_rate_rm, deposit_rm, max_capacity, is_active, created_at)
        VALUES (?, ?, ?, ?, ?, ?, 1, ?)
        """,
        (property_id, name, facility_type, hourly_rate_rm, deposit_rm, max_capacity, time.time()),
    )
    return int(cur.lastrowid)


def list_bookings(*, facility_id: int | None = None, status: str | None = None) -> list[dict]:
    clauses = []
    params: list = []
    if facility_id is not None:
        clauses.append("fb.facility_id = ?")
        params.append(facility_id)
    if status:
        clauses.append("fb.status = ?")
        params.append(status)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with session() as con:
        rows = con.execute(
            f"""
            SELECT fb.*, f.name AS facility_name, f.property_id, p.code AS property_code, u.unit_code
            FROM facility_bookings fb
            JOIN facilities f ON f.id = fb.facility_id
            JOIN properties p ON p.id = f.property_id
            LEFT JOIN units u ON u.id = fb.unit_id
            {where}
            ORDER BY fb.start_at DESC
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def get_booking(con: sqlite3.Connection, booking_id: int) -> dict | None:
    row = con.execute(
        """
        SELECT fb.*, f.name AS facility_name, f.property_id, p.code AS property_code, u.unit_code
        FROM facility_bookings fb
        JOIN facilities f ON f.id = fb.facility_id
        JOIN properties p ON p.id = f.property_id
        LEFT JOIN units u ON u.id = fb.unit_id
        WHERE fb.id = ?
        """,
        (booking_id,),
    ).fetchone()
    return dict(row) if row else None


def has_overlapping_booking(
    con: sqlite3.Connection, facility_id: int, start_at: str, end_at: str, exclude_id: int | None = None
) -> bool:
    if exclude_id is not None:
        row = con.execute(
            """
            SELECT 1 FROM facility_bookings
            WHERE facility_id = ? AND status = 'confirmed' AND id != ? AND start_at < ? AND end_at > ?
            LIMIT 1
            """,
            (facility_id, exclude_id, end_at, start_at),
        ).fetchone()
    else:
        row = con.execute(
            """
            SELECT 1 FROM facility_bookings
            WHERE facility_id = ? AND status = 'confirmed' AND start_at < ? AND end_at > ?
            LIMIT 1
            """,
            (facility_id, end_at, start_at),
        ).fetchone()
    return row is not None


def next_booking_no(con: sqlite3.Connection) -> str:
    seq = int(con.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM facility_bookings").fetchone()[0])
    return f"BK-2026-{seq:04d}"


def create_booking(
    con: sqlite3.Connection,
    *,
    booking_no: str,
    facility_id: int,
    unit_id: int | None,
    booked_by_name: str,
    start_at: str,
    end_at: str,
    visitor_pass_count: int,
    fee_rm: float,
    deposit_rm: float,
    notes: str,
    created_by: int | None,
) -> int:
    cur = con.execute(
        """
        INSERT INTO facility_bookings(
            booking_no, facility_id, unit_id, booked_by_name, start_at, end_at,
            visitor_pass_count, fee_rm, deposit_rm, status, notes, created_by, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'confirmed', ?, ?, ?)
        """,
        (
            booking_no,
            facility_id,
            unit_id,
            booked_by_name,
            start_at,
            end_at,
            visitor_pass_count,
            fee_rm,
            deposit_rm,
            notes,
            created_by,
            time.time(),
        ),
    )
    return int(cur.lastrowid)


def update_booking_status(con: sqlite3.Connection, booking_id: int, status: str) -> None:
    con.execute("UPDATE facility_bookings SET status = ? WHERE id = ?", (status, booking_id))


def list_passes(*, property_id: int | None = None, unit_id: int | None = None, pass_type: str | None = None) -> list[dict]:
    clauses = []
    params: list = []
    if property_id is not None:
        clauses.append("pa.property_id = ?")
        params.append(property_id)
    if unit_id is not None:
        clauses.append("pa.unit_id = ?")
        params.append(unit_id)
    if pass_type:
        clauses.append("pa.pass_type = ?")
        params.append(pass_type)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with session() as con:
        rows = con.execute(
            f"""
            SELECT pa.*, p.code AS property_code, u.unit_code
            FROM parking_access_passes pa
            JOIN properties p ON p.id = pa.property_id
            LEFT JOIN units u ON u.id = pa.unit_id
            {where}
            ORDER BY pa.id DESC
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def get_pass(con: sqlite3.Connection, pass_id: int) -> dict | None:
    row = con.execute(
        """
        SELECT pa.*, p.code AS property_code, u.unit_code
        FROM parking_access_passes pa
        JOIN properties p ON p.id = pa.property_id
        LEFT JOIN units u ON u.id = pa.unit_id
        WHERE pa.id = ?
        """,
        (pass_id,),
    ).fetchone()
    return dict(row) if row else None


def create_pass(
    con: sqlite3.Connection,
    *,
    property_id: int,
    unit_id: int | None,
    pass_type: str,
    holder_name: str,
    vehicle_plate: str,
    card_uid: str,
    monthly_fee_rm: float,
    one_time_fee_rm: float,
    kwh_used: float,
    notes: str,
    created_by: int | None,
) -> int:
    cur = con.execute(
        """
        INSERT INTO parking_access_passes(
            property_id, unit_id, pass_type, holder_name, vehicle_plate, card_uid,
            monthly_fee_rm, one_time_fee_rm, kwh_used, status, issued_at, penalty_rm, notes, created_by
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, 0.0, ?, ?)
        """,
        (
            property_id,
            unit_id,
            pass_type,
            holder_name,
            vehicle_plate,
            card_uid,
            monthly_fee_rm,
            one_time_fee_rm,
            kwh_used,
            time.time(),
            notes,
            created_by,
        ),
    )
    return int(cur.lastrowid)


def mark_pass_lost(con: sqlite3.Connection, pass_id: int, penalty_rm: float) -> None:
    con.execute(
        "UPDATE parking_access_passes SET status = 'lost', lost_reported_at = ?, penalty_rm = ? WHERE id = ?",
        (time.time(), penalty_rm, pass_id),
    )


def list_unit_operations(con: sqlite3.Connection, unit_id: int) -> dict:
    wos = [
        dict(r)
        for r in con.execute(
            """
            SELECT w.*, v.company_name AS vendor_name
            FROM work_orders w LEFT JOIN vendors v ON v.id = w.vendor_id
            WHERE w.unit_id = ?
            ORDER BY w.id DESC LIMIT 20
            """,
            (unit_id,),
        ).fetchall()
    ]
    permits = [
        dict(r)
        for r in con.execute(
            """
            SELECT id, permit_no, unit_id, contractor_name, scope_summary, start_date, end_date,
                   deposit_rm, admin_fee_rm, penalty_rm, violation_count, step_status
            FROM renovation_permits
            WHERE unit_id = ?
            ORDER BY id DESC LIMIT 10
            """,
            (unit_id,),
        ).fetchall()
    ]
    passes = [
        dict(r)
        for r in con.execute(
            """
            SELECT * FROM parking_access_passes
            WHERE unit_id = ?
            ORDER BY id DESC LIMIT 20
            """,
            (unit_id,),
        ).fetchall()
    ]
    return {"work_orders": wos, "renovation_permits": permits, "parking_passes": passes}


def get_operations_metrics() -> dict:
    with session() as con:
        active_permits = con.execute(
            "SELECT COUNT(*) FROM renovation_permits WHERE step_status IN ('submitted','docs_verified','deposit_paid','approved','in_progress')"
        ).fetchone()[0]
        confirmed_bookings = con.execute(
            "SELECT COUNT(*) FROM facility_bookings WHERE status = 'confirmed'"
        ).fetchone()[0]
        active_passes = con.execute(
            "SELECT COUNT(*) FROM parking_access_passes WHERE status = 'active'"
        ).fetchone()[0]
    return {
        "active_permits_count": int(active_permits),
        "confirmed_bookings_count": int(confirmed_bookings),
        "active_passes_count": int(active_passes),
    }


def next_visitor_ref(con: sqlite3.Connection) -> str:
    row = con.execute("SELECT COALESCE(MAX(id), 0) + 1 AS nxt FROM visitor_preregistrations").fetchone()
    return f"VIS-{date.today().year}-{int(row['nxt']):04d}"


def insert_visitor_prereg(
    con: sqlite3.Connection,
    *,
    reference_no: str,
    property_id: int,
    unit_id: int,
    unit_code: str,
    visitor_name: str,
    vehicle_plate: str,
    visit_date: str,
    purpose: str,
) -> int:
    cur = con.execute(
        """
        INSERT INTO visitor_preregistrations(
            reference_no, property_id, unit_id, unit_code, visitor_name, vehicle_plate, visit_date, purpose, status, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'expected', ?)
        """,
        (reference_no, property_id, unit_id, unit_code, visitor_name, vehicle_plate, visit_date, purpose, time.time()),
    )
    return int(cur.lastrowid)


def list_visitor_preregs(*, status: str | None = None) -> list[dict]:
    clause = "WHERE v.status = ?" if status else ""
    params = (status,) if status else ()
    with session() as con:
        rows = con.execute(
            f"""
            SELECT v.*, p.code AS property_code
            FROM visitor_preregistrations v
            JOIN properties p ON p.id = v.property_id
            {clause}
            ORDER BY v.id DESC
            LIMIT 100
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def update_visitor_prereg_status(con: sqlite3.Connection, visitor_id: int, status: str) -> dict | None:
    con.execute("UPDATE visitor_preregistrations SET status = ? WHERE id = ?", (status, visitor_id))
    row = con.execute(
        "SELECT v.*, p.code AS property_code FROM visitor_preregistrations v JOIN properties p ON p.id = v.property_id WHERE v.id = ?",
        (visitor_id,),
    ).fetchone()
    return dict(row) if row else None
