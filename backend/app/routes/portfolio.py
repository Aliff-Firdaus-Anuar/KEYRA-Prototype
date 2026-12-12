"""Portfolio, Units, Unit 360°, Owners, Dashboard Summary & Rent-Roll Import HTTP routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile
from pydantic import BaseModel, Field

from routes.deps import client_ip, require_roles, require_stepup, require_user
from services import portfolio_service

router = APIRouter(tags=["portfolio"])
_PORTFOLIO_EDITORS = ("super_admin", "pmo_manager", "leasing_officer")


class PropertyCreateIn(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=120)
    property_type: str = Field(default="commercial")
    address: str = Field(default="", max_length=300)
    city: str = Field(default="Shah Alam", max_length=80)
    total_floors: int = Field(default=1, ge=1, le=200)
    management_fee_rate: float = Field(default=0.0, ge=0.0)


class PropertyUpdateIn(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    property_type: str | None = None
    address: str | None = Field(default=None, max_length=300)
    city: str | None = Field(default=None, max_length=80)
    total_floors: int | None = Field(default=None, ge=1, le=200)
    management_fee_rate: float | None = Field(default=None, ge=0.0)
    status: str | None = None


class OwnerCreateIn(BaseModel):
    full_name: str = Field(min_length=1, max_length=120)
    entity_type: str = Field(default="individual")
    id_number: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=40)
    bank_name: str = Field(default="", max_length=80)
    bank_account: str = Field(default="", max_length=40)


class OwnerUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)
    entity_type: str | None = None
    id_number: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=40)
    bank_name: str | None = Field(default=None, max_length=80)
    bank_account: str | None = Field(default=None, max_length=40)


class UnitCreateIn(BaseModel):
    property_id: int = Field(gt=0)
    owner_id: int | None = Field(default=None, gt=0)
    unit_code: str = Field(min_length=1, max_length=40)
    floor: str = Field(default="", max_length=30)
    zone: str = Field(default="", max_length=40)
    category: str = Field(default="commercial", max_length=40)
    sqft: float = Field(default=0.0, ge=0.0)
    base_rent_rm: float = Field(default=0.0, ge=0.0)
    service_charge_rm: float = Field(default=0.0, ge=0.0)
    occupancy_status: str = Field(default="vacant")
    notes: str = Field(default="", max_length=1000)


class UnitUpdateIn(BaseModel):
    owner_id: int | None = None
    unit_code: str | None = Field(default=None, max_length=40)
    floor: str | None = Field(default=None, max_length=30)
    zone: str | None = Field(default=None, max_length=40)
    category: str | None = Field(default=None, max_length=40)
    sqft: float | None = Field(default=None, ge=0.0)
    base_rent_rm: float | None = Field(default=None, ge=0.0)
    service_charge_rm: float | None = Field(default=None, ge=0.0)
    occupancy_status: str | None = None
    notes: str | None = Field(default=None, max_length=1000)


@router.get("/api/dashboard/summary")
def dashboard_summary(_: dict = Depends(require_user)) -> dict:
    return {"summary": portfolio_service.get_dashboard_summary()}


@router.get("/api/properties")
def list_properties(_: dict = Depends(require_user)) -> dict:
    return {"properties": portfolio_service.list_properties()}


@router.post("/api/properties", status_code=201)
def create_property(
    payload: PropertyCreateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_PORTFOLIO_EDITORS)),
) -> dict:
    return {"property": portfolio_service.create_property(payload.model_dump(), actor, ip=client_ip(request))}


@router.patch("/api/properties/{property_id}")
def update_property(
    property_id: int,
    payload: PropertyUpdateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_PORTFOLIO_EDITORS)),
) -> dict:
    return {
        "property": portfolio_service.update_property(
            property_id, payload.model_dump(exclude_unset=True), actor, ip=client_ip(request)
        )
    }


@router.delete("/api/properties/{property_id}", dependencies=[Depends(require_stepup)])
def delete_property(
    property_id: int,
    request: Request,
    actor: dict = Depends(require_roles("super_admin")),
) -> dict:
    return {"deleted": portfolio_service.delete_property(property_id, actor, ip=client_ip(request))}


@router.post("/api/properties/import")
async def import_rent_roll(
    request: Request,
    file: UploadFile = File(...),
    dry_run: bool = Form(default=True),
    actor: dict = Depends(require_roles("super_admin")),
) -> dict:
    content = await file.read()
    return portfolio_service.import_rent_roll(
        content, file.filename or "import.xlsx", actor, dry_run=dry_run, ip=client_ip(request)
    )


@router.get("/api/owners")
def list_owners(_: dict = Depends(require_user)) -> dict:
    return {"owners": portfolio_service.list_owners()}


@router.post("/api/owners", status_code=201)
def create_owner(
    payload: OwnerCreateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_PORTFOLIO_EDITORS)),
) -> dict:
    return {"owner": portfolio_service.create_owner(payload.model_dump(), actor, ip=client_ip(request))}


@router.patch("/api/owners/{owner_id}")
def update_owner(
    owner_id: int,
    payload: OwnerUpdateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_PORTFOLIO_EDITORS)),
) -> dict:
    return {
        "owner": portfolio_service.update_owner(
            owner_id, payload.model_dump(exclude_unset=True), actor, ip=client_ip(request)
        )
    }


@router.get("/api/units")
def list_units(
    property_id: int | None = Query(default=None, gt=0),
    occupancy_status: str | None = Query(default=None),
    search: str = Query(default="", max_length=80),
    _: dict = Depends(require_user),
) -> dict:
    return {
        "units": portfolio_service.list_units(
            property_id=property_id, occupancy_status=occupancy_status, search=search
        )
    }


@router.post("/api/units", status_code=201)
def create_unit(
    payload: UnitCreateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_PORTFOLIO_EDITORS)),
) -> dict:
    return {"unit": portfolio_service.create_unit(payload.model_dump(), actor, ip=client_ip(request))}


@router.patch("/api/units/{unit_id}")
def update_unit(
    unit_id: int,
    payload: UnitUpdateIn,
    request: Request,
    actor: dict = Depends(require_roles(*_PORTFOLIO_EDITORS)),
) -> dict:
    return {
        "unit": portfolio_service.update_unit(
            unit_id, payload.model_dump(exclude_unset=True), actor, ip=client_ip(request)
        )
    }


@router.delete("/api/units/{unit_id}", dependencies=[Depends(require_stepup)])
def delete_unit(
    unit_id: int,
    request: Request,
    actor: dict = Depends(require_roles("super_admin")),
) -> dict:
    return {"deleted": portfolio_service.delete_unit(unit_id, actor, ip=client_ip(request))}


@router.get("/api/units/{unit_id}/360")
def get_unit_360(unit_id: int, _: dict = Depends(require_user)) -> dict:
    return portfolio_service.get_unit_360(unit_id)


@router.get("/api/units/{unit_id}/portal-qr")
def get_unit_portal_qr(unit_id: int, request: Request, _: dict = Depends(require_user)) -> Response:
    png = portfolio_service.portal_qr_png(unit_id, str(request.base_url))
    return Response(content=png, media_type="image/png", headers={"Cache-Control": "private, max-age=300"})
