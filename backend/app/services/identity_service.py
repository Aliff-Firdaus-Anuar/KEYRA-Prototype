"""@glenmarieproperties.com Identity Auto-Detection, Staff Profile & Activity History service."""
from __future__ import annotations

import threading
import time
import sqlite3
from collections import defaultdict, deque

import config
from db.connection import session
from repositories import audit_repo, users_repo
from services import auth_service, avatar_service, event_bus, security
from services.errors import AppError
from services.rag import rag_service

_RATE_LOCK = threading.Lock()
_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)
_PREVIEW_LIMIT = 30
_PREVIEW_WINDOW_SEC = 60.0


def _check_preview_rate(ip: str) -> None:
    key = ip or "unknown"
    now = time.time()
    cutoff = now - _PREVIEW_WINDOW_SEC
    with _RATE_LOCK:
        dq = _RATE_BUCKETS[key]
        while dq and dq[0] < cutoff:
            dq.popleft()
        if len(dq) >= _PREVIEW_LIMIT:
            raise AppError(429, "Too many directory lookup requests. Please wait a minute.", "RATE_LIMITED")
        dq.append(now)


def directory_preview(username_or_email: str, *, ip: str = "") -> dict:
    """Resolve an active @glenmarieproperties.com staff profile summary by username or email."""
    _check_preview_rate(ip)
    raw = (username_or_email or "").strip().lower()
    if len(raw) < 2:
        return {"detected": False}
    normalized = auth_service.normalize_company_email(raw)
    allowed_domain = config.get_allowed_domain() or "glenmarieproperties.com"
    if not normalized.endswith(f"@{allowed_domain}"):
        return {"detected": False}
    profile = users_repo.get_directory_preview_by_email(normalized)
    if not profile:
        return {"detected": False}
    return {
        "detected": True,
        "profile": profile,
    }


def get_my_profile(actor: dict) -> dict:
    with session() as con:
        fresh = users_repo.get_by_id(con, actor["id"])
    if not fresh:
        raise AppError(404, "Staff user not found.", "NOT_FOUND")
    activity = audit_repo.list_audit_for_actor(actor["id"], limit=30)
    return {
        "profile": fresh,
        "activity": activity,
    }


def update_my_profile(
    actor: dict,
    *,
    name: str = "",
    department: str = "",
    job_title: str,
    office_location: str,
    phone: str,
    ip: str = "",
) -> dict:
    clean_name = " ".join(security.sanitize_cell(name).split())[:100] if name.strip() else ""
    if name.strip() and len(clean_name) < 2:
        raise AppError(422, "Name must be at least 2 characters.", "INVALID_NAME")
    clean_dept = department.strip().lower()
    if clean_dept and clean_dept not in rag_service.DEPARTMENTS:
        raise AppError(422, "Invalid department selection.", "INVALID_DEPARTMENT")
    clean_title = security.sanitize_cell(job_title).strip()[:80]
    clean_office = security.sanitize_cell(office_location).strip()[:120]
    if clean_office and clean_office not in users_repo.OFFICE_LOCATIONS:
        raise AppError(
            422,
            "Office location must be one of Wisma DRB-Hicom - Level 1 to Level 6.",
            "INVALID_OFFICE_LOCATION",
        )
    clean_phone = security.sanitize_cell(phone).strip()[:40]
    try:
        return _apply_profile_update(
            actor, clean_name, clean_dept, clean_title, clean_office, clean_phone, ip
        )
    except sqlite3.IntegrityError as exc:
        raise AppError(
            422,
            "That department is not available on this server yet. Please contact the Admin.",
            "PROFILE_CONSTRAINT",
        ) from exc


def _apply_profile_update(
    actor: dict,
    clean_name: str,
    clean_dept: str,
    clean_title: str,
    clean_office: str,
    clean_phone: str,
    ip: str,
) -> dict:
    with session(write=True) as con:
        users_repo.update_user_profile(
            con,
            actor["id"],
            name=clean_name or None,
            department=clean_dept or None,
            job_title=clean_title,
            office_location=clean_office,
            phone=clean_phone,
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="profile_updated",
            resource_type="user",
            resource_id=actor["id"],
            detail_redacted=f"dept={clean_dept or actor.get('department', '')} office={clean_office[:40]}",
            ip=ip,
        )
        fresh = users_repo.get_by_id(con, actor["id"])
    event_bus.publish("profile_updated", {"user_id": actor["id"]})
    return {"profile": fresh}


def update_my_avatar(actor: dict, content: bytes, ip: str = "") -> dict:
    """Store a validated, re-encoded profile photo and clear any cached copy."""
    avatar_service.save_avatar(actor["id"], content)
    updated_at = time.time()
    with session(write=True) as con:
        users_repo.set_avatar_updated_at(con, actor["id"], updated_at)
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="avatar_updated",
            resource_type="user",
            resource_id=actor["id"],
            detail_redacted=f"bytes={len(content)}",
            ip=ip,
        )
    event_bus.publish("profile_updated", {"user_id": actor["id"], "avatar": True})
    return {"avatar_updated_at": updated_at}


def remove_my_avatar(actor: dict, ip: str = "") -> dict:
    avatar_service.delete_avatar(actor["id"])
    with session(write=True) as con:
        users_repo.set_avatar_updated_at(con, actor["id"], None)
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="avatar_removed",
            resource_type="user",
            resource_id=actor["id"],
            ip=ip,
        )
    event_bus.publish("profile_updated", {"user_id": actor["id"], "avatar": True})
    return {"avatar_updated_at": None}
