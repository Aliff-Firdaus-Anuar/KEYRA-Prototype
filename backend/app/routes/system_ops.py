"""24h Live Security Monitor, Installed AI Skills & Background Ops routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from routes.deps import client_ip, require_roles
from services import automation_service, system_ops_service

router = APIRouter(prefix="/api/system-ops", tags=["system-ops"])
_OPS_READERS = ("super_admin", "pmo_manager")


class AutomationToggleIn(BaseModel):
    enabled: bool


@router.get("/overview")
def get_overview(_: dict = Depends(require_roles(*_OPS_READERS))) -> dict:
    return system_ops_service.get_system_ops_overview()


@router.post("/run-audit")
def run_audit(
    request: Request,
    actor: dict = Depends(require_roles(*_OPS_READERS)),
) -> dict:
    return system_ops_service.run_live_audit(actor, ip=client_ip(request))


@router.post("/automation/run")
def run_automation_now(
    request: Request,
    actor: dict = Depends(require_roles(*_OPS_READERS)),
) -> dict:
    return {"summary": automation_service.run_cycle(actor, trigger="manual", ip=client_ip(request))}


@router.patch("/automation/toggle")
def toggle_automation(
    payload: AutomationToggleIn,
    request: Request,
    actor: dict = Depends(require_roles("super_admin")),
) -> dict:
    return {"automation": automation_service.set_enabled(payload.enabled, actor, ip=client_ip(request))}


@router.post("/run-pentest")
def run_pentest(
    request: Request,
    actor: dict = Depends(require_roles("super_admin")),
) -> dict:
    return system_ops_service.run_pentest_audit(actor, ip=client_ip(request))
