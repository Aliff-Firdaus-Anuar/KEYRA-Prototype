"""Operations desk rules: renovation permits, conflict-free facility bookings, and parking/access tariffs."""
from __future__ import annotations

from datetime import date, datetime

from db.connection import session
from repositories import audit_repo, operations_repo, portfolio_repo
from services import security
from services.errors import AppError

RENOVATION_DEPOSIT_RM = 3000.00
RENOVATION_ADMIN_FEE_RM = 200.00
RENOVATION_VIOLATION_PENALTY_RM = 500.00
PERMIT_STEPS = ("submitted", "docs_verified", "deposit_paid", "approved", "in_progress", "completed")

BOOKING_STATUSES = ("confirmed", "cancelled", "completed")
PASS_TARIFFS: dict[str, tuple[float, float]] = {
    "season_reserved": (220.00, 0.00),
    "season_floating": (120.00, 0.00),
    "season_motorcycle": (80.00, 0.00),
    "rfid_tag": (0.00, 60.00),
    "access_card": (0.00, 50.00),
}
EV_RATE_PER_KWH_RM = 1.20
LOST_PASS_PENALTY_RM = 30.00


def list_permits(unit_id: int | None = None, step_status: str | None = None) -> list[dict]:
    if step_status and step_status not in PERMIT_STEPS:
        raise AppError(422, "Invalid permit step filter.", "INVALID_STEP")
    return operations_repo.list_permits(unit_id=unit_id, step_status=step_status)


def create_permit(data: dict, actor: dict, ip: str = "") -> dict:
    unit_id = int(data["unit_id"])
    contractor = security.sanitize_cell(data.get("contractor_name", ""))
    scope = security.sanitize_cell(data.get("scope_summary", ""))
    if not contractor or not scope:
        raise AppError(422, "contractor_name and scope_summary are required.", "INVALID_PERMIT")
    try:
        s_dt = date.fromisoformat((data.get("start_date") or "").strip())
        e_dt = date.fromisoformat((data.get("end_date") or "").strip())
    except ValueError:
        raise AppError(422, "start_date and end_date must be YYYY-MM-DD.", "INVALID_DATE")
    if e_dt < s_dt:
        raise AppError(422, "end_date cannot precede start_date.", "INVALID_DATES")

    raw_ic = str(data.get("contractor_ic") or "").strip()
    lease_id = int(data["lease_id"]) if data.get("lease_id") is not None else None

    with session(write=True) as con:
        if not portfolio_repo.get_unit(con, unit_id):
            raise AppError(404, "Unit not found.", "UNIT_NOT_FOUND")
        pno = operations_repo.next_permit_no(con)
        pid = operations_repo.create_permit(
            con,
            permit_no=pno,
            unit_id=unit_id,
            lease_id=lease_id,
            contractor_name=contractor,
            contractor_ic_masked=security.mask_nric(raw_ic),
            contractor_ic_enc=security.encrypt_pii(raw_ic),
            scope_summary=scope,
            hacking_hours=security.sanitize_cell(data.get("hacking_hours") or "09:00-17:00 Mon-Fri"),
            start_date=s_dt.isoformat(),
            end_date=e_dt.isoformat(),
            deposit_rm=RENOVATION_DEPOSIT_RM,
            admin_fee_rm=RENOVATION_ADMIN_FEE_RM,
            notes=security.sanitize_cell(data.get("notes", "")),
            created_by=actor["id"],
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="renovation_permit_created",
            resource_type="renovation_permit",
            resource_id=pid,
            detail_redacted=f"permit={pno} unit_id={unit_id}",
            ip=ip,
        )
        return operations_repo.get_permit(con, pid)


def advance_permit_step(permit_id: int, step_status: str, notes: str | None, actor: dict, ip: str = "") -> dict:
    if step_status not in PERMIT_STEPS:
        raise AppError(422, "Invalid permit step status.", "INVALID_STEP")
    with session(write=True) as con:
        permit = operations_repo.get_permit(con, permit_id)
        if not permit:
            raise AppError(404, "Renovation permit not found.", "NOT_FOUND")
        if step_status in ("approved", "in_progress") and actor["role"] not in ("super_admin", "pmo_manager"):
            raise AppError(403, "Only PMO Manager or Super Admin can approve renovation fit-out.", "FORBIDDEN")

        clean_notes = security.sanitize_cell(notes) if notes is not None else None
        operations_repo.update_permit_step(con, permit_id, step_status, clean_notes)
        if step_status == "in_progress":
            portfolio_repo.update_unit(con, permit["unit_id"], {"occupancy_status": "renovation"})
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="renovation_permit_step",
            resource_type="renovation_permit",
            resource_id=permit_id,
            detail_redacted=f"step={step_status}",
            ip=ip,
        )
        return operations_repo.get_permit(con, permit_id)


