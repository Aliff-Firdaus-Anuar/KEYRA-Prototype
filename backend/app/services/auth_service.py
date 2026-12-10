"""Authentication, 6-role RBAC, step-up re-authentication, and audited PDPA PII reveal."""
from __future__ import annotations

import re
import time

import config
from db.connection import session
from repositories import audit_repo, users_repo
from services import event_bus, security
from services.errors import AppError

ROLES = (
    "super_admin",
    "pmo_manager",
    "leasing_officer",
    "maintenance_tech",
    "finance_officer",
    "front_desk",
)
DEPARTMENTS = (
    "management", "pmo", "leasing", "maintenance", "finance", "front_desk",
    "general", "hr", "sales", "it", "project",
)
PII_REVEAL_ROLES = frozenset({"super_admin", "pmo_manager", "leasing_officer", "finance_officer"})

SESSION_TTL_SECONDS = 8 * 3600
REAUTH_TTL_SECONDS = 15 * 60
MAX_LOGIN_FAILURES = 5
LOCKOUT_SECONDS = 5 * 60

_EMAIL_RE = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$")
_USERNAME_RE = re.compile(r"^[a-z0-9._%+-]+$")


def normalize_company_email(raw: str) -> str:
    """Resolve bare username (e.g. 'nurul.huda') to '@<allowed_domain>' cleanly."""
    cleaned = (raw or "").strip().lower()
    if cleaned and "@" not in cleaned and _USERNAME_RE.fullmatch(cleaned):
        domain = config.get_allowed_domain() or "glenmarieproperties.com"
        return f"{cleaned}@{domain}"
    return cleaned


def _clean_email(raw: str) -> str:
    email = normalize_company_email(raw)
    if not email or len(email) > 254 or not _EMAIL_RE.fullmatch(email):
        raise AppError(422, "Enter a valid company email address.", "INVALID_EMAIL")
    allowed = config.get_allowed_domain()
    if allowed and not email.endswith("@" + allowed):
        raise AppError(403, f"Only @{allowed} company email addresses are permitted.", "DOMAIN_NOT_ALLOWED")
    return email


def validate_password_strength(password: str, *, label: str = "Password") -> None:
    """Enforce >=8 chars with letter, number, and special character (@, !, #, $, etc.)."""
    pw = password or ""
    has_len = len(pw) >= 8
    has_letter = bool(re.search(r"[A-Za-z]", pw))
    has_digit = bool(re.search(r"\d", pw))
    has_special = bool(re.search(r"[^A-Za-z0-9\s]", pw))
    if not (has_len and has_letter and has_digit and has_special):
        raise AppError(
            422,
            f"{label} must be at least 8 characters and include a letter, a number, and a special character (e.g. @, !, #, $).",
            "WEAK_PASSWORD",
        )


def signup(email: str, name: str, password: str, ip: str = "") -> dict:
    clean_email = _clean_email(email)
    clean_name = " ".join((name or "").split())
    if len(clean_name) < 2 or len(clean_name) > 100:
        raise AppError(422, "Name must be between 2 and 100 characters.", "INVALID_NAME")
    validate_password_strength(password, label="Password")

    pw_hash = security.hash_password(password)
    with session(write=True) as con:
        existing = users_repo.get_by_email_with_hash(con, clean_email)
        if existing:
            raise AppError(409, "An account with this email already exists.", "EMAIL_EXISTS")
        # Always force lowest non-privileged role and pending status on signup.
        uid = users_repo.create_user(
            con,
            email=clean_email,
            name=clean_name,
            password_hash=pw_hash,
            role="front_desk",
            department="front_desk",
            status="pending",
        )
        audit_repo.record_audit(
            con,
            actor_id=uid,
            actor_email=clean_email,
            action="signup_requested",
            resource_type="user",
            resource_id=uid,
            detail_redacted="status=pending",
            ip=ip,
        )
        user = users_repo.get_by_id(con, uid)
    return user


