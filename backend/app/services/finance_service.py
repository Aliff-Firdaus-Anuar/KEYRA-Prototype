"""Finance ledger rules: invoices, monthly billing, idempotent payments, late interest, arrears aging."""
from __future__ import annotations

import calendar
from datetime import date

from db.connection import session
from repositories import audit_repo, finance_repo, leasing_repo, portfolio_repo
from services import security
from services.errors import AppError

CHARGE_TYPES = ("rent", "service_charge", "utility", "renovation_fee", "facility", "penalty", "other")
INVOICE_STATUSES = ("unpaid", "partial", "paid", "void")
PAYMENT_METHODS = ("bank_transfer", "fpx", "cheque", "cash", "contra_deposit")


def _compute_status(total_rm: float, paid_rm: float, current_status: str) -> str:
    if current_status == "void":
        return "void"
    if paid_rm >= total_rm - 0.005:
        return "paid"
    if paid_rm > 0:
        return "partial"
    return "unpaid"


def list_invoices(
    *,
    status: str | None = None,
    unit_id: int | None = None,
    billing_period: str | None = None,
) -> list[dict]:
    if status and status not in INVOICE_STATUSES:
        raise AppError(422, "Invalid invoice status filter.", "INVALID_STATUS")
    rows = finance_repo.list_invoices(status=status, unit_id=unit_id, billing_period=billing_period)
    for r in rows:
        r["balance_rm"] = round(max(0.0, float(r["total_rm"]) - float(r["paid_rm"])), 2)
    return rows


def get_invoice_detail(invoice_id: int) -> dict:
    with session() as con:
        inv = finance_repo.get_invoice(con, invoice_id)
        if not inv:
            raise AppError(404, "Invoice not found.", "NOT_FOUND")
        payments = finance_repo.list_payments(con, invoice_id)
    inv["balance_rm"] = round(max(0.0, float(inv["total_rm"]) - float(inv["paid_rm"])), 2)
    return {"invoice": inv, "payments": payments}


def create_invoice(data: dict, actor: dict, ip: str = "") -> dict:
    unit_id = int(data["unit_id"])
    lease_id = int(data["lease_id"]) if data.get("lease_id") is not None else None
    charge_type = (data.get("charge_type") or "").strip().lower()
    if charge_type not in CHARGE_TYPES:
        raise AppError(422, "Invalid charge type.", "INVALID_CHARGE_TYPE")
    subtotal = round(float(data.get("subtotal_rm") or 0.0), 2)
    if subtotal <= 0:
        raise AppError(422, "subtotal_rm must be greater than RM 0.", "INVALID_AMOUNT")
    try:
        due_dt = date.fromisoformat((data.get("due_date") or "").strip())
    except ValueError:
        raise AppError(422, "due_date must be YYYY-MM-DD.", "INVALID_DATE")

    billing_period = security.sanitize_cell(data.get("billing_period") or due_dt.strftime("%Y-%m"))[:7]
    total_rm = subtotal

    with session(write=True) as con:
        unit = portfolio_repo.get_unit(con, unit_id)
        if not unit:
            raise AppError(404, "Unit not found.", "UNIT_NOT_FOUND")
        if lease_id is not None and not leasing_repo.get_lease(con, lease_id):
            raise AppError(404, "Lease not found.", "LEASE_NOT_FOUND")
        ino = finance_repo.next_invoice_no(con)
        iid = finance_repo.create_invoice(
            con,
            invoice_no=ino,
            property_id=unit["property_id"],
            unit_id=unit_id,
            lease_id=lease_id,
            charge_type=charge_type,
            billing_period=billing_period,
            due_date=due_dt.isoformat(),
            subtotal_rm=subtotal,
            late_interest_rm=0.0,
            waived_rm=0.0,
            total_rm=total_rm,
            notes=security.sanitize_cell(data.get("notes", "")),
            created_by=actor["id"],
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="invoice_created",
            resource_type="invoice",
            resource_id=iid,
            detail_redacted=f"invoice={ino} rm={total_rm:.2f}",
            ip=ip,
        )
    return get_invoice_detail(iid)


def generate_monthly_rent_invoices(billing_period: str, actor: dict, ip: str = "") -> dict:
    bp = (billing_period or "").strip()
    try:
        year_s, month_s = bp.split("-")
        year, month = int(year_s), int(month_s)
        if month < 1 or month > 12:
            raise ValueError
    except ValueError:
        raise AppError(422, "billing_period must be YYYY-MM.", "INVALID_PERIOD")

    created_count = 0
    skipped_count = 0
    with session(write=True) as con:
        leases = finance_repo.list_active_leases_for_billing(con)
        last_day = calendar.monthrange(year, month)[1]
        for l in leases:
            if finance_repo.has_monthly_rent_invoice(con, l["id"], bp):
                skipped_count += 1
                continue
            due_day = min(int(l["billing_day"] or 1), last_day)
            due_iso = date(year, month, due_day).isoformat()
            ino = finance_repo.next_invoice_no(con)
            rent = round(float(l["monthly_rent_rm"]), 2)
            finance_repo.create_invoice(
                con,
                invoice_no=ino,
                property_id=l["property_id"],
                unit_id=l["unit_id"],
                lease_id=l["id"],
                charge_type="rent",
                billing_period=bp,
                due_date=due_iso,
                subtotal_rm=rent,
                late_interest_rm=0.0,
                waived_rm=0.0,
                total_rm=rent,
                notes=f"Automated monthly rent ({bp})",
                created_by=actor["id"],
            )
            created_count += 1
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="monthly_invoices_generated",
            resource_type="invoice",
            detail_redacted=f"period={bp} created={created_count} skipped={skipped_count}",
            ip=ip,
        )
    return {"billing_period": bp, "created_count": created_count, "skipped_count": skipped_count}


