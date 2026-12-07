"""Public sandboxed Tenant QR Portal endpoints & Front Desk visitor pre-registration management."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from pydantic import BaseModel, Field

from routes.deps import client_ip, require_roles
from services import portal_service

router = APIRouter(tags=["portal"])
_VISITOR_STAFF = ("super_admin", "pmo_manager", "front_desk")


class VisitorPreRegIn(BaseModel):
    unit_code: str = Field(min_length=1, max_length=24)
    visitor_name: str = Field(min_length=2, max_length=100)
    vehicle_plate: str = Field(default="", max_length=24)
    visit_date: str = Field(min_length=10, max_length=10)
    purpose: str = Field(default="visitor", max_length=40)


class VisitorStatusIn(BaseModel):
    status: str = Field(pattern="^(expected|checked_in|checked_out|cancelled)$")


@router.post("/api/public/report-defect", status_code=201)
async def public_report_defect(
    request: Request,
    unit_code: str = Form(...),
    category: str = Form(default="general"),
    urgency: str = Form(default="normal"),
    title: str = Form(...),
    description: str = Form(default=""),
    reporter_name: str = Form(default="Tenant"),
    reporter_phone: str = Form(default=""),
    photo: UploadFile | None = File(default=None),
) -> dict:
    photo_bytes = await photo.read() if photo is not None else None
    photo_name = photo.filename if photo is not None else None
    return portal_service.submit_public_defect(
        unit_code=unit_code,
        category=category,
        urgency=urgency,
        title=title,
        description=description,
        reporter_name=reporter_name,
        reporter_phone=reporter_phone,
        photo_bytes=photo_bytes if photo_bytes else None,
        photo_filename=photo_name,
        ip=client_ip(request),
    )


@router.post("/api/public/visitor-prereg", status_code=201)
def public_visitor_prereg(payload: VisitorPreRegIn, request: Request) -> dict:
    return portal_service.submit_public_visitor(
        unit_code=payload.unit_code,
        visitor_name=payload.visitor_name,
        vehicle_plate=payload.vehicle_plate,
        visit_date=payload.visit_date,
        purpose=payload.purpose,
        ip=client_ip(request),
    )


@router.get("/api/operations/visitors")
def list_visitors(
    status: str | None = Query(default=None),
    _: dict = Depends(require_roles(*_VISITOR_STAFF)),
) -> dict:
    return {"visitors": portal_service.list_visitors(status=status)}


@router.patch("/api/operations/visitors/{visitor_id}/status")
def update_visitor_status(
    visitor_id: int,
    payload: VisitorStatusIn,
    request: Request,
    actor: dict = Depends(require_roles(*_VISITOR_STAFF)),
) -> dict:
    return {"visitor": portal_service.update_visitor_status(visitor_id, payload.status, actor, ip=client_ip(request))}
