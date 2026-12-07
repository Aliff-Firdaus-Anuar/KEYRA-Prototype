"""24h Live Security Monitor, Installed AI Skills & Background Ops routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from routes.deps import client_ip, require_roles
from services import system_ops_service

router = APIRouter(prefix="/api/system-ops", tags=["system-ops"])
_OPS_READERS = ("super_admin", "pmo_manager")


@router.get("/overview")
def get_overview(_: dict = Depends(require_roles(*_OPS_READERS))) -> dict:
    return system_ops_service.get_system_ops_overview()


@router.post("/run-audit")
def run_audit(
    request: Request,
    actor: dict = Depends(require_roles(*_OPS_READERS)),
) -> dict:
    return system_ops_service.run_live_audit(actor, ip=client_ip(request))
