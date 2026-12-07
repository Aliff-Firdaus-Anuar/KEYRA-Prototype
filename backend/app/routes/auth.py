"""Authentication & PDPA PII reveal HTTP endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from routes.deps import COOKIE_CSRF, COOKIE_SESSION, client_ip, require_user
from services import auth_service

router = APIRouter(tags=["auth"])


class SignupIn(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    name: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=8, max_length=200)


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)


class ReauthIn(BaseModel):
    password: str = Field(min_length=1, max_length=200)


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
    secure_cookie = request.url.scheme == "https"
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
            "phone": user["phone"],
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
