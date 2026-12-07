"""Tenancy, lease lifecycle, 6-step handover checklists, deposit ledger, and lifecycle alerts."""
from __future__ import annotations

import time
from datetime import date, timedelta

from db.connection import session
from repositories import audit_repo, leasing_repo, portfolio_repo
from services import security
from services.errors import AppError

TENANT_TYPES = ("individual", "corporate")
LEASE_STATUSES = ("draft", "active", "notice_given", "expired", "terminated")
NOTICE_TYPES = ("renewal_90d", "termination_60d", "sublet_request")
DEPOSIT_TYPES = ("security", "utility", "renovation")
DEPOSIT_ENTRY_TYPES = ("received", "deduction", "refund", "forfeit")

ONBOARDING_STEPS: tuple[tuple[int, str, str], ...] = (
    (1, "key_handover", "Unit Keys & Handover Sign-Off"),
    (2, "access_cards", "Access Cards & Parking RFID Issuance"),
    (3, "meter_reading", "Water & Electricity Meter Reading Photo"),
    (4, "defect_inspection", "Joint Move-In Defect Inspection"),
    (5, "house_rules", "House Rules & Fit-Out Guidelines Briefing"),
    (6, "deposit_receipt", "Security & Utility Deposit Official Receipt"),
)


def _parse_iso_date(raw: str, field: str) -> date:
    try:
        return date.fromisoformat((raw or "").strip())
    except ValueError:
        raise AppError(422, f"{field} must be a valid YYYY-MM-DD date.", "INVALID_DATE")


def list_tenants(search: str = "") -> list[dict]:
    return leasing_repo.list_tenants(search=search)


def create_tenant(data: dict, actor: dict, ip: str = "") -> dict:
    full_name = security.sanitize_cell(data.get("full_name", ""))
    tenant_type = (data.get("tenant_type") or "individual").strip().lower()
    if not full_name:
        raise AppError(422, "Tenant name is required.", "INVALID_NAME")
    if tenant_type not in TENANT_TYPES:
        raise AppError(422, "Tenant type must be individual or corporate.", "INVALID_TYPE")
    raw_id = str(data.get("id_number") or "").strip()
    pdpa_ts = time.time() if data.get("pdpa_consent", True) else None

    with session(write=True) as con:
        tid = leasing_repo.create_tenant(
            con,
            full_name=full_name,
            company_name=security.sanitize_cell(data.get("company_name", "")),
            tenant_type=tenant_type,
            id_number_masked=security.mask_id(raw_id, tenant_type),
            id_number_enc=security.encrypt_pii(raw_id),
            email=security.sanitize_cell(data.get("email", "")),
            phone=security.sanitize_cell(data.get("phone", "")),
            emergency_contact=security.sanitize_cell(data.get("emergency_contact", "")),
            pdpa_consent_at=pdpa_ts,
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="tenant_created",
            resource_type="tenant",
            resource_id=tid,
            ip=ip,
        )
        return leasing_repo.get_tenant(con, tid)


def update_tenant(tenant_id: int, data: dict, actor: dict, ip: str = "") -> dict:
    with session(write=True) as con:
        existing = leasing_repo.get_tenant(con, tenant_id)
        if not existing:
            raise AppError(404, "Tenant not found.", "NOT_FOUND")
        tenant_type = (data.get("tenant_type") or existing["tenant_type"]).strip().lower()
        if tenant_type not in TENANT_TYPES:
            raise AppError(422, "Invalid tenant type.", "INVALID_TYPE")
        clean: dict = {"tenant_type": tenant_type}
        for k in ("full_name", "company_name", "email", "phone", "emergency_contact"):
            if k in data and data[k] is not None:
                clean[k] = security.sanitize_cell(data[k])
        if "status" in data and data["status"] is not None:
            if data["status"] not in ("active", "inactive"):
                raise AppError(422, "Invalid tenant status.", "INVALID_STATUS")
            clean["status"] = data["status"]
        if data.get("id_number"):
            raw_id = str(data["id_number"]).strip()
            clean["id_number_masked"] = security.mask_id(raw_id, tenant_type)
            clean["id_number_enc"] = security.encrypt_pii(raw_id)
        leasing_repo.update_tenant(con, tenant_id, clean)
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="tenant_updated",
            resource_type="tenant",
            resource_id=tenant_id,
            ip=ip,
        )
        return leasing_repo.get_tenant(con, tenant_id)


