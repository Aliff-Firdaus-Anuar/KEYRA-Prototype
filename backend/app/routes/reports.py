"""Board pack exports, 30-day executive brief, and SHA-256 backup endpoints."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, Request, Response

from routes.deps import client_ip, require_roles
from services import backup_service, reports_service

router = APIRouter(tags=["reports"])
_REPORT_READERS = ("super_admin", "pmo_manager", "finance_officer")


@router.get("/api/reports/board-pack.xlsx")
def download_board_pack(_: dict = Depends(require_roles(*_REPORT_READERS))) -> Response:
    xlsx_bytes = reports_service.export_board_pack_xlsx()
    filename = f"Glenmarie_Board_Pack_{date.today().isoformat()}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/api/reports/executive-brief")
def executive_brief(
    lang: str = Query(default="en", pattern="^(en|ms)$"),
    _: dict = Depends(require_roles(*_REPORT_READERS, "leasing_officer")),
) -> dict:
    return reports_service.generate_executive_brief(lang=lang)


@router.get("/api/admin/backups")
def list_backups(_: dict = Depends(require_roles("super_admin"))) -> dict:
    return {"backups": backup_service.list_backups()}


@router.post("/api/admin/backups", status_code=201)
def create_backup(
    request: Request,
    admin: dict = Depends(require_roles("super_admin")),
) -> dict:
    return {"backup": backup_service.create_backup(admin, ip=client_ip(request))}


@router.post("/api/admin/backups/{filename}/verify")
def verify_backup(filename: str, _: dict = Depends(require_roles("super_admin"))) -> dict:
    return backup_service.verify_backup(filename)
