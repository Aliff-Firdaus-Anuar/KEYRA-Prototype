"""Microsoft Entra ID OAuth2 (OIDC + PKCE) and read-only Microsoft Graph metadata sync."""
from __future__ import annotations

import base64
import hashlib
import secrets
import threading
import time
from urllib.parse import urlencode

import httpx

import config
from db.connection import session
from repositories import audit_repo, users_repo
from services import auth_service, event_bus, security, tasks_service
from services.errors import AppError

_STATE_LOCK = threading.Lock()
_PENDING_STATES: dict[str, dict] = {}
_STATE_TTL_SEC = 600.0
_MAX_PENDING_STATES = 256

_GRAPH_LOCK = threading.Lock()
_GRAPH_TOKENS: dict[str, dict] = {}

_OAUTH_SCOPES = "openid profile email User.Read Mail.ReadBasic Calendars.Read"


def sanitize_next_path(raw: str) -> str:
    """Allow only internal relative paths to prevent open-redirect vulnerabilities."""
    cleaned = (raw or "").strip()
    if cleaned.startswith("/") and not cleaned.startswith("//"):
        return cleaned
    return "/dashboard"


def clear_graph_token(session_token_hash: str) -> None:
    if not session_token_hash:
        return
    with _GRAPH_LOCK:
        _GRAPH_TOKENS.pop(session_token_hash, None)


def _store_graph_token(session_token_hash: str, access_token: str, expires_in: int) -> None:
    if not session_token_hash or not access_token:
        return
    ttl = max(60, min(int(expires_in or 3600), 86400))
    with _GRAPH_LOCK:
        _GRAPH_TOKENS[session_token_hash] = {
            "access_token": access_token,
            "expires_at": time.time() + ttl - 30,
        }


def _get_graph_token(session_token: str) -> str | None:
    if not session_token:
        return None
    token_hash = security.hash_token(session_token)
    now = time.time()
    with _GRAPH_LOCK:
        entry = _GRAPH_TOKENS.get(token_hash)
        if not entry:
            return None
        if float(entry.get("expires_at") or 0) <= now:
            _GRAPH_TOKENS.pop(token_hash, None)
            return None
        return str(entry.get("access_token") or "") or None


def _pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:96]
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def _save_state(state: str, *, code_verifier: str, next_path: str) -> None:
    now = time.time()
    with _STATE_LOCK:
        expired = [k for k, v in _PENDING_STATES.items() if now - float(v.get("created_at") or 0) > _STATE_TTL_SEC]
        for k in expired:
            _PENDING_STATES.pop(k, None)
        while len(_PENDING_STATES) >= _MAX_PENDING_STATES:
            oldest = next(iter(_PENDING_STATES))
            _PENDING_STATES.pop(oldest, None)
        _PENDING_STATES[state] = {
            "code_verifier": code_verifier,
            "next_path": next_path,
            "created_at": now,
        }


def _consume_state(state: str) -> dict:
    now = time.time()
    with _STATE_LOCK:
        entry = _PENDING_STATES.pop(state, None)
    if not entry or (now - float(entry.get("created_at") or 0)) > _STATE_TTL_SEC:
        raise AppError(400, "Invalid or expired Microsoft SSO state token.", "INVALID_SSO_STATE")
    return entry


def build_authorize_url(next_path: str = "/dashboard") -> tuple[str, str]:
    """Generate Entra ID OAuth2 + PKCE authorization redirect URL and state."""
    cfg = config.get_microsoft_sso_config()
    if not cfg["configured"]:
        raise AppError(
            503,
            "Microsoft Entra ID SSO is not yet configured. See docs/MICROSOFT_365_SETUP.md.",
            "SSO_NOT_CONFIGURED",
        )
    safe_next = sanitize_next_path(next_path)
    state = secrets.token_urlsafe(24)
    verifier, challenge = _pkce_pair()
    _save_state(state, code_verifier=verifier, next_path=safe_next)

    params = {
        "client_id": cfg["client_id"],
        "response_type": "code",
        "redirect_uri": cfg["redirect_uri"],
        "response_mode": "query",
        "scope": _OAUTH_SCOPES,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "domain_hint": cfg["allowed_domain"],
    }
    base = f"https://login.microsoftonline.com/{cfg['tenant_id']}/oauth2/v2.0/authorize"
    return f"{base}?{urlencode(params)}", state