def record_permit_violation(permit_id: int, reason: str, actor: dict, ip: str = "") -> dict:
    clean_reason = security.sanitize_cell(reason)
    if len(clean_reason) < 3:
        raise AppError(422, "Violation reason is required.", "INVALID_REASON")
    with session(write=True) as con:
        if not operations_repo.get_permit(con, permit_id):
            raise AppError(404, "Renovation permit not found.", "NOT_FOUND")
        operations_repo.add_permit_violation(
            con, permit_id, RENOVATION_VIOLATION_PENALTY_RM, f"Violation (+RM500): {clean_reason}"
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="renovation_violation_logged",
            resource_type="renovation_permit",
            resource_id=permit_id,
            detail_redacted="penalty_rm=500.00",
            ip=ip,
        )
        return operations_repo.get_permit(con, permit_id)


def list_facilities(property_id: int | None = None) -> list[dict]:
    return operations_repo.list_facilities(property_id=property_id)


def create_facility(data: dict, actor: dict, ip: str = "") -> dict:
    property_id = int(data["property_id"])
    name = security.sanitize_cell(data.get("name", ""))
    if not name:
        raise AppError(422, "Facility name is required.", "INVALID_NAME")
    rate = round(float(data.get("hourly_rate_rm") or 0.0), 2)
    dep = round(float(data.get("deposit_rm") or 0.0), 2)
    cap = int(data.get("max_capacity") or 10)
    if rate < 0 or dep < 0 or cap < 1:
        raise AppError(422, "Invalid rate, deposit, or capacity.", "INVALID_VALUE")
    with session(write=True) as con:
        if not portfolio_repo.get_property(con, property_id):
            raise AppError(404, "Property not found.", "PROPERTY_NOT_FOUND")
        fid = operations_repo.create_facility(
            con,
            property_id=property_id,
            name=name,
            facility_type=security.sanitize_cell(data.get("facility_type", "other")),
            hourly_rate_rm=rate,
            deposit_rm=dep,
            max_capacity=cap,
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="facility_created",
            resource_type="facility",
            resource_id=fid,
            ip=ip,
        )
        return operations_repo.get_facility(con, fid)


def list_bookings(facility_id: int | None = None, status: str | None = None) -> list[dict]:
    if status and status not in BOOKING_STATUSES:
        raise AppError(422, "Invalid booking status filter.", "INVALID_STATUS")
    return operations_repo.list_bookings(facility_id=facility_id, status=status)


def create_booking(data: dict, actor: dict, ip: str = "") -> dict:
    facility_id = int(data["facility_id"])
    unit_id = int(data["unit_id"]) if data.get("unit_id") is not None else None
    booked_by = security.sanitize_cell(data.get("booked_by_name", ""))
    if not booked_by:
        raise AppError(422, "booked_by_name is required.", "INVALID_NAME")
    try:
        start_dt = datetime.fromisoformat((data.get("start_at") or "").strip())
        end_dt = datetime.fromisoformat((data.get("end_at") or "").strip())
    except ValueError:
        raise AppError(422, "start_at and end_at must be valid ISO datetimes (YYYY-MM-DDTHH:MM).", "INVALID_DATETIME")
    if end_dt <= start_dt:
        raise AppError(422, "end_at must be after start_at.", "INVALID_DATES")
    hours = (end_dt - start_dt).total_seconds() / 3600.0
    if hours > 24.0:
        raise AppError(422, "Single booking cannot exceed 24 hours.", "DURATION_TOO_LONG")
    visitors = int(data.get("visitor_pass_count") or 0)
    if visitors < 0:
        raise AppError(422, "visitor_pass_count cannot be negative.", "INVALID_VALUE")

    start_iso = start_dt.isoformat(timespec="minutes")
    end_iso = end_dt.isoformat(timespec="minutes")

    with session(write=True) as con:
        fac = operations_repo.get_facility(con, facility_id)
        if not fac or not fac["is_active"]:
            raise AppError(404, "Facility not found or inactive.", "FACILITY_NOT_FOUND")
        if unit_id is not None and not portfolio_repo.get_unit(con, unit_id):
            raise AppError(404, "Unit not found.", "UNIT_NOT_FOUND")
        if operations_repo.has_overlapping_booking(con, facility_id, start_iso, end_iso):
            raise AppError(409, f"{fac['name']} is already booked during this time slot.", "BOOKING_CONFLICT")

        fee_rm = round(hours * float(fac["hourly_rate_rm"]), 2)
        dep_rm = round(float(fac["deposit_rm"]), 2)
        bno = operations_repo.next_booking_no(con)
        bid = operations_repo.create_booking(
            con,
            booking_no=bno,
            facility_id=facility_id,
            unit_id=unit_id,
            booked_by_name=booked_by,
            start_at=start_iso,
            end_at=end_iso,
            visitor_pass_count=visitors,
            fee_rm=fee_rm,
            deposit_rm=dep_rm,
            notes=security.sanitize_cell(data.get("notes", "")),
            created_by=actor["id"],
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="facility_booked",
            resource_type="facility_booking",
            resource_id=bid,
            detail_redacted=f"booking={bno} fee_rm={fee_rm:.2f}",
            ip=ip,
        )
        return operations_repo.get_booking(con, bid)


