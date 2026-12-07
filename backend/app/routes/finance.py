"""Finance ledger HTTP endpoints: invoices, monthly billing, idempotent payments, arrears aging."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from routes.deps import client_ip, require_roles
from services import finance_service

router = APIRouter(prefix="/api/finance", tags=["finance"])
_FINANCE_READERS = ("super_admin", "pmo_manager", "finance_officer", "front_desk", "leasing_officer")
_FINANCE_WRITERS = ("super_admin", "finance_officer")


class InvoiceCreateIn(BaseModel):
    unit_id: int = Field(gt=0)
    lease_id: int | None = Field(default=None, gt=0)
    charge_type: str = Field(min_length=2, max_length=30)
    billing_period: str = Field(default="", max_length=7)
    due_date: str = Field(min_length=10, max_length=10)
    subtotal_rm: float = Field(gt=0)
    notes: str = Field(default="", max_length=300)


class MonthlyBillingIn(BaseModel):
    billing_period: str = Field(min_length=7, max_length=7)


class LateInterestIn(BaseModel):
    rate_pct: float = Field(default=1.5, gt=0.0, le=10.0)


class PaymentCreateIn(BaseModel):
    amount_rm: float = Field(gt=0)
    method: str = Field(default="bank_transfer")
    reference_no: str = Field(default="", max_length=80)
    idempotency_key: str = Field(default="", max_length=80)
    paid_at: str = Field(default="", max_length=10)


@router.get("/invoices")
def list_invoices(
    status: str | None = Query(default=None),
    unit_id: int | None = Query(default=None, gt=0),
    billing_period: str | None = Query(default=None, max_length=7),
    _: dict = Depends(require_roles(*_FINANCE_READERS)),
) -> dict:
    return {
        "invoices": finance_service.list_invoices(
            status=status, unit_id=unit_id, billing_period=billing_period
        )
    }


@router.get("/invoices/{invoice_id}")
def get_invoice(invoice_id: int, _: dict = Depends(require_roles(*_FINANCE_READERS))) -> dict:
    return finance_service.get_invoice_detail(invoice_id)


@router.post("/invoices", status_code=201)
def create_invoice(
    payload: InvoiceCreateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_FINANCE_WRITERS)),
) -> dict:
    return finance_service.create_invoice(payload.model_dump(), actor, ip=client_ip(request))


@router.post("/invoices/generate-monthly", status_code=201)
def generate_monthly(
    payload: MonthlyBillingIn,
    request: Request,
    actor: dict = Depends(require_roles(*_FINANCE_WRITERS)),
) -> dict:
    return finance_service.generate_monthly_rent_invoices(
        payload.billing_period, actor, ip=client_ip(request)
    )


@router.post("/invoices/{invoice_id}/late-interest")
def apply_late_interest(
    invoice_id: int,
    payload: LateInterestIn,
    request: Request,
    actor: dict = Depends(require_roles(*_FINANCE_WRITERS)),
) -> dict:
    return finance_service.apply_late_interest(
        invoice_id, payload.rate_pct, actor, ip=client_ip(request)
    )


@router.post("/invoices/{invoice_id}/payments", status_code=201)
def record_payment(
    invoice_id: int,
    payload: PaymentCreateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_FINANCE_WRITERS)),
) -> dict:
    return finance_service.record_payment(
        invoice_id, payload.model_dump(), actor, ip=client_ip(request)
    )


@router.get("/arrears")
def get_arrears(_: dict = Depends(require_roles(*_FINANCE_READERS))) -> dict:
    return finance_service.get_arrears_aging()