def _exchange_code_for_token(code: str, code_verifier: str, cfg: dict) -> dict:
    token_url = f"https://login.microsoftonline.com/{cfg['tenant_id']}/oauth2/v2.0/token"
    payload = {
        "client_id": cfg["client_id"],
        "client_secret": config.get_microsoft_sso_secret(),
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": cfg["redirect_uri"],
        "code_verifier": code_verifier,
        "scope": _OAUTH_SCOPES,
    }
    try:
        resp = httpx.post(token_url, data=payload, timeout=10.0)
    except httpx.HTTPError as exc:
        raise AppError(502, f"Unable to reach Microsoft Entra token endpoint: {exc}", "SSO_EXCHANGE_FAILED") from exc
    if resp.status_code >= 400:
        raise AppError(401, "Microsoft SSO token exchange failed.", "SSO_TOKEN_REJECTED")
    data = resp.json()
    if not data.get("access_token"):
        raise AppError(401, "Microsoft Entra response missing access token.", "SSO_TOKEN_INVALID")
    return data


def _fetch_graph_profile(access_token: str) -> dict:
    url = "https://graph.microsoft.com/v1.0/me?$select=displayName,mail,userPrincipalName,jobTitle,department,officeLocation,businessPhones"
    try:
        resp = httpx.get(url, headers={"Authorization": f"Bearer {access_token}"}, timeout=10.0)
    except httpx.HTTPError as exc:
        raise AppError(502, f"Unable to reach Microsoft Graph profile API: {exc}", "GRAPH_UNREACHABLE") from exc
    if resp.status_code >= 400:
        raise AppError(401, "Microsoft Graph profile lookup failed.", "GRAPH_REJECTED")
    return resp.json()


def complete_oauth_callback(code: str, state: str, *, ip: str = "", user_agent: str = "") -> dict:
    """Validate OAuth2 callback, verify company domain, sync profile metadata, and issue KEYRA session."""
    cfg = config.get_microsoft_sso_config()
    if not cfg["configured"]:
        raise AppError(503, "Microsoft Entra ID SSO is not configured.", "SSO_NOT_CONFIGURED")
    if not code:
        raise AppError(400, "Missing authorization code from Microsoft Entra ID.", "MISSING_SSO_CODE")

    state_entry = _consume_state(state)
    token_data = _exchange_code_for_token(code, state_entry["code_verifier"], cfg)
    access_token = str(token_data["access_token"])
    expires_in = int(token_data.get("expires_in") or 3600)

    graph_me = _fetch_graph_profile(access_token)
    raw_email = (graph_me.get("mail") or graph_me.get("userPrincipalName") or "").strip().lower()
    clean_email = auth_service._clean_email(raw_email)

    display_name = security.sanitize_cell(str(graph_me.get("displayName") or clean_email.split("@")[0])).strip()[:100]
    job_title = security.sanitize_cell(str(graph_me.get("jobTitle") or "")).strip()[:80]
    office_location = security.sanitize_cell(str(graph_me.get("officeLocation") or "")).strip()[:120]
    if office_location not in users_repo.OFFICE_LOCATIONS:
        office_location = ""
    phones = graph_me.get("businessPhones") or []
    phone = security.sanitize_cell(str(phones[0] if isinstance(phones, list) and phones else "")).strip()[:40]

    now = time.time()
    with session(write=True) as con:
        existing = users_repo.get_by_email_with_hash(con, clean_email)
        if not existing:
            uid = users_repo.create_user(
                con,
                email=clean_email,
                name=display_name,
                password_hash=security.hash_password(secrets.token_urlsafe(32)),
                role="front_desk",
                department="front_desk",
                status="pending",
                job_title=job_title,
                office_location=office_location,
                phone=phone,
            )
            audit_repo.record_audit(
                con,
                actor_id=uid,
                actor_email=clean_email,
                action="microsoft_sso_signup_requested",
                resource_type="user",
                resource_id=uid,
                detail_redacted="status=pending via_entra=1",
                ip=ip,
            )
            return {"outcome": "pending", "redirect": "/login?sso_notice=pending_approval"}

        if existing["status"] == "pending":
            return {"outcome": "pending", "redirect": "/login?sso_notice=pending_approval"}
        if existing["status"] != "active":
            return {"outcome": "disabled", "redirect": "/login?sso_error=account_disabled"}

        users_repo.update_user_profile(
            con,
            existing["id"],
            job_title=job_title or existing.get("job_title") or "",
            office_location=office_location or existing.get("office_location") or "",
            phone=phone or existing.get("phone") or "",
        )
        users_repo.clear_failed_attempts(con, existing["id"])
        users_repo.touch_last_login(con, existing["id"])

        raw_token = security.new_token()
        csrf_token = security.new_token()
        token_hash = security.hash_token(raw_token)
        users_repo.create_session(
            con,
            token_hash=token_hash,
            user_id=existing["id"],
            csrf_token=csrf_token,
            ip=ip,
            user_agent=user_agent,
            expires_at=now + auth_service.SESSION_TTL_SECONDS,
        )
        audit_repo.record_audit(
            con,
            actor_id=existing["id"],
            actor_email=clean_email,
            action="microsoft_sso_sign_in",
            resource_type="session",
            detail_redacted=f"role={existing['role']}",
            ip=ip,
        )
        public_user = users_repo.get_by_id(con, existing["id"]) or {}

    _store_graph_token(token_hash, access_token, expires_in)
    event_bus.publish("staff_sign_in", {"user_id": public_user.get("id"), "department": public_user.get("department")})
    return {
        "outcome": "signed_in",
        "raw_token": raw_token,
        "csrf_token": csrf_token,
        "next_path": state_entry["next_path"],
        "user": public_user,
    }