def list_leases(status: str | None = None, property_id: int | None = None) -> list[dict]:
    if status and status not in LEASE_STATUSES:
        raise AppError(422, "Invalid lease status filter.", "INVALID_STATUS")
    return leasing_repo.list_leases(status=status, property_id=property_id)


def _compute_deposit_balance(deposits: list[dict]) -> dict:
    balances = {"security": 0.0, "utility": 0.0, "renovation": 0.0}
    for d in deposits:
        sign = 1.0 if d["entry_type"] == "received" else -1.0
        balances[d["deposit_type"]] = round(balances.get(d["deposit_type"], 0.0) + sign * float(d["amount_rm"]), 2)
    return {**balances, "total_held_rm": round(sum(balances.values()), 2)}


def get_lease_detail(lease_id: int) -> dict:
    with session() as con:
        lease = leasing_repo.get_lease(con, lease_id)
        if not lease:
            raise AppError(404, "Lease not found.", "NOT_FOUND")
        checklists = leasing_repo.list_lease_checklists(con, lease_id)
        deposits = leasing_repo.list_deposits(con, lease_id)
        notices = leasing_repo.list_notices(con, lease_id)
    return {
        "lease": lease,
        "checklists": checklists,
        "deposits": deposits,
        "deposit_balance": _compute_deposit_balance(deposits),
        "notices": notices,
    }


def create_lease(data: dict, actor: dict, ip: str = "") -> dict:
    unit_id = int(data["unit_id"])
    tenant_id = int(data["tenant_id"])
    start = _parse_iso_date(data.get("start_date", ""), "start_date")
    end = _parse_iso_date(data.get("end_date", ""), "end_date")
    if end <= start:
        raise AppError(422, "Lease end_date must be after start_date.", "INVALID_DATES")

    monthly_rent = round(float(data.get("monthly_rent_rm") or 0.0), 2)
    if monthly_rent <= 0:
        raise AppError(422, "monthly_rent_rm must be greater than 0.", "INVALID_RENT")
    service_charge = round(float(data.get("service_charge_rm") or 0.0), 2)
    if service_charge < 0:
        raise AppError(422, "service_charge_rm cannot be negative.", "INVALID_AMOUNT")

    # Glenmarie standard deposit rules: 2.0 months security + 0.5 month utility.
    sec_dep = (
        round(float(data["security_deposit_rm"]), 2)
        if data.get("security_deposit_rm") is not None
        else round(monthly_rent * 2.0, 2)
    )
    util_dep = (
        round(float(data["utility_deposit_rm"]), 2)
        if data.get("utility_deposit_rm") is not None
        else round(monthly_rent * 0.5, 2)
    )
    if sec_dep < 0 or util_dep < 0:
        raise AppError(422, "Deposits cannot be negative.", "INVALID_AMOUNT")

    billing_day = int(data.get("billing_day") or 1)
    if billing_day < 1 or billing_day > 28:
        raise AppError(422, "billing_day must be between 1 and 28.", "INVALID_BILLING_DAY")

    sublet_allowed = 1 if data.get("sublet_allowed") else 0

    with session(write=True) as con:
        unit = portfolio_repo.get_unit(con, unit_id)
        if not unit:
            raise AppError(404, "Unit not found.", "UNIT_NOT_FOUND")
        if not leasing_repo.get_tenant(con, tenant_id):
            raise AppError(404, "Tenant not found.", "TENANT_NOT_FOUND")
        if leasing_repo.has_active_lease_for_unit(con, unit_id):
            raise AppError(409, f"Unit {unit['unit_code']} already has an active lease.", "UNIT_ALREADY_LEASED")

        lease_no = security.sanitize_cell(data.get("lease_no", "")).upper()
        if not lease_no:
            lease_no = f"LSE-{unit['property_code']}-{unit['unit_code']}-{start.strftime('%y%m%d')}"
        if leasing_repo.get_lease_by_no(con, lease_no):
            raise AppError(409, f"Lease number '{lease_no}' already exists.", "DUPLICATE_LEASE_NO")

        lid = leasing_repo.create_lease(
            con,
            lease_no=lease_no,
            unit_id=unit_id,
            tenant_id=tenant_id,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
            monthly_rent_rm=monthly_rent,
            service_charge_rm=service_charge,
            security_deposit_rm=sec_dep,
            utility_deposit_rm=util_dep,
            billing_day=billing_day,
            sublet_allowed=sublet_allowed,
            status="active",
            created_by=actor["id"],
        )
        leasing_repo.seed_lease_checklists(con, lid, ONBOARDING_STEPS)

        if sec_dep > 0:
            leasing_repo.insert_deposit_entry(
                con,
                lease_id=lid,
                unit_id=unit_id,
                deposit_type="security",
                entry_type="received",
                amount_rm=sec_dep,
                description="Initial 2-month security deposit on lease execution",
                recorded_by=actor["id"],
            )
        if util_dep > 0:
            leasing_repo.insert_deposit_entry(
                con,
                lease_id=lid,
                unit_id=unit_id,
                deposit_type="utility",
                entry_type="received",
                amount_rm=util_dep,
                description="Initial 0.5-month utility deposit on lease execution",
                recorded_by=actor["id"],
            )

        new_unit_status = "expiring_90d" if end <= (date.today() + timedelta(days=90)) else "occupied"
        portfolio_repo.update_unit(con, unit_id, {"occupancy_status": new_unit_status})

        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="lease_created",
            resource_type="lease",
            resource_id=lid,
            detail_redacted=f"lease_no={lease_no} unit_id={unit_id}",
            ip=ip,
        )
    return get_lease_detail(lid)


