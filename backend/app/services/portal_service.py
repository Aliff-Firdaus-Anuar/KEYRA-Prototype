"""Sandboxed public Tenant QR Self-Service Portal (rate-limited, zero DB PII exposure)."""
from __future__ import annotations

import hashlib
import tempfile
import time
from collections import defaultdict
from datetime import date
from pathlib import Path

import config
from db.connection import session
from repositories import audit_repo, operations_repo, portfolio_repo
from services import maintenance_service, security
from services.errors import AppError

_RATE_BUCKETS: dict[str, list[float]] = defaultdict(list)
_WINDOW_SECONDS = 600.0
_MAX_PUBLIC_REQUESTS = 15

_PORTAL_ACTOR = {"id": None, "email": "tenant-qr-portal@local", "name": "Tenant QR Portal", "role": "front_desk", "department": "front_desk"}
_VISITOR_STATUSES = ("expected", "checked_in", "checked_out", "cancelled")


def _enforce_rate_limit(ip: str) -> None:
    key = ip or "local"
    now = time.time()
    recent = [ts for ts in _RATE_BUCKETS[key] if now - ts < _WINDOW_SECONDS]
    if len(recent) >= _MAX_PUBLIC_REQUESTS:
        raise AppError(429, "Too many public portal submissions. Please try again in a few minutes.", "RATE_LIMITED")
    recent.append(now)
    _RATE_BUCKETS[key] = recent


def _resolve_unit_public(unit_code: str) -> dict:
    clean_code = (unit_code or "").strip().upper()
    if not clean_code or len(clean_code) > 24:
        raise AppError(422, "Valid unit code is required (e.g. A-08-02).", "INVALID_UNIT")
    matches = portfolio_repo.list_units(search=clean_code)
    unit = next((u for u in matches if u["unit_code"].upper() == clean_code), None)
    if not unit:
        raise AppError(404, f"Unit '{clean_code}' was not found.", "UNIT_NOT_FOUND")
    return unit


def _validate_and_store_photo(content: bytes, filename: str) -> str:
    if len(content) > 5 * 1024 * 1024:
        raise AppError(422, "Photo must be under 5 MB.", "FILE_TOO_LARGE")
    is_jpeg = content[:3] == b"\xff\xd8\xff"
    is_png = content[:8] == b"\x89PNG\r\n\x1a\n"
    is_webp = content[:4] == b"RIFF" and content[8:12] == b"WEBP"
    if not (is_jpeg or is_png or is_webp):
        raise AppError(422, "Only valid JPEG, PNG, or WebP photos are accepted.", "INVALID_IMAGE")
    ext = ".jpg" if is_jpeg else ".png" if is_png else ".webp"
    config.ensure_storage()
    vault_dir = config.get_data_root() / "vault"
    sha = hashlib.sha256(content).hexdigest()[:12]
    target = vault_dir / f"portal_{sha}_{int(time.time())}{ext}"
    fd, tmp = tempfile.mkstemp(prefix=".pimg-", dir=vault_dir)
    try:
        import os

        with os.fdopen(fd, "wb") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, target)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return target.name


