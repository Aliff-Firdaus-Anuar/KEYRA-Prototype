"""Power BI-style cross-filtering analytics endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from routes.deps import require_roles
from services import analytics_service

router = APIRouter(prefix="/api/analytics", tags=["analytics"])
_BI_READERS = ("super_admin", "pmo_manager", "finance_officer", "leasing_officer")


@router.get("/bi-dataset")
def get_bi_dataset(
    property_code: str | None = Query(default=None),
    occupancy_status: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    _: dict = Depends(require_roles(*_BI_READERS)),
) -> dict:
    return analytics_service.get_bi_dataset(
        property_code=property_code,
        occupancy_status=occupancy_status,
        severity=severity,
    )