def get_outlook_summary(session_token: str, actor: dict) -> dict:
    """Return read-only Outlook unread & calendar event summary (never touching message bodies)."""
    task_bundle = tasks_service.list_tasks_with_reminders()
    summary = task_bundle["summary"]
    local_meetings = [t for t in task_bundle["tasks"] if t["has_meeting"] and t["status"] != "done"][:5]

    sso_cfg = config.get_microsoft_sso_config()
    graph_token = _get_graph_token(session_token)

    base = {
        "mode": "local_ics_ready",
        "sso_configured": sso_cfg["configured"],
        "allowed_domain": sso_cfg["allowed_domain"],
        "unread_count": None,
        "overdue_tasks": summary["overdue_count"],
        "upcoming_meetings": summary["upcoming_meetings_count"],
        "calendar_events": [
            {
                "subject": m["title"],
                "start": m["meeting_at"] or m["due_date"],
                "location": m.get("meeting_link") or f"Glenmarie ({m.get('unit_code') or 'HQ'})",
                "is_online": "teams.microsoft.com" in (m.get("meeting_link") or "").lower(),
            }
            for m in local_meetings
        ],
    }
    if not graph_token:
        return base

    headers = {"Authorization": f"Bearer {graph_token}"}
    try:
        inbox_resp = httpx.get(
            "https://graph.microsoft.com/v1.0/me/mailFolders/inbox?$select=unreadItemCount,totalItemCount",
            headers=headers,
            timeout=6.0,
        )
        if inbox_resp.status_code == 200:
            base["unread_count"] = int(inbox_resp.json().get("unreadItemCount") or 0)
            base["mode"] = "graph_live"

        cal_resp = httpx.get(
            "https://graph.microsoft.com/v1.0/me/events?$top=5&$select=subject,start,location,isOnlineMeeting&$orderby=start/dateTime",
            headers=headers,
            timeout=6.0,
        )
        if cal_resp.status_code == 200:
            items = cal_resp.json().get("value") or []
            base["calendar_events"] = [
                {
                    "subject": security.sanitize_cell(str(ev.get("subject") or "Meeting"))[:160],
                    "start": str((ev.get("start") or {}).get("dateTime") or ""),
                    "location": security.sanitize_cell(str((ev.get("location") or {}).get("displayName") or ""))[:120],
                    "is_online": bool(ev.get("isOnlineMeeting")),
                }
                for ev in items
            ]
            base["upcoming_meetings"] = len(items)
            base["mode"] = "graph_live"
    except httpx.HTTPError:
        # Graph transient errors safely degrade to local KEYRA schedule telemetry.
        pass
    return base