def update_booking_status(booking_id: int, status: str, actor: dict, ip: str = "") -> dict:
    if status not in BOOKING_STATUSES:
        raise AppError(422, "Invalid booking status.", "INVALID_STATUS")
    with session(write=True) as con:
        if not operations_repo.get_booking(con, booking_id):
            raise AppError(404, "Booking not found.", "NOT_FOUND")
        operations_repo.update_booking_status(con, booking_id, status)
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="facility_booking_updated",
            resource_type="facility_booking",
            resource_id=booking_id,
            detail_redacted=f"status={status}",
            ip=ip,
        )
        return operations_repo.get_booking(con, booking_id)


def list_passes(property_id: int | None = None, unit_id: int | None = None, pass_type: str | None = None) -> list[dict]:
    valid_types = set(PASS_TARIFFS) | {"ev_log"}
    if pass_type and pass_type not in valid_types:
        raise AppError(422, "Invalid pass type filter.", "INVALID_PASS_TYPE")
    return operations_repo.list_passes(property_id=property_id, unit_id=unit_id, pass_type=pass_type)


def issue_pass(data: dict, actor: dict, ip: str = "") -> dict:
    property_id = int(data["property_id"])
    unit_id = int(data["unit_id"]) if data.get("unit_id") is not None else None
    pass_type = (data.get("pass_type") or "").strip().lower()
    holder = security.sanitize_cell(data.get("holder_name", ""))
    if not holder:
        raise AppError(422, "holder_name is required.", "INVALID_HOLDER")

    kwh = round(float(data.get("kwh_used") or 0.0), 2)
    if pass_type == "ev_log":
        if kwh <= 0:
            raise AppError(422, "kwh_used must be > 0 for EV charging logs.", "INVALID_KWH")
        monthly_fee = 0.0
        one_time_fee = round(kwh * EV_RATE_PER_KWH_RM, 2)
    elif pass_type in PASS_TARIFFS:
        monthly_fee, one_time_fee = PASS_TARIFFS[pass_type]
        kwh = 0.0
    else:
        raise AppError(422, "Unsupported parking or access pass type.", "INVALID_PASS_TYPE")

    with session(write=True) as con:
        if not portfolio_repo.get_property(con, property_id):
            raise AppError(404, "Property not found.", "PROPERTY_NOT_FOUND")
        if unit_id is not None and not portfolio_repo.get_unit(con, unit_id):
            raise AppError(404, "Unit not found.", "UNIT_NOT_FOUND")
        pid = operations_repo.create_pass(
            con,
            property_id=property_id,
            unit_id=unit_id,
            pass_type=pass_type,
            holder_name=holder,
            vehicle_plate=security.sanitize_cell(data.get("vehicle_plate", "")).upper(),
            card_uid=security.sanitize_cell(data.get("card_uid", "")).upper(),
            monthly_fee_rm=monthly_fee,
            one_time_fee_rm=one_time_fee,
            kwh_used=kwh,
            notes=security.sanitize_cell(data.get("notes", "")),
            created_by=actor["id"],
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="access_pass_issued",
            resource_type="parking_pass",
            resource_id=pid,
            detail_redacted=f"type={pass_type}",
            ip=ip,
        )
        return operations_repo.get_pass(con, pid)


def report_pass_lost(pass_id: int, actor: dict, ip: str = "") -> dict:
    with session(write=True) as con:
        existing = operations_repo.get_pass(con, pass_id)
        if not existing:
            raise AppError(404, "Pass not found.", "NOT_FOUND")
        if existing["status"] == "lost":
            raise AppError(409, "Pass is already reported lost.", "ALREADY_LOST")
        operations_repo.mark_pass_lost(con, pass_id, LOST_PASS_PENALTY_RM)
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="pass_reported_lost",
            resource_type="parking_pass",
            resource_id=pass_id,
            detail_redacted="penalty_rm=30.00",
            ip=ip,
        )
        return operations_repo.get_pass(con, pass_id)