def update_lease(lease_id: int, data: dict, actor: dict, ip: str = "") -> dict:
    with session(write=True) as con:
        existing = leasing_repo.get_lease(con, lease_id)
        if not existing:
            raise AppError(404, "Lease not found.", "NOT_FOUND")
        clean: dict = {}
        if "end_date" in data and data["end_date"] is not None:
            new_end = _parse_iso_date(data["end_date"], "end_date")
            if new_end <= _parse_iso_date(existing["start_date"], "start_date"):
                raise AppError(422, "end_date must be after start_date.", "INVALID_DATES")
            clean["end_date"] = new_end.isoformat()
        if "monthly_rent_rm" in data and data["monthly_rent_rm"] is not None:
            rent = round(float(data["monthly_rent_rm"]), 2)
            if rent <= 0:
                raise AppError(422, "monthly_rent_rm must be > 0.", "INVALID_RENT")
            clean["monthly_rent_rm"] = rent
        if "service_charge_rm" in data and data["service_charge_rm"] is not None:
            sc = round(float(data["service_charge_rm"]), 2)
            if sc < 0:
                raise AppError(422, "service_charge_rm cannot be negative.", "INVALID_AMOUNT")
            clean["service_charge_rm"] = sc
        if "sublet_allowed" in data and data["sublet_allowed"] is not None:
            clean["sublet_allowed"] = 1 if data["sublet_allowed"] else 0
        if "status" in data and data["status"] is not None:
            if data["status"] not in LEASE_STATUSES:
                raise AppError(422, "Invalid lease status.", "INVALID_STATUS")
            clean["status"] = data["status"]

        leasing_repo.update_lease(con, lease_id, clean)
        if clean.get("status") in ("expired", "terminated"):
            portfolio_repo.update_unit(con, existing["unit_id"], {"occupancy_status": "vacant"})

        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="lease_updated",
            resource_type="lease",
            resource_id=lease_id,
            ip=ip,
        )
    return get_lease_detail(lease_id)


def toggle_checklist_step(
    lease_id: int, step_id: int, is_done: bool, notes: str | None, actor: dict, ip: str = ""
) -> dict:
    with session(write=True) as con:
        if not leasing_repo.get_lease(con, lease_id):
            raise AppError(404, "Lease not found.", "NOT_FOUND")
        clean_notes = security.sanitize_cell(notes) if notes is not None else None
        updated = leasing_repo.update_checklist_step(
            con,
            lease_id=lease_id,
            step_id=step_id,
            is_done=1 if is_done else 0,
            completed_by=actor["id"],
            notes=clean_notes,
        )
        if not updated:
            raise AppError(404, "Checklist step not found.", "NOT_FOUND")
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="lease_checklist_updated",
            resource_type="lease",
            resource_id=lease_id,
            detail_redacted=f"step={updated['step_key']} done={bool(is_done)}",
            ip=ip,
        )
        return updated


