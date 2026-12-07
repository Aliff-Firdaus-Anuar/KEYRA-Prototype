"""HITL Approval Inbox HTTP endpoints."""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from routes.deps import client_ip, require_roles, require_user
from services import approvals_service, auth_service

router = APIRouter(prefix="/api/approvals", tags=["approvals"])
_APPROVERS = ("super_admin", "pmo_manager", "finance_officer")


class ApprovalCreateIn(BaseModel):
    action_type: str = Field(min_length=3, max_length=40)
    resource_type: str = Field(min_length=2, max_length=40)
    resource_id: int = Field(gt=0)
    title: str = Field(min_length=3, max_length=180)
    amount_rm: float = Field(default=0.0, ge=0.0)
    payload: dict = Field(default_factory=dict)


class ApprovalDecideIn(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    note: str = Field(default="", max_length=300)


@router.get("/rules")
def list_rules(_: dict = Depends(require_user)) -> dict:
    return {"rules": approvals_service.list_rules()}


@router.get("")
def list_requests(
    status: str | None = Query(default=None),
    _: dict = Depends(require_user),
) -> dict:
    return {"requests": approvals_service.list_requests(status=status)}


@router.post("", status_code=201)
def create_request(
    payload: ApprovalCreateIn,
    request: Request,
    actor: dict = Depends(require_user),
) -> dict:
    req = approvals_service.create_request(payload.model_dump(), actor, ip=client_ip(request))
    return {"request": req}


@router.post("/{request_id}/decide")
def decide_request(
    request_id: int,
    payload: ApprovalDecideIn,
    request: Request,
    actor: dict = Depends(require_roles(*_APPROVERS)),
) -> dict:
    info = getattr(request.state, "session_info", {})
    last_reauth = info.get("last_reauth_at")
    has_stepup = bool(
        last_reauth and (time.time() - float(last_reauth)) <= auth_service.REAUTH_TTL_SECONDS
    )
    req = approvals_service.decide_request(
        request_id,
        payload.decision,
        payload.note,
        actor,
        has_stepup=has_stepup,
        ip=client_ip(request),
    )
    return {"request": req}