def login(email: str, password: str, ip: str = "", user_agent: str = "") -> tuple[str, str, dict]:
    clean_email = normalize_company_email(email)
    if not clean_email or not password:
        raise AppError(401, "Invalid email or password.", "INVALID_CREDENTIALS")

    now = time.time()
    err: AppError | None = None
    raw_token = ""
    csrf_token = ""
    public_user: dict = {}

    with session(write=True) as con:
        user_row = users_repo.get_by_email_with_hash(con, clean_email)
        if not user_row:
            audit_repo.record_audit(
                con,
                actor_id=None,
                actor_email=clean_email,
                action="sign_in",
                resource_type="session",
                detail_redacted="unknown_email",
                result="fail",
                ip=ip,
            )
            err = AppError(401, "Invalid email or password.", "INVALID_CREDENTIALS")
        else:
            flags = users_repo.get_account_flags(con, user_row["id"])
            locked_until = flags.get("locked_until")
            if locked_until and locked_until > now:
                remaining = int(locked_until - now) + 1
                err = AppError(429, f"Account temporarily locked. Try again in {remaining}s.", "ACCOUNT_LOCKED")
            elif not security.verify_password(password, user_row["password_hash"]):
                attempts = int(flags.get("failed_attempts") or 0) + 1
                new_lock = now + LOCKOUT_SECONDS if attempts >= MAX_LOGIN_FAILURES else None
                users_repo.set_failed_attempts(con, user_row["id"], attempts, new_lock)
                audit_repo.record_audit(
                    con,
                    actor_id=user_row["id"],
                    actor_email=clean_email,
                    action="sign_in",
                    resource_type="session",
                    detail_redacted=f"bad_password attempts={attempts}",
                    result="fail",
                    ip=ip,
                )
                if new_lock:
                    err = AppError(429, "Too many failed sign-in attempts. Locked for 5 minutes.", "ACCOUNT_LOCKED")
                else:
                    err = AppError(401, "Invalid email or password.", "INVALID_CREDENTIALS")
            elif user_row["status"] == "pending":
                err = AppError(403, "Your account is awaiting administrator approval.", "ACCOUNT_PENDING")
            elif user_row["status"] != "active":
                err = AppError(403, "This account has been disabled.", "ACCOUNT_DISABLED")
            else:
                users_repo.clear_failed_attempts(con, user_row["id"])
                users_repo.touch_last_login(con, user_row["id"])

                raw_token = security.new_token()
                csrf_token = security.new_token()
                users_repo.create_session(
                    con,
                    token_hash=security.hash_token(raw_token),
                    user_id=user_row["id"],
                    csrf_token=csrf_token,
                    ip=ip,
                    user_agent=user_agent,
                    expires_at=now + SESSION_TTL_SECONDS,
                )
                audit_repo.record_audit(
                    con,
                    actor_id=user_row["id"],
                    actor_email=clean_email,
                    action="sign_in",
                    resource_type="session",
                    detail_redacted=f"role={user_row['role']}",
                    ip=ip,
                )
                public_user = users_repo.get_by_id(con, user_row["id"]) or {}

    if err is not None:
        event_bus.publish("security_event", {"kind": "sign_in_failed", "code": err.code})
        raise err
    event_bus.publish("staff_sign_in", {"user_id": public_user.get("id"), "department": public_user.get("department")})
    return raw_token, csrf_token, public_user


def resolve_session_user(raw_token: str) -> dict | None:
    """Resolve an active session cookie token through the repository layer."""
    if not raw_token:
        return None
    return users_repo.get_session_with_user(security.hash_token(raw_token))


def logout(raw_token: str, actor: dict, ip: str = "") -> None:
    if not raw_token:
        return
    token_hash = security.hash_token(raw_token)
    with session(write=True) as con:
        users_repo.revoke_session(con, token_hash)
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="sign_out",
            resource_type="session",
            ip=ip,
        )


def reauth(raw_token: str, actor: dict, password: str, ip: str = "") -> float:
    failed = False
    ts = 0.0
    with session(write=True) as con:
        row = users_repo.get_by_email_with_hash(con, actor["email"])
        if not row or not security.verify_password(password or "", row["password_hash"]):
            audit_repo.record_audit(
                con,
                actor_id=actor["id"],
                actor_email=actor["email"],
                action="admin_reauth",
                resource_type="session",
                result="fail",
                ip=ip,
            )
            failed = True
        else:
            ts = users_repo.touch_session_reauth(con, security.hash_token(raw_token))
            audit_repo.record_audit(
                con,
                actor_id=actor["id"],
                actor_email=actor["email"],
                action="admin_reauth",
                resource_type="session",
                ip=ip,
            )
    if failed:
        raise AppError(401, "Password verification failed.", "INVALID_PASSWORD")
    return ts


