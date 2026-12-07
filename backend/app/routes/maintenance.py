"""Maintenance work orders, approved vendors, and preventive maintenance HTTP routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from routes.deps import client_ip, require_roles, require_user
from services import maintenance_service

router = APIRouter(tags=["maintenance"])
_MANAGERS = ("super_admin", "pmo_manager")
_WO_CREATORS = ("super_admin", "pmo_manager", "maintenance_tech", "front_desk")
_WO_UPDATERS = ("super_admin", "pmo_manager", "maintenance_tech")
_PM_RUNNERS = ("super_admin", "pmo_manager", "maintenance_tech")


class VendorCreateIn(BaseModel):
    company_name: str = Field(min_length=1, max_length=140)
    trade: str = Field(default="general")
    contact_person: str = Field(default="", max_length=100)
    hotline_24h: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=254)
    callout_fee_rm: float = Field(default=0.0, ge=0.0)
    sla_score_pct: float = Field(default=100.0, ge=0.0, le=100.0)
    is_approved: bool = Field(default=True)
    notes: str = Field(default="", max_length=500)


class VendorUpdateIn(BaseModel):
    company_name: str | None = Field(default=None, max_length=140)
    trade: str | None = None
    contact_person: str | None = Field(default=None, max_length=100)
    hotline_24h: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=254)
    callout_fee_rm: float | None = Field(default=None, ge=0.0)
    sla_score_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    is_approved: bool | None = None
    notes: str | None = Field(default=None, max_length=500)


class WorkOrderCreateIn(BaseModel):
    property_id: int = Field(gt=0)
    unit_id: int | None = Field(default=None, gt=0)
    vendor_id: int | None = Field(default=None, gt=0)
    assigned_to: int | None = Field(default=None, gt=0)
    category: str = Field(default="general")
    severity: str = Field(default="normal")
    responsibility: str = Field(default="landlord")
    title: str = Field(min_length=1, max_length=180)
    description: str = Field(default="", max_length=2000)
    estimated_cost_rm: float = Field(default=0.0, ge=0.0)


class WorkOrderUpdateIn(BaseModel):
    vendor_id: int | None = None
    assigned_to: int | None = None
    responsibility: str | None = None
    status: str | None = None
    actual_cost_rm: float | None = Field(default=None, ge=0.0)


class ApproveWorkOrderIn(BaseModel):
    note: str = Field(default="", max_length=300)


class CommentCreateIn(BaseModel):
    body: str = Field(min_length=1, max_length=1000)


class PmScheduleCreateIn(BaseModel):
    property_id: int = Field(gt=0)
    title: str = Field(min_length=1, max_length=160)
    category: str = Field(default="general")
    vendor_id: int | None = Field(default=None, gt=0)
    frequency: str = Field(min_length=3, max_length=20)
    next_due_at: str = Field(min_length=10, max_length=10)
    checklist: list[str] = Field(default_factory=list)


@router.get("/api/vendors")
def list_vendors(
    trade: str | None = Query(default=None),
    approved_only: bool = Query(default=False),
    _: dict = Depends(require_user),
) -> dict:
    return {"vendors": maintenance_service.list_vendors(trade=trade, approved_only=approved_only)}


@router.post("/api/vendors", status_code=201)
def create_vendor(
    payload: VendorCreateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_MANAGERS)),
) -> dict:
    return {"vendor": maintenance_service.create_vendor(payload.model_dump(), actor, ip=client_ip(request))}


@router.patch("/api/vendors/{vendor_id}")
def update_vendor(
    vendor_id: int,
    payload: VendorUpdateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_MANAGERS)),
) -> dict:
    return {
        "vendor": maintenance_service.update_vendor(
            vendor_id, payload.model_dump(exclude_unset=True), actor, ip=client_ip(request)
        )
    }


@router.get("/api/work-orders")
def list_work_orders(
    property_id: int | None = Query(default=None, gt=0),
    unit_id: int | None = Query(default=None, gt=0),
    status: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    _: dict = Depends(require_user),
) -> dict:
    return {
        "work_orders": maintenance_service.list_work_orders(
            property_id=property_id, unit_id=unit_id, status=status, severity=severity
        )
    }


@router.post("/api/work-orders", status_code=201)
def create_work_order(
    payload: WorkOrderCreateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_WO_CREATORS)),
) -> dict:
    return maintenance_service.create_work_order(payload.model_dump(), actor, ip=client_ip(request))


@router.get("/api/work-orders/{work_order_id}")
def get_work_order(work_order_id: int, _: dict = Depends(require_user)) -> dict:
    return maintenance_service.get_work_order_detail(work_order_id)


@router.patch("/api/work-orders/{work_order_id}")
def update_work_order(
    work_order_id: int,
    payload: WorkOrderUpdateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_WO_UPDATERS)),
) -> dict:
    return maintenance_service.update_work_order(
        work_order_id, payload.model_dump(exclude_unset=True), actor, ip=client_ip(request)
    )


@router.post("/api/work-orders/{work_order_id}/approve")
def approve_work_order(
    work_order_id: int,
    payload: ApproveWorkOrderIn,
    request: Request,
    actor: dict = Depends(require_roles(*_MANAGERS)),
) -> dict:
    return maintenance_service.approve_work_order(work_order_id, actor, note=payload.note, ip=client_ip(request))


@router.post("/api/work-orders/{work_order_id}/comments", status_code=201)
def add_comment(
    work_order_id: int,
    payload: CommentCreateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_WO_CREATORS)),
) -> dict:
    return maintenance_service.add_comment(work_order_id, payload.body, actor, ip=client_ip(request))


@router.get("/api/pm-schedules")
def list_pm_schedules(
    property_id: int | None = Query(default=None, gt=0),
    _: dict = Depends(require_user),
) -> dict:
    return {"pm_schedules": maintenance_service.list_pm_schedules(property_id=property_id)}


@router.post("/api/pm-schedules", status_code=201)
def create_pm_schedule(
    payload: PmScheduleCreateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_MANAGERS)),
) -> dict:
    return {"pm_schedule": maintenance_service.create_pm_schedule(payload.model_dump(), actor, ip=client_ip(request))}


@router.post("/api/pm-schedules/{pm_id}/spawn", status_code=201)
def spawn_pm_work_order(
    pm_id: int,
    request: Request,
    actor: dict = Depends(require_roles(*_PM_RUNNERS)),
) -> dict:
    return maintenance_service.spawn_work_order_from_pm(pm_id, actor, ip=client_ip(request))


@router.post("/api/pm-schedules/{pm_id}/complete")
def complete_pm_cycle(
    pm_id: int,
    request: Request,
    actor: dict = Depends(require_roles(*_PM_RUNNERS)),
) -> dict:
    return {"pm_schedule": maintenance_service.complete_pm_cycle(pm_id, actor, ip=client_ip(request))}
