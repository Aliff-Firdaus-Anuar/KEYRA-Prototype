"""Clean idempotent production bootstrapper (KEYRA_MODE=production) without synthetic demo data."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import config
from db.connection import session
from db.schema import init_db
from repositories import audit_repo, users_repo, workspaces_repo
from services import auth_service, security
from services.errors import AppError

_FORBIDDEN_DEMO_PASSWORD = "Glenmarie#2026"


def bootstrap_production(
    *,
    admin_email: str | None = None,
    admin_name: str | None = None,
    admin_password: str | None = None,
) -> dict:
    """Initialize clean storage, SQLite schema, department workspaces, and optional Super Admin."""
    config.ensure_storage()
    init_db()
    workspaces_repo.ensure_default_workspaces()
    workspaces_count = len(workspaces_repo.list_workspaces())

    with session() as con:
        existing_admin = con.execute(
            "SELECT id, email FROM users WHERE role = 'super_admin' ORDER BY id ASC LIMIT 1"
        ).fetchone()
    if existing_admin:
        return {
            "mode": config.get_app_mode(),
            "created_admin": False,
            "admin_email": existing_admin["email"],
            "workspaces_initialized": workspaces_count,
            "needs_admin_bootstrap": False,
        }

    raw_pw = admin_password if admin_password is not None else os.environ.get("KEYRA_BOOTSTRAP_ADMIN_PASSWORD", "")
    if not raw_pw:
        return {
            "mode": config.get_app_mode(),
            "created_admin": False,
            "workspaces_initialized": workspaces_count,
            "needs_admin_bootstrap": True,
        }

    if len(raw_pw) < 12 or raw_pw == _FORBIDDEN_DEMO_PASSWORD:
        raise AppError(
            422,
            "Production bootstrap password must be at least 12 characters and must not match the demo password.",
            "WEAK_BOOTSTRAP_PASSWORD",
        )

    raw_email = admin_email or os.environ.get("KEYRA_BOOTSTRAP_ADMIN_EMAIL", "").strip() or f"admin@{config.get_allowed_domain()}"
    clean_email = auth_service._clean_email(raw_email)
    clean_name = " ".join((admin_name or os.environ.get("KEYRA_BOOTSTRAP_ADMIN_NAME", "Glenmarie Super Admin")).split())[:100]

    pw_hash = security.hash_password(raw_pw)
    with session(write=True) as con:
        existing_user = users_repo.get_by_email_with_hash(con, clean_email)
        if existing_user:
            raise AppError(409, f"User {clean_email} already exists without super_admin role.", "EMAIL_EXISTS")
        uid = users_repo.create_user(
            con,
            email=clean_email,
            name=clean_name,
            password_hash=pw_hash,
            role="super_admin",
            department="management",
            status="active",
            job_title="System Administrator",
            office_location="Glenmarie HQ - Executive Suite",
        )
        audit_repo.record_audit(
            con,
            actor_id=uid,
            actor_email=clean_email,
            action="production_bootstrap",
            resource_type="system",
            resource_id=uid,
            detail_redacted="mode=production clean_init=1",
            ip="127.0.0.1",
        )

    return {
        "mode": config.get_app_mode(),
        "created_admin": True,
        "admin_email": clean_email,
        "workspaces_initialized": workspaces_count,
        "needs_admin_bootstrap": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Bootstrap KEYRA V3 clean production database.")
    parser.add_argument("--email", default=None, help="Super Admin email (@glenmarieproperties.com)")
    parser.add_argument("--name", default=None, help="Super Admin display name")
    parser.add_argument("--password", default=None, help="Strong password (>= 12 chars) or set KEYRA_BOOTSTRAP_ADMIN_PASSWORD")
    args = parser.parse_args()

    result = bootstrap_production(admin_email=args.email, admin_name=args.name, admin_password=args.password)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