def approve_user(admin: dict, target_id: int, role: str, department: str, ip: str = "") -> dict:
    if role not in ROLES or department not in DEPARTMENTS:
        raise AppError(422, "Invalid role or department.", "INVALID_ROLE")
    with session(write=True) as con:
        target = users_repo.get_by_id(con, target_id)
        if not target:
            raise AppError(404, "User not found.", "NOT_FOUND")
        users_repo.update_user_approval(
            con, user_id=target_id, role=role, department=department, approved_by=admin["id"]
        )
        audit_repo.record_audit(
            con,
            actor_id=admin["id"],
            actor_email=admin["email"],
            action="user_approved",
            resource_type="user",
            resource_id=target_id,
            detail_redacted=f"role={role} department={department}",
            ip=ip,
        )
        return users_repo.get_by_id(con, target_id)


def update_user_role(admin: dict, target_id: int, role: str, department: str, ip: str = "") -> dict:
    if role not in ROLES or department not in DEPARTMENTS:
        raise AppError(422, "Invalid role or department.", "INVALID_ROLE")
    with session(write=True) as con:
        target = users_repo.get_by_id(con, target_id)
        if not target:
            raise AppError(404, "User not found.", "NOT_FOUND")
        if target_id == admin["id"] and role != "super_admin":
            raise AppError(400, "Cannot remove your own super_admin role.", "SELF_DEMOTE_BLOCKED")
        users_repo.update_user_role_dept(con, user_id=target_id, role=role, department=department)
        audit_repo.record_audit(
            con,
            actor_id=admin["id"],
            actor_email=admin["email"],
            action="user_role_changed",
            resource_type="user",
            resource_id=target_id,
            detail_redacted=f"role={role} department={department}",
            ip=ip,
        )
        return users_repo.get_by_id(con, target_id)


def set_user_status(admin: dict, target_id: int, status: str, ip: str = "") -> dict:
    if status not in ("active", "disabled"):
        raise AppError(422, "Status must be active or disabled.", "INVALID_STATUS")
    with session(write=True) as con:
        target = users_repo.get_by_id(con, target_id)
        if not target:
            raise AppError(404, "User not found.", "NOT_FOUND")
        if target_id == admin["id"] and status == "disabled":
            raise AppError(400, "Cannot disable your own active admin account.", "SELF_DISABLE_BLOCKED")
        users_repo.update_user_status(con, user_id=target_id, status=status)
        if status == "disabled":
            users_repo.revoke_all_user_sessions(con, target_id)
        audit_repo.record_audit(
            con,
            actor_id=admin["id"],
            actor_email=admin["email"],
            action="user_status_changed",
            resource_type="user",
            resource_id=target_id,
            detail_redacted=f"status={status}",
            ip=ip,
        )
        return users_repo.get_by_id(con, target_id)


def admin_set_user_password(admin: dict, target_id: int, new_password: str, ip: str = "") -> dict:
    """Admin Console: set another user's password and revoke their sessions (step-up handled at route)."""
    validate_password_strength(new_password, label="New password")
    pw_hash = security.hash_password(new_password)
    with session(write=True) as con:
        target = users_repo.get_by_id(con, target_id)
        if not target:
            raise AppError(404, "User not found.", "NOT_FOUND")
        if target_id == admin["id"]:
            raise AppError(400, "Use your profile security settings to change your own password.", "SELF_PASSWORD_BLOCKED")
        users_repo.update_user_password(con, user_id=target_id, password_hash=pw_hash)
        users_repo.revoke_all_user_sessions(con, target_id)
        audit_repo.record_audit(
            con,
            actor_id=admin["id"],
            actor_email=admin["email"],
            action="admin_password_changed",
            resource_type="user",
            resource_id=target_id,
            detail_redacted=f"target_user_id={target_id}",
            ip=ip,
        )
        return users_repo.get_by_id(con, target_id)