def create_notice(lease_id: int, data: dict, actor: dict, ip: str = "") -> dict:
    notice_type = (data.get("notice_type") or "").strip().lower()
    if notice_type not in NOTICE_TYPES:
        raise AppError(422, "Invalid notice type.", "INVALID_NOTICE_TYPE")
    n_date = _parse_iso_date(data.get("notice_date", ""), "notice_date")
    eff_date = _parse_iso_date(data.get("effective_date", ""), "effective_date")
    if eff_date < n_date:
        raise AppError(422, "effective_date cannot precede notice_date.", "INVALID_DATES")

    refund_due = (eff_date + timedelta(days=30)).isoformat() if notice_type == "termination_60d" else ""
    with session(write=True) as con:
        lease = leasing_repo.get_lease(con, lease_id)
        if not lease:
            raise AppError(404, "Lease not found.", "NOT_FOUND")
        nid = leasing_repo.insert_notice(
            con,
            lease_id=lease_id,
            notice_type=notice_type,
            notice_date=n_date.isoformat(),
            effective_date=eff_date.isoformat(),
            move_out_inspection_at=security.sanitize_cell(data.get("move_out_inspection_at", "")),
            refund_due_date=refund_due,
            notes=security.sanitize_cell(data.get("notes", "")),
            created_by=actor["id"],
        )
        if notice_type == "termination_60d":
            leasing_repo.update_lease(con, lease_id, {"status": "notice_given"})
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="lease_notice_created",
            resource_type="lease",
            resource_id=lease_id,
            detail_redacted=f"notice_id={nid} type={notice_type}",
            ip=ip,
        )
        notices = leasing_repo.list_notices(con, lease_id)
    return next(n for n in notices if n["id"] == nid)


def record_deposit_entry(lease_id: int, data: dict, actor: dict, ip: str = "") -> dict:
    dep_type = (data.get("deposit_type") or "").strip().lower()
    entry_type = (data.get("entry_type") or "").strip().lower()
    if dep_type not in DEPOSIT_TYPES:
        raise AppError(422, "Invalid deposit type.", "INVALID_DEPOSIT_TYPE")
    if entry_type not in DEPOSIT_ENTRY_TYPES:
        raise AppError(422, "Invalid deposit entry type.", "INVALID_ENTRY_TYPE")
    amount = round(float(data.get("amount_rm") or 0.0), 2)
    if amount <= 0:
        raise AppError(422, "Deposit amount must be greater than RM 0.", "INVALID_AMOUNT")

    with session(write=True) as con:
        lease = leasing_repo.get_lease(con, lease_id)
        if not lease:
            raise AppError(404, "Lease not found.", "NOT_FOUND")
        existing_deposits = leasing_repo.list_deposits(con, lease_id)
        bal = _compute_deposit_balance(existing_deposits)
        if entry_type in ("deduction", "refund", "forfeit") and amount > bal.get(dep_type, 0.0):
            raise AppError(
                422,
                f"Cannot {entry_type} RM {amount:.2f}; available {dep_type} deposit held is RM {bal.get(dep_type, 0.0):.2f}.",
                "INSUFFICIENT_DEPOSIT",
            )
        eid = leasing_repo.insert_deposit_entry(
            con,
            lease_id=lease_id,
            unit_id=lease["unit_id"],
            deposit_type=dep_type,
            entry_type=entry_type,
            amount_rm=amount,
            description=security.sanitize_cell(data.get("description", "")),
            recorded_by=actor["id"],
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="deposit_recorded",
            resource_type="lease",
            resource_id=lease_id,
            detail_redacted=f"entry_id={eid} {dep_type}:{entry_type} rm={amount:.2f}",
            ip=ip,
        )
        updated_deposits = leasing_repo.list_deposits(con, lease_id)
    return {"deposits": updated_deposits, "deposit_balance": _compute_deposit_balance(updated_deposits)}


def get_lifecycle_alerts() -> dict:
    today = date.today()
    cutoff_90 = (today + timedelta(days=90)).isoformat()
    expiring = leasing_repo.list_expiring_leases(cutoff_90)
    for item in expiring:
        item["days_remaining"] = (date.fromisoformat(item["end_date"]) - today).days

    handovers = leasing_repo.list_pending_handovers()
    refunds = leasing_repo.list_refunds_due()
    for item in refunds:
        due = item.get("refund_due_date")
        item["days_remaining"] = (date.fromisoformat(due) - today).days if due else None

    return {
        "expiring_90d": expiring,
        "pending_handovers": handovers,
        "refunds_due_30d": refunds,
    }
