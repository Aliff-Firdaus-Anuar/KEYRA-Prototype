"""Parameterized repository for properties, units, owners, and Unit 360° views."""
from __future__ import annotations

import sqlite3
import time

from db.connection import session
from repositories import operations_repo

_OWNER_SAFE_COLS = (
    "id, full_name, entity_type, id_number_masked, email, phone, "
    "bank_name, bank_account_masked, created_at"
)


def list_properties() -> list[dict]:
    with session() as con:
        rows = con.execute(
            """
            SELECT p.*,
                   COUNT(u.id) AS unit_count,
                   SUM(CASE WHEN u.occupancy_status IN ('occupied','expiring_90d') THEN 1 ELSE 0 END) AS occupied_count,
                   SUM(CASE WHEN u.occupancy_status = 'vacant' THEN 1 ELSE 0 END) AS vacant_count
            FROM properties p
            LEFT JOIN units u ON u.property_id = p.id
            GROUP BY p.id
            ORDER BY p.code ASC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def get_property(con: sqlite3.Connection, property_id: int) -> dict | None:
    row = con.execute("SELECT * FROM properties WHERE id = ?", (property_id,)).fetchone()
    return dict(row) if row else None


def get_property_by_code(con: sqlite3.Connection, code: str) -> dict | None:
    row = con.execute("SELECT * FROM properties WHERE code = ?", (code,)).fetchone()
    return dict(row) if row else None


def create_property(
    con: sqlite3.Connection,
    *,
    code: str,
    name: str,
    property_type: str,
    address: str,
    city: str,
    total_floors: int,
    management_fee_rate: float,
) -> int:
    cur = con.execute(
        """
        INSERT INTO properties(code, name, property_type, address, city, total_floors, management_fee_rate, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?)
        """,
        (code, name, property_type, address, city, total_floors, management_fee_rate, time.time()),
    )
    return int(cur.lastrowid)


def update_property(con: sqlite3.Connection, property_id: int, fields: dict) -> None:
    allowed = ("name", "property_type", "address", "city", "total_floors", "management_fee_rate", "status")
    updates = [(k, fields[k]) for k in allowed if k in fields]
    if not updates:
        return
    sql = "UPDATE properties SET " + ", ".join(f"{k} = ?" for k, _ in updates) + " WHERE id = ?"
    con.execute(sql, [v for _, v in updates] + [property_id])


def delete_property(con: sqlite3.Connection, property_id: int) -> None:
    con.execute("DELETE FROM properties WHERE id = ?", (property_id,))


def list_unit_ids_for_property(con: sqlite3.Connection, property_id: int) -> list[int]:
    rows = con.execute("SELECT id FROM units WHERE property_id = ? ORDER BY id ASC", (property_id,)).fetchall()
    return [int(r["id"]) for r in rows]


def count_leases_for_property(con: sqlite3.Connection, property_id: int) -> int:
    row = con.execute(
        "SELECT COUNT(*) AS c FROM leases l JOIN units u ON u.id = l.unit_id WHERE u.property_id = ?",
        (property_id,),
    ).fetchone()
    return int(row["c"])


def delete_unit(con: sqlite3.Connection, unit_id: int) -> None:
    con.execute("DELETE FROM units WHERE id = ?", (unit_id,))


def count_leases_for_unit(con: sqlite3.Connection, unit_id: int) -> int:
    row = con.execute("SELECT COUNT(*) AS c FROM leases WHERE unit_id = ?", (unit_id,)).fetchone()
    return int(row["c"])


def list_owners() -> list[dict]:
    with session() as con:
        rows = con.execute(
            f"""
            SELECT o.id, o.full_name, o.entity_type, o.id_number_masked, o.email, o.phone,
                   o.bank_name, o.bank_account_masked, o.created_at,
                   COUNT(u.id) AS unit_count
            FROM owners o
            LEFT JOIN units u ON u.owner_id = o.id
            GROUP BY o.id
            ORDER BY o.full_name ASC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def get_owner(con: sqlite3.Connection, owner_id: int) -> dict | None:
    row = con.execute(f"SELECT {_OWNER_SAFE_COLS} FROM owners WHERE id = ?", (owner_id,)).fetchone()
    return dict(row) if row else None


def find_owner_by_name_or_email(con: sqlite3.Connection, full_name: str, email: str) -> dict | None:
    if email:
        row = con.execute(f"SELECT {_OWNER_SAFE_COLS} FROM owners WHERE lower(email) = lower(?)", (email,)).fetchone()
        if row:
            return dict(row)
    row = con.execute(f"SELECT {_OWNER_SAFE_COLS} FROM owners WHERE lower(full_name) = lower(?)", (full_name,)).fetchone()
    return dict(row) if row else None


def create_owner(
    con: sqlite3.Connection,
    *,
    full_name: str,
    entity_type: str,
    id_number_masked: str,
    id_number_enc: str,
    email: str,
    phone: str,
    bank_name: str,
    bank_account_masked: str,
    bank_account_enc: str,
) -> int:
    cur = con.execute(
        """
        INSERT INTO owners(
            full_name, entity_type, id_number_masked, id_number_enc,
            email, phone, bank_name, bank_account_masked, bank_account_enc, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            full_name,
            entity_type,
            id_number_masked,
            id_number_enc,
            email,
            phone,
            bank_name,
            bank_account_masked,
            bank_account_enc,
            time.time(),
        ),
    )
    return int(cur.lastrowid)


def update_owner(con: sqlite3.Connection, owner_id: int, fields: dict) -> None:
    allowed = (
        "full_name",
        "entity_type",
        "id_number_masked",
        "id_number_enc",
        "email",
        "phone",
        "bank_name",
        "bank_account_masked",
        "bank_account_enc",
    )
    updates = [(k, fields[k]) for k in allowed if k in fields]
    if not updates:
        return
    sql = "UPDATE owners SET " + ", ".join(f"{k} = ?" for k, _ in updates) + " WHERE id = ?"
    con.execute(sql, [v for _, v in updates] + [owner_id])


def list_units(
    *,
    property_id: int | None = None,
    occupancy_status: str | None = None,
    search: str = "",
) -> list[dict]:
    clauses = []
    params: list = []
    if property_id is not None:
        clauses.append("u.property_id = ?")
        params.append(property_id)
    if occupancy_status:
        clauses.append("u.occupancy_status = ?")
        params.append(occupancy_status)
    if search.strip():
        like = f"%{search.strip()}%"
        clauses.append("(u.unit_code LIKE ? OR p.code LIKE ? OR p.name LIKE ? OR t.full_name LIKE ? OR t.company_name LIKE ?)")
        params.extend([like, like, like, like, like])

    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with session() as con:
        rows = con.execute(
            f"""
            SELECT u.*, p.code AS property_code, p.name AS property_name,
                   o.full_name AS owner_name,
                   l.id AS active_lease_id, l.lease_no AS active_lease_no,
                   l.end_date AS lease_end_date, l.monthly_rent_rm AS active_rent_rm,
                   t.full_name AS tenant_name, t.company_name AS tenant_company
            FROM units u
            JOIN properties p ON p.id = u.property_id
            LEFT JOIN owners o ON o.id = u.owner_id
            LEFT JOIN leases l ON l.unit_id = u.id AND l.status IN ('active','notice_given')
            LEFT JOIN tenants t ON t.id = l.tenant_id
            {where}
            ORDER BY p.code ASC, u.unit_code ASC
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def get_unit(con: sqlite3.Connection, unit_id: int) -> dict | None:
    row = con.execute(
        """
        SELECT u.*, p.code AS property_code, p.name AS property_name
        FROM units u JOIN properties p ON p.id = u.property_id
        WHERE u.id = ?
        """,
        (unit_id,),
    ).fetchone()
    return dict(row) if row else None


def get_unit_by_code(con: sqlite3.Connection, property_id: int, unit_code: str) -> dict | None:
    row = con.execute(
        "SELECT * FROM units WHERE property_id = ? AND lower(unit_code) = lower(?)",
        (property_id, unit_code),
    ).fetchone()
    return dict(row) if row else None


def create_unit(
    con: sqlite3.Connection,
    *,
    property_id: int,
    owner_id: int | None,
    unit_code: str,
    floor: str,
    zone: str,
    category: str,
    sqft: float,
    base_rent_rm: float,
    service_charge_rm: float,
    occupancy_status: str,
    notes: str,
) -> int:
    cur = con.execute(
        """
        INSERT INTO units(
            property_id, owner_id, unit_code, floor, zone, category, sqft,
            base_rent_rm, service_charge_rm, occupancy_status, notes, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            property_id,
            owner_id,
            unit_code,
            floor,
            zone,
            category,
            sqft,
            base_rent_rm,
            service_charge_rm,
            occupancy_status,
            notes,
            time.time(),
        ),
    )
    return int(cur.lastrowid)


def update_unit(con: sqlite3.Connection, unit_id: int, fields: dict) -> None:
    allowed = (
        "owner_id",
        "unit_code",
        "floor",
        "zone",
        "category",
        "sqft",
        "base_rent_rm",
        "service_charge_rm",
        "occupancy_status",
        "notes",
    )
    updates = [(k, fields[k]) for k in allowed if k in fields]
    if not updates:
        return
    updates.append(("updated_at", time.time()))
    sql = "UPDATE units SET " + ", ".join(f"{k} = ?" for k, _ in updates) + " WHERE id = ?"
    con.execute(sql, [v for _, v in updates] + [unit_id])


def get_unit_360_raw(unit_id: int) -> dict | None:
    with session() as con:
        unit = get_unit(con, unit_id)
        if not unit:
            return None
        prop = get_property(con, unit["property_id"])
        owner = get_owner(con, unit["owner_id"]) if unit.get("owner_id") else None
        lease_row = con.execute(
            """
            SELECT l.*, t.full_name AS tenant_name, t.company_name AS tenant_company,
                   t.tenant_type, t.id_number_masked AS tenant_id_masked,
                   t.email AS tenant_email, t.phone AS tenant_phone
            FROM leases l
            JOIN tenants t ON t.id = l.tenant_id
            WHERE l.unit_id = ? AND l.status IN ('active','notice_given')
            ORDER BY l.id DESC LIMIT 1
            """,
            (unit_id,),
        ).fetchone()
        active_lease = dict(lease_row) if lease_row else None

        past_leases = [
            dict(r)
            for r in con.execute(
                """
                SELECT l.id, l.lease_no, l.start_date, l.end_date, l.monthly_rent_rm, l.status,
                       t.full_name AS tenant_name, t.company_name AS tenant_company
                FROM leases l JOIN tenants t ON t.id = l.tenant_id
                WHERE l.unit_id = ?
                ORDER BY l.id DESC
                """,
                (unit_id,),
            ).fetchall()
        ]

        checklists: list[dict] = []
        deposits: list[dict] = []
        notices: list[dict] = []
        if active_lease:
            checklists = [
                dict(r)
                for r in con.execute(
                    "SELECT * FROM lease_checklists WHERE lease_id = ? ORDER BY step_order ASC",
                    (active_lease["id"],),
                ).fetchall()
            ]
            deposits = [
                dict(r)
                for r in con.execute(
                    "SELECT * FROM deposit_ledger WHERE lease_id = ? ORDER BY id ASC",
                    (active_lease["id"],),
                ).fetchall()
            ]
            notices = [
                dict(r)
                for r in con.execute(
                    "SELECT * FROM lease_notices WHERE lease_id = ? ORDER BY id DESC",
                    (active_lease["id"],),
                ).fetchall()
            ]
        else:
            deposits = [
                dict(r)
                for r in con.execute(
                    "SELECT * FROM deposit_ledger WHERE unit_id = ? ORDER BY id DESC LIMIT 20",
                    (unit_id,),
                ).fetchall()
            ]
        ops = operations_repo.list_unit_operations(con, unit_id)

    return {
        "unit": unit,
        "property": prop,
        "owner": owner,
        "active_lease": active_lease,
        "checklists": checklists,
        "deposits": deposits,
        "notices": notices,
        "lease_history": past_leases,
        "work_orders": ops["work_orders"],
        "renovation_permits": ops["renovation_permits"],
        "parking_passes": ops["parking_passes"],
    }


def get_portfolio_summary(expiring_cutoff_iso: str) -> dict:
    with session() as con:
        unit_counts = con.execute(
            """
            SELECT COUNT(*) AS total_units,
                   SUM(CASE WHEN occupancy_status IN ('occupied','expiring_90d') THEN 1 ELSE 0 END) AS occupied_units,
                   SUM(CASE WHEN occupancy_status = 'vacant' THEN 1 ELSE 0 END) AS vacant_units,
                   SUM(CASE WHEN occupancy_status = 'expiring_90d' THEN 1 ELSE 0 END) AS expiring_units,
                   SUM(CASE WHEN occupancy_status IN ('renovation','maintenance') THEN 1 ELSE 0 END) AS unavailable_units
            FROM units
            """
        ).fetchone()
        prop_count = con.execute("SELECT COUNT(*) FROM properties WHERE status = 'active'").fetchone()[0]
        active_leases = con.execute(
            "SELECT COUNT(*), COALESCE(SUM(monthly_rent_rm), 0) FROM leases WHERE status IN ('active','notice_given')"
        ).fetchone()
        expiring_leases = con.execute(
            "SELECT COUNT(*) FROM leases WHERE status IN ('active','notice_given') AND end_date <= ?",
            (expiring_cutoff_iso,),
        ).fetchone()[0]
        dep_rows = con.execute(
            """
            SELECT deposit_type,
                   COALESCE(SUM(CASE WHEN entry_type = 'received' THEN amount_rm ELSE -amount_rm END), 0) AS net_rm
            FROM deposit_ledger
            GROUP BY deposit_type
            """
        ).fetchall()
        incomplete_handovers = con.execute(
            """
            SELECT COUNT(DISTINCT l.id)
            FROM leases l
            JOIN lease_checklists c ON c.lease_id = l.id
            WHERE l.status IN ('active','notice_given') AND c.is_done = 0
            """
        ).fetchone()[0]
        refunds_due = con.execute(
            """
            SELECT COUNT(*) FROM lease_notices
            WHERE notice_type = 'termination_60d' AND status IN ('open','approved')
            """
        ).fetchone()[0]

    total = int(unit_counts["total_units"] or 0)
    occupied = int(unit_counts["occupied_units"] or 0)
    occupancy_pct = round((occupied / total) * 100.0, 1) if total > 0 else 0.0
    deposits_by_type = {r["deposit_type"]: round(float(r["net_rm"] or 0.0), 2) for r in dep_rows}

    return {
        "total_properties": int(prop_count),
        "total_units": total,
        "occupied_units": occupied,
        "vacant_units": int(unit_counts["vacant_units"] or 0),
        "unavailable_units": int(unit_counts["unavailable_units"] or 0),
        "occupancy_pct": occupancy_pct,
        "active_leases": int(active_leases[0] or 0),
        "monthly_rent_roll_rm": round(float(active_leases[1] or 0.0), 2),
        "expiring_90d_count": int(expiring_leases),
        "incomplete_handovers_count": int(incomplete_handovers),
        "deposit_refunds_due_count": int(refunds_due),
        "total_deposits_held_rm": round(sum(deposits_by_type.values()), 2),
        "deposits_by_type": deposits_by_type,
    }