def appoint_admin(
    admin: dict,
    *,
    email: str,
    name: str = "",
    job_title: str = "System Administrator",
    password: str = "",
    reset_password_if_exists: bool = True,
    ip: str = "",
) -> dict:
    """Create or promote a @glenmarieproperties.com Super Admin (default password Admin@12345)."""
    clean_email = _clean_email(email)
    raw_pw = (password or "").strip() or config.get_admin_default_password()
    validate_password_strength(raw_pw, label="Admin password")
    pw_hash = security.hash_password(raw_pw)
    clean_title = security.sanitize_cell(job_title or "System Administrator").strip()[:80] or "System Administrator"

    with session(write=True) as con:
        existing = users_repo.get_by_email_with_hash(con, clean_email)
        created = existing is None
        if existing is None:
            fallback_name = clean_email.split("@", 1)[0].replace(".", " ").replace("_", " ").title()
            clean_name = " ".join((name or fallback_name).split())[:100]
            if len(clean_name) < 2:
                raise AppError(422, "Name must be at least 2 characters.", "INVALID_NAME")
            target_id = users_repo.create_user(
                con,
                email=clean_email,
                name=clean_name,
                password_hash=pw_hash,
                role="super_admin",
                department="management",
                status="active",
                job_title=clean_title,
                approved_by=admin["id"],
            )
        else:
            target_id = int(existing["id"])
            users_repo.update_user_role_dept(con, user_id=target_id, role="super_admin", department="management")
            if existing["status"] != "active":
                users_repo.update_user_status(con, user_id=target_id, status="active")
            if reset_password_if_exists:
                users_repo.update_user_password(con, user_id=target_id, password_hash=pw_hash)
            users_repo.clear_failed_attempts(con, target_id)

        audit_repo.record_audit(
            con,
            actor_id=admin["id"],
            actor_email=admin["email"],
            action="admin_appointed",
            resource_type="user",
            resource_id=target_id,
            detail_redacted=f"target={clean_email} created={created} role=super_admin",
            ip=ip,
        )
        fresh = users_repo.get_by_id(con, target_id)

    event_bus.publish("security_event", {"kind": "admin_appointed", "target": clean_email})
    return {"user": fresh, "created": created}


def change_password(actor: dict, current_password: str, new_password: str, ip: str = "") -> None:
    """Allow authenticated user to rotate their own password safely."""
    validate_password_strength(new_password, label="New password")
    pw_hash = security.hash_password(new_password)
    with session(write=True) as con:
        row = users_repo.get_by_email_with_hash(con, actor["email"])
        if not row or not security.verify_password(current_password or "", row["password_hash"]):
            raise AppError(401, "Current password is incorrect.", "INVALID_PASSWORD")
        users_repo.update_user_password(con, user_id=actor["id"], password_hash=pw_hash)
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="password_changed",
            resource_type="user",
            resource_id=actor["id"],
            detail_redacted="self_service=1",
            ip=ip,
        )


def reveal_pii(actor: dict, resource_type: str, resource_id: int, field: str, reason: str, ip: str = "") -> dict:
    if actor["role"] not in PII_REVEAL_ROLES:
        raise AppError(403, "Your role is not permitted to reveal protected PII.", "FORBIDDEN")
    clean_reason = " ".join((reason or "").split())
    if len(clean_reason) < 4:
        raise AppError(422, "Provide an operational reason (at least 4 characters) for PDPA audit.", "REASON_REQUIRED")

    allowed_fields = {
        "owner": {"id_number": "id_number_enc", "bank_account": "bank_account_enc"},
        "tenant": {"id_number": "id_number_enc"},
    }
    if resource_type not in allowed_fields or field not in allowed_fields[resource_type]:
        raise AppError(422, "Unsupported PII resource or field.", "INVALID_FIELD")

    table = "owners" if resource_type == "owner" else "tenants"
    col = allowed_fields[resource_type][field]
    with session(write=True) as con:
        row = con.execute(f"SELECT id, {col} AS enc_val FROM {table} WHERE id = ?", (resource_id,)).fetchone()
        if not row:
            raise AppError(404, "Record not found.", "NOT_FOUND")
        plaintext = security.decrypt_pii(row["enc_val"] or "")
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="pii_revealed",
            resource_type=resource_type,
            resource_id=resource_id,
            detail_redacted=f"field={field} reason={clean_reason[:120]}",
            ip=ip,
        )
    return {"resource_type": resource_type, "resource_id": resource_id, "field": field, "value": plaintext}


def list_users() -> list[dict]:
    return users_repo.list_users()


def list_audit(limit: int = 100) -> list[dict]:
    return audit_repo.list_audit(limit=limit)