def submit_public_defect(
    *,
    unit_code: str,
    category: str,
    urgency: str,
    title: str,
    description: str,
    reporter_name: str,
    reporter_phone: str,
    photo_bytes: bytes | None = None,
    photo_filename: str | None = None,
    ip: str = "",
) -> dict:
    _enforce_rate_limit(ip)
    unit = _resolve_unit_public(unit_code)

    clean_title = security.sanitize_cell(title)[:120]
    if not clean_title:
        raise AppError(422, "Please describe the defect title.", "INVALID_TITLE")

    cat = (category or "general").strip().lower()
    if cat not in maintenance_service.TRADES:
        cat = "general"

    sev = (urgency or "normal").strip().lower()
    if sev not in maintenance_service.SEVERITIES:
        sev = "normal"

    photo_note = ""
    if photo_bytes:
        saved_name = _validate_and_store_photo(photo_bytes, photo_filename or "photo.jpg")
        photo_note = f" | Photo saved: {saved_name}"

    full_desc = (
        f"[Tenant QR Portal] Reporter: {security.sanitize_cell(reporter_name) or 'Tenant'} "
        f"({security.sanitize_cell(reporter_phone) or 'N/A'}) | {security.sanitize_cell(description)}{photo_note}"
    )

    wo_detail = maintenance_service.create_work_order(
        {
            "property_id": unit["property_id"],
            "unit_id": unit["id"],
            "category": cat,
            "severity": sev,
            "responsibility": "landlord",
            "title": clean_title,
            "description": full_desc,
            "estimated_cost_rm": 0.0,
        },
        _PORTAL_ACTOR,
        ip=ip,
    )
    wo = wo_detail["work_order"]

    return {
        "reference_no": wo["ticket_no"],
        "unit_code": unit["unit_code"],
        "severity": wo["severity"],
        "sla_hours": wo["sla_hours"],
        "status": wo["status"],
        "message": f"Ticket {wo['ticket_no']} logged with {wo['sla_hours']}h SLA. Emergency hotline: 03-5500 0001.",
    }


def submit_public_visitor(
    *,
    unit_code: str,
    visitor_name: str,
    vehicle_plate: str,
    visit_date: str,
    purpose: str = "visitor",
    ip: str = "",
) -> dict:
    _enforce_rate_limit(ip)
    unit = _resolve_unit_public(unit_code)

    clean_name = security.sanitize_cell(visitor_name)[:100]
    if not clean_name:
        raise AppError(422, "Visitor name is required.", "INVALID_NAME")
    clean_plate = security.sanitize_cell(vehicle_plate).upper()[:24]
    clean_purpose = security.sanitize_cell(purpose)[:40] or "visitor"
    try:
        vdate = date.fromisoformat((visit_date or "").strip()).isoformat()
    except ValueError:
        raise AppError(422, "visit_date must be YYYY-MM-DD.", "INVALID_DATE")

    with session(write=True) as con:
        ref = operations_repo.next_visitor_ref(con)
        operations_repo.insert_visitor_prereg(
            con,
            reference_no=ref,
            property_id=unit["property_id"],
            unit_id=unit["id"],
            unit_code=unit["unit_code"],
            visitor_name=clean_name,
            vehicle_plate=clean_plate,
            visit_date=vdate,
            purpose=clean_purpose,
        )
        audit_repo.record_audit(
            con,
            actor_id=None,
            actor_email="tenant-qr-portal@local",
            action="public_visitor_preregistered",
            resource_type="visitor_preregistration",
            detail_redacted=f"ref={ref} unit={unit['unit_code']} date={vdate}",
            ip=ip,
        )

    return {
        "reference_no": ref,
        "unit_code": unit["unit_code"],
        "visit_date": vdate,
        "status": "expected",
        "instructions": "Present ID at Main Guardhouse to collect a colour-coded Visitor Pass. Temporary overnight parking requires desk approval before 23:00.",
    }


def list_visitors(status: str | None = None) -> list[dict]:
    if status and status not in _VISITOR_STATUSES:
        raise AppError(422, "Invalid visitor status filter.", "INVALID_STATUS")
    return operations_repo.list_visitor_preregs(status=status)


def update_visitor_status(visitor_id: int, status: str, actor: dict, ip: str = "") -> dict:
    clean_status = (status or "").strip().lower()
    if clean_status not in _VISITOR_STATUSES:
        raise AppError(422, "Invalid visitor status.", "INVALID_STATUS")
    with session(write=True) as con:
        updated = operations_repo.update_visitor_prereg_status(con, visitor_id, clean_status)
        if not updated:
            raise AppError(404, "Visitor registration not found.", "NOT_FOUND")
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="visitor_status_updated",
            resource_type="visitor_preregistration",
            resource_id=visitor_id,
            detail_redacted=f"status={clean_status}",
            ip=ip,
        )
        return updated
