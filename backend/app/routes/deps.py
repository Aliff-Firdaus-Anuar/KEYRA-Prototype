"""FastAPI authentication, CSRF, RBAC, and step-up dependencies."""
from __future__ import annotations

import hmac
import time
from typing import Callable

from fastapi import Depends, HTTPException, Request

from repositories import users_repo
from services import auth_service, security

COOKIE_SESSION = "keyra_v3_session"
COOKIE_CSRF = "keyra_v3_csrf"
_MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def client_ip(request: Request) -> str:
    return request.client.host if request.client else ""


def require_user(request: Request) -> dict:
    raw_token = request.cookies.get(COOKIE_SESSION, "")
    if not raw_token:
        raise HTTPException(status_code=401, detail="Authentication required.")

    session_user = users_repo.get_session_with_user(security.hash_token(raw_token))
    if not session_user or session_user["status"] != "active":
        raise HTTPException(status_code=401, detail="Session expired or inactive.")

    if request.method in _MUTATING_METHODS:
        csrf_cookie = request.cookies.get(COOKIE_CSRF, "")
        csrf_header = request.headers.get("X-CSRF-Token", "")
        if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header):
            raise HTTPException(status_code=403, detail="CSRF verification failed.")

    request.state.session_token = raw_token
    request.state.session_info = session_user
    return session_user


def require_roles(*allowed_roles: str) -> Callable[[dict], dict]:
    allowed = frozenset(allowed_roles)

    def _guard(user: dict = Depends(require_user)) -> dict:
        if user["role"] not in allowed:
            raise HTTPException(status_code=403, detail="Insufficient role permissions for this operation.")
        return user

    return _guard


def require_stepup(request: Request, user: dict = Depends(require_user)) -> dict:
    info = getattr(request.state, "session_info", {})
    last_reauth = info.get("last_reauth_at")
    if not last_reauth or (time.time() - float(last_reauth)) > auth_service.REAUTH_TTL_SECONDS:
        raise HTTPException(
            status_code=403,
            detail={"detail": "Step-up password confirmation required.", "code": "STEPUP_REQUIRED"},
        )
    return user
