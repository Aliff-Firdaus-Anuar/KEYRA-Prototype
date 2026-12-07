"""Tenants, Leases, Onboarding Checklists, Deposit Ledger & Lifecycle Alerts HTTP routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from routes.deps import client_ip, require_roles, require_stepup, require_user
from services import leasing_service

router = APIRouter(tags=["leasing"])
_LEASING_EDITORS = ("super_admin", "pmo_manager", "leasing_officer")
_DEPOSIT_READERS = ("super_admin", "pmo_manager", "leasing_officer", "finance_officer", "front_desk")
_DEPOSIT_WRITERS = ("super_admin", "finance_officer")


class TenantCreateIn(BaseModel):
    full_name: str = Field(min_length=1, max_length=120)
    company_name: str = Field(default="", max_length=120)
    tenant_type: str = Field(default="individual")
    id_number: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=40)
    emergency_contact: str = Field(default="", max_length=120)
    pdpa_consent: bool = Field(default=True)


class TenantUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)
    company_name: str | None = Field(default=None, max_length=120)
    tenant_type: str | None = None
    id_number: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=40)
    emergency_contact: str | None = Field(default=None, max_length=120)
    status: str | None = None


class LeaseCreateIn(BaseModel):
    lease_no: str = Field(default="", max_length=50)
    unit_id: int = Field(gt=0)
    tenant_id: int = Field(gt=0)
    start_date: str = Field(min_length=10, max_length=10)
    end_date: str = Field(min_length=10, max_length=10)
    monthly_rent_rm: float = Field(gt=0)
    service_charge_rm: float = Field(default=0.0, ge=0.0)
    security_deposit_rm: float | None = Field(default=None, ge=0.0)
    utility_deposit_rm: float | None = Field(default=None, ge=0.0)
    billing_day: int = Field(default=1, ge=1, le=28)
    sublet_allowed: bool = Field(default=False)


class LeaseUpdateIn(BaseModel):
    end_date: str | None = Field(default=None, min_length=10, max_length=10)
    monthly_rent_rm: float | None = Field(default=None, gt=0)
    service_charge_rm: float | None = Field(default=None, ge=0.0)
    sublet_allowed: bool | None = None
    status: str | None = None


class ChecklistToggleIn(BaseModel):
    is_done: bool
    notes: str | None = Field(default=None, max_length=300)


class NoticeCreateIn(BaseModel):
    notice_type: str = Field(min_length=3, max_length=40)
    notice_date: str = Field(min_length=10, max_length=10)
    effective_date: str = Field(min_length=10, max_length=10)
    move_out_inspection_at: str = Field(default="", max_length=40)
    notes: str = Field(default="", max_length=500)


class DepositEntryIn(BaseModel):
    deposit_type: str = Field(min_length=3, max_length=20)
    entry_type: str = Field(min_length=3, max_length=20)
    amount_rm: float = Field(gt=0)
    description: str = Field(default="", max_length=300)


@router.get("/api/tenants")
def list_tenants(search: str = Query(default="", max_length=80), _: dict = Depends(require_user)) -> dict:
    return {"tenants": leasing_service.list_tenants(search=search)}


@router.post("/api/tenants", status_code=201)
def create_tenant(
    payload: TenantCreateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_LEASING_EDITORS)),
) -> dict:
    return {"tenant": leasing_service.create_tenant(payload.model_dump(), actor, ip=client_ip(request))}


@router.patch("/api/tenants/{tenant_id}")
def update_tenant(
    tenant_id: int,
    payload: TenantUpdateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_LEASING_EDITORS)),
) -> dict:
    return {
        "tenant": leasing_service.update_tenant(
            tenant_id, payload.model_dump(exclude_unset=True), actor, ip=client_ip(request)
        )
    }


@router.get("/api/leases")
def list_leases(
    status: str | None = Query(default=None),
    property_id: int | None = Query(default=None, gt=0),
    _: dict = Depends(require_user),
) -> dict:
    return {"leases": leasing_service.list_leases(status=status, property_id=property_id)}


@router.get("/api/leases/alerts")
def lease_alerts(_: dict = Depends(require_user)) -> dict:
    return leasing_service.get_lifecycle_alerts()


@router.post("/api/leases", status_code=201)
def create_lease(
    payload: LeaseCreateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_LEASING_EDITORS)),
) -> dict:
    return leasing_service.create_lease(payload.model_dump(), actor, ip=client_ip(request))


@router.get("/api/leases/{lease_id}")
def get_lease(lease_id: int, _: dict = Depends(require_user)) -> dict:
    return leasing_service.get_lease_detail(lease_id)


@router.patch("/api/leases/{lease_id}")
def update_lease(
    lease_id: int,
    payload: LeaseUpdateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_LEASING_EDITORS)),
) -> dict:
    return leasing_service.update_lease(
        lease_id, payload.model_dump(exclude_unset=True), actor, ip=client_ip(request)
    )


@router.patch("/api/leases/{lease_id}/checklists/{step_id}")
def toggle_checklist(
    lease_id: int,
    step_id: int,
    payload: ChecklistToggleIn,
    request: Request,
    actor: dict = Depends(require_roles(*_LEASING_EDITORS)),
) -> dict:
    step = leasing_service.toggle_checklist_step(
        lease_id, step_id, payload.is_done, payload.notes, actor, ip=client_ip(request)
    )
    return {"step": step}


@router.get("/api/leases/{lease_id}/notices")
def list_notices(lease_id: int, _: dict = Depends(require_user)) -> dict:
    return {"notices": leasing_service.get_lease_detail(lease_id)["notices"]}


@router.post("/api/leases/{lease_id}/notices", status_code=201)
def create_notice(
    lease_id: int,
    payload: NoticeCreateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_LEASING_EDITORS)),
) -> dict:
    notice = leasing_service.create_notice(lease_id, payload.model_dump(), actor, ip=client_ip(request))
    return {"notice": notice}


@router.get("/api/leases/{lease_id}/deposits")
def list_deposits(lease_id: int, _: dict = Depends(require_roles(*_DEPOSIT_READERS))) -> dict:
    detail = leasing_service.get_lease_detail(lease_id)
    return {"deposits": detail["deposits"], "deposit_balance": detail["deposit_balance"]}


@router.post("/api/leases/{lease_id}/deposits", status_code=201)
def add_deposit_entry(
    lease_id: int,
    payload: DepositEntryIn,
    request: Request,
    actor: dict = Depends(require_roles(*_DEPOSIT_WRITERS)),
) -> dict:
    if payload.entry_type in ("deduction", "refund", "forfeit"):
        require_stepup(request, actor)
    return leasing_service.record_deposit_entry(lease_id, payload.model_dump(), actor, ip=client_ip(request))