def apply_late_interest(invoice_id: int, rate_pct: float, actor: dict, ip: str = "") -> dict:
    rate = float(rate_pct)
    if rate <= 0 or rate > 10.0:
        raise AppError(422, "rate_pct must be between 0.01 and 10.0.", "INVALID_RATE")
    with session(write=True) as con:
        inv = finance_repo.get_invoice(con, invoice_id)
        if not inv:
            raise AppError(404, "Invoice not found.", "NOT_FOUND")
        if inv["status"] in ("paid", "void"):
            raise AppError(409, "Cannot apply late interest to a paid or void invoice.", "INVALID_STATE")
        bal = round(max(0.0, float(inv["total_rm"]) - float(inv["paid_rm"])), 2)
        if bal <= 0:
            raise AppError(409, "Invoice has no unpaid balance.", "ZERO_BALANCE")
        if date.fromisoformat(inv["due_date"]) >= date.today():
            raise AppError(422, "Invoice is not overdue yet.", "NOT_OVERDUE")

        interest_add = round(bal * (rate / 100.0), 2)
        new_late = round(float(inv["late_interest_rm"]) + interest_add, 2)
        new_total = round(max(0.0, float(inv["subtotal_rm"]) + new_late - float(inv["waived_rm"])), 2)
        new_status = _compute_status(new_total, float(inv["paid_rm"]), inv["status"])
        finance_repo.update_invoice_amounts(
            con,
            invoice_id,
            late_interest_rm=new_late,
            waived_rm=float(inv["waived_rm"]),
            total_rm=new_total,
            paid_rm=float(inv["paid_rm"]),
            status=new_status,
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="late_interest_applied",
            resource_type="invoice",
            resource_id=invoice_id,
            detail_redacted=f"added_rm={interest_add:.2f}",
            ip=ip,
        )
    return get_invoice_detail(invoice_id)


def record_payment(invoice_id: int, data: dict, actor: dict, ip: str = "") -> dict:
    amount = round(float(data.get("amount_rm") or 0.0), 2)
    if amount <= 0:
        raise AppError(422, "Payment amount_rm must be greater than RM 0.", "INVALID_AMOUNT")
    method = (data.get("method") or "bank_transfer").strip().lower()
    if method not in PAYMENT_METHODS:
        raise AppError(422, "Invalid payment method.", "INVALID_METHOD")
    paid_at = (data.get("paid_at") or date.today().isoformat()).strip()
    try:
        date.fromisoformat(paid_at)
    except ValueError:
        raise AppError(422, "paid_at must be YYYY-MM-DD.", "INVALID_DATE")
    idemp = security.sanitize_cell(data.get("idempotency_key", ""))[:80]

    with session(write=True) as con:
        if idemp:
            existing_pmt = finance_repo.get_payment_by_idempotency(con, idemp)
            if existing_pmt:
                detail = get_invoice_detail(existing_pmt["invoice_id"])
                detail["idempotent_replay"] = True
                return detail

        inv = finance_repo.get_invoice(con, invoice_id)
        if not inv:
            raise AppError(404, "Invoice not found.", "NOT_FOUND")
        if inv["status"] == "void":
            raise AppError(409, "Cannot record payment on a void invoice.", "INVOICE_VOID")

        remaining = round(float(inv["total_rm"]) - float(inv["paid_rm"]), 2)
        if amount > remaining + 0.005:
            raise AppError(
                422,
                f"Payment RM {amount:.2f} exceeds remaining balance RM {remaining:.2f}.",
                "OVERPAYMENT_BLOCKED",
            )

        rcp = finance_repo.next_receipt_no(con)
        finance_repo.insert_payment(
            con,
            receipt_no=rcp,
            invoice_id=invoice_id,
            amount_rm=amount,
            method=method,
            reference_no=security.sanitize_cell(data.get("reference_no", "")),
            idempotency_key=idemp,
            paid_at=paid_at,
            recorded_by=actor["id"],
        )
        new_paid = round(float(inv["paid_rm"]) + amount, 2)
        new_status = _compute_status(float(inv["total_rm"]), new_paid, inv["status"])
        finance_repo.update_invoice_amounts(
            con,
            invoice_id,
            late_interest_rm=float(inv["late_interest_rm"]),
            waived_rm=float(inv["waived_rm"]),
            total_rm=float(inv["total_rm"]),
            paid_rm=new_paid,
            status=new_status,
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="payment_recorded",
            resource_type="invoice",
            resource_id=invoice_id,
            detail_redacted=f"receipt={rcp} rm={amount:.2f} method={method}",
            ip=ip,
        )
    detail = get_invoice_detail(invoice_id)
    detail["idempotent_replay"] = False
    return detail


def get_arrears_aging() -> dict:
    today_dt = date.today()
    metrics = finance_repo.get_finance_metrics(today_dt.isoformat())
    all_open = finance_repo.list_invoices()
    overdue_items: list[dict] = []
    for inv in all_open:
        if inv["status"] not in ("unpaid", "partial"):
            continue
        bal = round(max(0.0, float(inv["total_rm"]) - float(inv["paid_rm"])), 2)
        if bal <= 0:
            continue
        days_over = (today_dt - date.fromisoformat(inv["due_date"])).days
        if days_over > 0:
            bucket = (
                "1-30d" if days_over <= 30 else
                "31-60d" if days_over <= 60 else
                "61-90d" if days_over <= 90 else
                "90+d"
            )
            overdue_items.append({**inv, "balance_rm": bal, "days_overdue": days_over, "bucket": bucket})
    overdue_items.sort(key=lambda x: x["days_overdue"], reverse=True)
    return {
        "summary": metrics,
        "overdue_invoices": overdue_items,
    }
