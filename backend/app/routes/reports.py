"""Board pack exports, 30-day executive brief, and SHA-256 backup endpoints."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, Request, Response

from routes.deps import client_ip, require_roles, require_user
from services import alerts_service, backup_service, pdf_studio, reports_service

router = APIRouter(tags=["reports"])
_REPORT_READERS = ("super_admin", "pmo_manager", "finance_officer")


@router.get("/api/reports/board-pack.xlsx")
def download_board_pack(_: dict = Depends(require_roles(*_REPORT_READERS))) -> Response:
    xlsx_bytes = reports_service.export_board_pack_xlsx()
    filename = f"Glenmarie_Board_Pack_{date.today().isoformat()}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/api/reports/board-pack.docx")
def download_board_pack_docx(
    lang: str = Query(default="en", pattern="^(en|ms)$"),
    _: dict = Depends(require_roles(*_REPORT_READERS)),
) -> Response:
    docx_bytes, filename = reports_service.export_board_pack_docx(lang=lang)
    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/api/reports/board-pack.pdf")
def download_board_pack_pdf(_: dict = Depends(require_roles(*_REPORT_READERS))) -> Response:
    pdf_bytes, filename = pdf_studio.render_board_pack_pdf()
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/api/reports/invoices/{invoice_id}/pdf")
def download_invoice_pdf(
    invoice_id: int,
    _: dict = Depends(require_roles(*_REPORT_READERS, "leasing_officer")),
) -> Response:
    pdf_bytes, filename = pdf_studio.render_invoice_pdf(invoice_id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/api/reports/leases/{lease_id}/settlement.pdf")
def download_settlement_pdf(
    lease_id: int,
    lang: str = Query(default="en", pattern="^(en|ms)$"),
    _: dict = Depends(require_roles(*_REPORT_READERS, "leasing_officer")),
) -> Response:
    pdf_bytes, filename = pdf_studio.render_deposit_settlement_pdf(lease_id, lang=lang)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/api/alerts/feed")
def get_alerts_feed(user: dict = Depends(require_user)) -> dict:
    return alerts_service.get_proactive_alerts(user)


@router.get("/api/reports/executive-brief")
def executive_brief(
    lang: str = Query(default="en", pattern="^(en|ms)$"),
    _: dict = Depends(require_roles(*_REPORT_READERS, "leasing_officer")),
) -> dict:
    return reports_service.generate_executive_brief(lang=lang)


@router.get("/api/admin/backups/status")
def backup_scheduler_status(_: dict = Depends(require_roles("super_admin", "pmo_manager"))) -> dict:
    return {"status": backup_service.get_scheduler_status()}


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
