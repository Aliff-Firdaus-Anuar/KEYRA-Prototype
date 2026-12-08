"""FastAPI authentication, CSRF, RBAC, and step-up dependencies."""
from __future__ import annotations

import hmac
import time
from typing import Callable

from fastapi import Depends, HTTPException, Request

import config
from services import auth_service

COOKIE_SESSION = "keyra_v3_session"
COOKIE_CSRF = "keyra_v3_csrf"
_MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_TRUSTED_PROXY_PEERS = frozenset({"127.0.0.1", "::1", "localhost"})


def client_ip(request: Request) -> str:
    """Resolve the real caller IP, honouring the reverse proxy only when the peer is loopback.

    KEYRA V3 binds Uvicorn to 127.0.0.1 behind Caddy/Nginx, so every direct peer is loopback and
    X-Forwarded-For carries the true caller. Both shipped proxy configs *overwrite* the header, so a
    client cannot spoof their own IP or their rate-limit bucket. When the peer is not loopback
    (direct access, tests), the socket address is authoritative and the header is ignored.
    """
    peer = request.client.host if request.client else ""
    if peer not in _TRUSTED_PROXY_PEERS:
        return peer
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        candidate = forwarded.split(",")[0].strip()
        if candidate:
            return candidate[:64]
    real_ip = request.headers.get("x-real-ip", "").strip()
    return real_ip[:64] if real_ip else peer


def is_secure_request(request: Request) -> bool:
    """True when the browser session is on TLS, including TLS terminated at the local proxy.

    Uvicorn's proxy-header handling is implicit; deriving this ourselves keeps the session
    cookie `Secure` even if the process is started without `--proxy-headers`.
    """
    proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    if request.url.scheme == "https" or proto == "https":
        return True
    peer = request.client.host if request.client else ""
    return config.is_production_mode() and peer in _TRUSTED_PROXY_PEERS


def require_user(request: Request) -> dict:
    raw_token = request.cookies.get(COOKIE_SESSION, "")
    if not raw_token:
        raise HTTPException(status_code=401, detail="Authentication required.")

    session_user = auth_service.resolve_session_user(raw_token)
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
