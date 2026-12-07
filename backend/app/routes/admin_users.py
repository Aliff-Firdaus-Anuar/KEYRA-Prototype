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


@router.get("/audit")
def get_audit(
    limit: int = Query(default=100, ge=1, le=500),
    _: dict = Depends(require_roles("super_admin")),
) -> dict:
    return {"events": auth_service.list_audit(limit=limit)}
