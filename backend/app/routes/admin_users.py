"""Admin user approval, RBAC management, and audit log endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from routes.deps import client_ip, require_roles, require_stepup
from services import auth_service

router = APIRouter(prefix="/api/admin", tags=["admin"])


class ApproveUserIn(BaseModel):
    role: str = Field(min_length=2, max_length=40)
    department: str = Field(min_length=2, max_length=40)


class RoleUpdateIn(BaseModel):
    role: str = Field(min_length=2, max_length=40)
    department: str = Field(min_length=2, max_length=40)


class StatusUpdateIn(BaseModel):
    status: str = Field(pattern="^(active|disabled)$")


class PasswordUpdateIn(BaseModel):
    password: str = Field(min_length=8, max_length=200)


class AppointAdminIn(BaseModel):
    email: str = Field(min_length=2, max_length=254)
    name: str = Field(default="", max_length=100)
    job_title: str = Field(default="System Administrator", max_length=80)
    password: str = Field(default="", max_length=200)
    reset_password_if_exists: bool = True


@router.get("/users")
def list_users(_: dict = Depends(require_roles("super_admin", "pmo_manager"))) -> dict:
    return {"users": auth_service.list_users()}


@router.post("/users/{user_id}/approve")
def approve_user(
    user_id: int,
    payload: ApproveUserIn,
    request: Request,
    admin: dict = Depends(require_roles("super_admin")),
) -> dict:
    user = auth_service.approve_user(admin, user_id, payload.role, payload.department, ip=client_ip(request))
    return {"user": user}


@router.patch("/users/{user_id}/role", dependencies=[Depends(require_stepup)])
def update_role(
    user_id: int,
    payload: RoleUpdateIn,
    request: Request,
    admin: dict = Depends(require_roles("super_admin")),
) -> dict:
    user = auth_service.update_user_role(admin, user_id, payload.role, payload.department, ip=client_ip(request))
    return {"user": user}


@router.patch("/users/{user_id}/status", dependencies=[Depends(require_stepup)])
def update_status(
    user_id: int,
    payload: StatusUpdateIn,
    request: Request,
    admin: dict = Depends(require_roles("super_admin")),
) -> dict:
    user = auth_service.set_user_status(admin, user_id, payload.status, ip=client_ip(request))
    return {"user": user}


@router.patch("/users/{user_id}/password", dependencies=[Depends(require_stepup)])
def update_user_password(
    user_id: int,
    payload: PasswordUpdateIn,
    request: Request,
    admin: dict = Depends(require_roles("super_admin")),
) -> dict:
    user = auth_service.admin_set_user_password(admin, user_id, payload.password, ip=client_ip(request))
    return {"user": user}


@router.post("/appoint-admin", status_code=201, dependencies=[Depends(require_stepup)])
def appoint_admin(
    payload: AppointAdminIn,
    request: Request,
    admin: dict = Depends(require_roles("super_admin")),
) -> dict:
    return auth_service.appoint_admin(
        admin,
        email=payload.email,
        name=payload.name,
        job_title=payload.job_title,
        password=payload.password,
        reset_password_if_exists=payload.reset_password_if_exists,
        ip=client_ip(request),
    )


@router.get("/audit")
def get_audit(
    limit: int = Query(default=100, ge=1, le=500),
    _: dict = Depends(require_roles("super_admin")),
) -> dict:
    return {"events": auth_service.list_audit(limit=limit)}
