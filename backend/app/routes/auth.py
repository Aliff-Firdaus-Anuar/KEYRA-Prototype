"""Authentication & PDPA PII reveal HTTP endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

import config
from routes.deps import COOKIE_CSRF, COOKIE_SESSION, client_ip, is_secure_request, require_user
from services import auth_service, microsoft_sso_service

router = APIRouter(tags=["auth"])


class SignupIn(BaseModel):
    email: str = Field(min_length=2, max_length=254)
    name: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=8, max_length=200)


class LoginIn(BaseModel):
    email: str = Field(min_length=2, max_length=254)
    password: str = Field(min_length=1, max_length=200)


class ReauthIn(BaseModel):
    password: str = Field(min_length=1, max_length=200)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=8, max_length=200)


class PiiRevealIn(BaseModel):
    resource_type: str = Field(pattern="^(owner|tenant)$")
    resource_id: int = Field(gt=0)
    field: str = Field(pattern="^(id_number|bank_account)$")
    reason: str = Field(min_length=4, max_length=200)


@router.post("/api/auth/signup", status_code=201)
def signup(payload: SignupIn, request: Request) -> dict:
    user = auth_service.signup(payload.email, payload.name, payload.password, ip=client_ip(request))
    return {"user": user, "message": "Access request submitted. Awaiting administrator approval."}


@router.post("/api/auth/login")
def login(payload: LoginIn, request: Request, response: Response) -> dict:
    token, csrf, user = auth_service.login(
        payload.email,
        payload.password,
        ip=client_ip(request),
        user_agent=request.headers.get("User-Agent", ""),
    )
    secure_cookie = is_secure_request(request)
    response.set_cookie(
        key=COOKIE_SESSION,
        value=token,
        httponly=True,
        samesite="strict",
        secure=secure_cookie,
        max_age=auth_service.SESSION_TTL_SECONDS,
        path="/",
    )
    response.set_cookie(
        key=COOKIE_CSRF,
        value=csrf,
        httponly=False,
        samesite="strict",
        secure=secure_cookie,
        max_age=auth_service.SESSION_TTL_SECONDS,
        path="/",
    )
    return {"user": user}


@router.post("/api/auth/logout")
def logout(request: Request, response: Response, user: dict = Depends(require_user)) -> dict:
    auth_service.logout(getattr(request.state, "session_token", ""), user, ip=client_ip(request))
    response.delete_cookie(COOKIE_SESSION, path="/")
    response.delete_cookie(COOKIE_CSRF, path="/")
    return {"ok": True}


@router.get("/api/auth/me")
def me(user: dict = Depends(require_user)) -> dict:
    return {
        "user": {
            "id": user["id"],
            "email": user["email"],
            "name": user["name"],
            "role": user["role"],
            "department": user["department"],
            "status": user["status"],
            "job_title": user["job_title"],
            "office_location": user.get("office_location", ""),
            "phone": user["phone"],
            "avatar_updated_at": user.get("avatar_updated_at"),
            "last_reauth_at": user.get("last_reauth_at"),
        }
    }


@router.post("/api/auth/reauth")
def reauth(payload: ReauthIn, request: Request, user: dict = Depends(require_user)) -> dict:
    ts = auth_service.reauth(
        getattr(request.state, "session_token", ""),
        user,
        payload.password,
        ip=client_ip(request),
    )
    return {"ok": True, "reauth_at": ts}


@router.post("/api/auth/change-password")
def change_password(payload: ChangePasswordIn, request: Request, user: dict = Depends(require_user)) -> dict:
    auth_service.change_password(user, payload.current_password, payload.new_password, ip=client_ip(request))
    return {"ok": True, "message": "Password updated successfully."}


@router.post("/api/pii/reveal")
def reveal_pii(payload: PiiRevealIn, request: Request, user: dict = Depends(require_user)) -> dict:
    return auth_service.reveal_pii(
        user,
        resource_type=payload.resource_type,
        resource_id=payload.resource_id,
        field=payload.field,
        reason=payload.reason,
        ip=client_ip(request),
    )


@router.get("/api/auth/microsoft/status")
def microsoft_sso_status() -> dict:
    return config.get_microsoft_sso_config()


@router.get("/api/auth/microsoft/login")
def microsoft_sso_login(next: str = Query(default="/dashboard", max_length=200)) -> RedirectResponse:
    auth_url, _ = microsoft_sso_service.build_authorize_url(next_path=next)
    return RedirectResponse(url=auth_url, status_code=302)


@router.get("/api/auth/microsoft/callback")
def microsoft_sso_callback(
    request: Request,
    code: str = Query(default="", max_length=4096),
    state: str = Query(default="", max_length=256),
    error: str = Query(default="", max_length=120),
) -> RedirectResponse:
    if error:
        return RedirectResponse(url="/login?sso_error=provider_cancelled", status_code=302)
    result = microsoft_sso_service.complete_oauth_callback(
        code=code,
        state=state,
        ip=client_ip(request),
        user_agent=request.headers.get("User-Agent", ""),
    )
    if result["outcome"] != "signed_in":
        return RedirectResponse(url=result["redirect"], status_code=302)

    secure_cookie = is_secure_request(request)
    resp = RedirectResponse(url=microsoft_sso_service.sanitize_next_path(result["next_path"]), status_code=302)
    resp.set_cookie(
        key=COOKIE_SESSION,
        value=result["raw_token"],
        httponly=True,
        samesite="lax",
        secure=secure_cookie,
        max_age=auth_service.SESSION_TTL_SECONDS,
        path="/",
    )
    resp.set_cookie(
        key=COOKIE_CSRF,
        value=result["csrf_token"],
        httponly=False,
        samesite="lax",
        secure=secure_cookie,
        max_age=auth_service.SESSION_TTL_SECONDS,
        path="/",
    )
    return resp
