"""Operations desk HTTP routes: renovation permits, facility bookings, and parking/access passes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from routes.deps import client_ip, require_roles, require_user
from services import operations_service

router = APIRouter(prefix="/api/operations", tags=["operations"])
_MANAGERS = ("super_admin", "pmo_manager")
_OPS_STAFF = ("super_admin", "pmo_manager", "front_desk")


class PermitCreateIn(BaseModel):
    unit_id: int = Field(gt=0)
    lease_id: int | None = Field(default=None, gt=0)
    contractor_name: str = Field(min_length=1, max_length=140)
    contractor_ic: str = Field(default="", max_length=40)
    scope_summary: str = Field(min_length=1, max_length=500)
    hacking_hours: str = Field(default="09:00-17:00 Mon-Fri", max_length=80)
    start_date: str = Field(min_length=10, max_length=10)
    end_date: str = Field(min_length=10, max_length=10)
    notes: str = Field(default="", max_length=500)


class PermitStepIn(BaseModel):
    step_status: str = Field(min_length=3, max_length=30)
    notes: str | None = Field(default=None, max_length=500)


class PermitViolationIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


class FacilityCreateIn(BaseModel):
    property_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=100)
    facility_type: str = Field(default="other", max_length=40)
    hourly_rate_rm: float = Field(default=0.0, ge=0.0)
    deposit_rm: float = Field(default=0.0, ge=0.0)
    max_capacity: int = Field(default=10, ge=1)


class BookingCreateIn(BaseModel):
    facility_id: int = Field(gt=0)
    unit_id: int | None = Field(default=None, gt=0)
    booked_by_name: str = Field(min_length=1, max_length=120)
    start_at: str = Field(min_length=16, max_length=30)
    end_at: str = Field(min_length=16, max_length=30)
    visitor_pass_count: int = Field(default=0, ge=0)
    notes: str = Field(default="", max_length=300)


class BookingStatusIn(BaseModel):
    status: str = Field(pattern="^(confirmed|cancelled|completed)$")


class PassCreateIn(BaseModel):
    property_id: int = Field(gt=0)
    unit_id: int | None = Field(default=None, gt=0)
    pass_type: str = Field(min_length=3, max_length=30)
    holder_name: str = Field(min_length=1, max_length=120)
    vehicle_plate: str = Field(default="", max_length=24)
    card_uid: str = Field(default="", max_length=40)
    kwh_used: float = Field(default=0.0, ge=0.0)
    notes: str = Field(default="", max_length=300)


@router.get("/permits")
def list_permits(
    unit_id: int | None = Query(default=None, gt=0),
    step_status: str | None = Query(default=None),
    _: dict = Depends(require_user),
) -> dict:
    return {"permits": operations_service.list_permits(unit_id=unit_id, step_status=step_status)}


@router.post("/permits", status_code=201)
def create_permit(
    payload: PermitCreateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_OPS_STAFF)),
) -> dict:
    return {"permit": operations_service.create_permit(payload.model_dump(), actor, ip=client_ip(request))}


@router.patch("/permits/{permit_id}/step")
def advance_permit_step(
    permit_id: int,
    payload: PermitStepIn,
    request: Request,
    actor: dict = Depends(require_roles(*_MANAGERS, "front_desk")),
) -> dict:
    return {
        "permit": operations_service.advance_permit_step(
            permit_id, payload.step_status, payload.notes, actor, ip=client_ip(request)
        )
    }


@router.post("/permits/{permit_id}/violation")
def log_permit_violation(
    permit_id: int,
    payload: PermitViolationIn,
    request: Request,
    actor: dict = Depends(require_roles(*_MANAGERS)),
) -> dict:
    return {"permit": operations_service.record_permit_violation(permit_id, payload.reason, actor, ip=client_ip(request))}


@router.get("/facilities")
def list_facilities(property_id: int | None = Query(default=None, gt=0), _: dict = Depends(require_user)) -> dict:
    return {"facilities": operations_service.list_facilities(property_id=property_id)}


@router.post("/facilities", status_code=201)
def create_facility(
    payload: FacilityCreateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_MANAGERS)),
) -> dict:
    return {"facility": operations_service.create_facility(payload.model_dump(), actor, ip=client_ip(request))}


@router.get("/bookings")
def list_bookings(
    facility_id: int | None = Query(default=None, gt=0),
    status: str | None = Query(default=None),
    _: dict = Depends(require_user),
) -> dict:
    return {"bookings": operations_service.list_bookings(facility_id=facility_id, status=status)}


@router.post("/bookings", status_code=201)
def create_booking(
    payload: BookingCreateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_OPS_STAFF)),
) -> dict:
    return {"booking": operations_service.create_booking(payload.model_dump(), actor, ip=client_ip(request))}


@router.patch("/bookings/{booking_id}/status")
def update_booking_status(
    booking_id: int,
    payload: BookingStatusIn,
    request: Request,
    actor: dict = Depends(require_roles(*_OPS_STAFF)),
) -> dict:
    return {"booking": operations_service.update_booking_status(booking_id, payload.status, actor, ip=client_ip(request))}


@router.get("/passes")
def list_passes(
    property_id: int | None = Query(default=None, gt=0),
    unit_id: int | None = Query(default=None, gt=0),
    pass_type: str | None = Query(default=None),
    _: dict = Depends(require_user),
) -> dict:
    return {"passes": operations_service.list_passes(property_id=property_id, unit_id=unit_id, pass_type=pass_type)}


@router.post("/passes", status_code=201)
def issue_pass(
    payload: PassCreateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_OPS_STAFF)),
) -> dict:
    return {"pass": operations_service.issue_pass(payload.model_dump(), actor, ip=client_ip(request))}


@router.post("/passes/{pass_id}/report-lost")
def report_pass_lost(
    pass_id: int,
    request: Request,
    actor: dict = Depends(require_roles(*_OPS_STAFF)),
) -> dict:
    return {"pass": operations_service.report_pass_lost(pass_id, actor, ip=client_ip(request))}
