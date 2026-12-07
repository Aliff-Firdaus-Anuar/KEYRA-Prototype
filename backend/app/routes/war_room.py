"""AI Engineering War Room & PDPA-Redacted Admin Telegram Feed routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from routes.deps import client_ip, require_roles
from services import telegram_service, war_room_service

router = APIRouter(prefix="/api/war-room", tags=["war-room"])
_WAR_ROOM_ROLES = ("super_admin", "pmo_manager")


class MissionIn(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    prompt: str = Field(min_length=5, max_length=3000)


class MissionDecisionIn(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    note: str = Field(default="", max_length=1000)


class TelegramTestIn(BaseModel):
    message: str = Field(default="KEYRA V3 24h Security & Ops test ping.", min_length=3, max_length=500)


@router.get("/diagnostics")
def get_diagnostics(_: dict = Depends(require_roles(*_WAR_ROOM_ROLES))) -> dict:
    return war_room_service.get_live_diagnostics()


@router.get("/missions")
def list_missions(_: dict = Depends(require_roles(*_WAR_ROOM_ROLES))) -> dict:
    return {"missions": war_room_service.list_missions()}


@router.post("/missions", status_code=201)
def create_mission(
    payload: MissionIn,
    request: Request,
    actor: dict = Depends(require_roles(*_WAR_ROOM_ROLES)),
) -> dict:
    return war_room_service.run_mission(payload.title, payload.prompt, actor, ip=client_ip(request))


@router.get("/missions/{mission_id}")
def get_mission(mission_id: int, _: dict = Depends(require_roles(*_WAR_ROOM_ROLES))) -> dict:
    return war_room_service.get_mission_detail(mission_id)


@router.post("/missions/{mission_id}/decide")
def decide_mission(
    mission_id: int,
    payload: MissionDecisionIn,
    request: Request,
    actor: dict = Depends(require_roles(*_WAR_ROOM_ROLES)),
) -> dict:
    return war_room_service.decide_mission(mission_id, payload.decision, payload.note, actor, ip=client_ip(request))


@router.get("/telegram")
def list_telegram(_: dict = Depends(require_roles(*_WAR_ROOM_ROLES))) -> dict:
    return telegram_service.list_dispatches()


@router.post("/telegram/test")
def send_telegram_test(
    payload: TelegramTestIn,
    _: dict = Depends(require_roles("super_admin")),
) -> dict:
    return {"dispatch": telegram_service.notify_admins("manual_test", "info", payload.message)}
