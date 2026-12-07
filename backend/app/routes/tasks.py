"""Live Task Hub, Smart Shortcut Parsing & Outlook/Teams .ics calendar export routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field

from routes.deps import client_ip, require_user
from services import tasks_service

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


class TaskCreateIn(BaseModel):
    title: str = Field(min_length=2, max_length=220)
    description: str = Field(default="", max_length=2000)
    category: str = Field(default="operations", max_length=40)
    priority: str = Field(default="normal", pattern="^(high|normal|low)$")
    status: str = Field(default="todo", pattern="^(backlog|todo|in_progress|review|done)$")
    due_date: str = Field(default="", max_length=20)
    unit_code: str = Field(default="", max_length=30)
    meeting_at: str = Field(default="", max_length=30)
    meeting_link: str = Field(default="", max_length=300)


class TaskPatchIn(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    priority: str | None = Field(default=None, pattern="^(high|normal|low)$")
    status: str | None = Field(default=None, pattern="^(backlog|todo|in_progress|review|done)$")
    due_date: str | None = Field(default=None, max_length=20)
    meeting_at: str | None = Field(default=None, max_length=30)
    meeting_link: str | None = Field(default=None, max_length=300)


@router.get("")
def list_tasks(
    status: str | None = Query(default=None),
    category: str | None = Query(default=None),
    _: dict = Depends(require_user),
) -> dict:
    return tasks_service.list_tasks_with_reminders(status=status, category=category)


@router.post("", status_code=201)
def create_task(
    payload: TaskCreateIn,
    request: Request,
    actor: dict = Depends(require_user),
) -> dict:
    return tasks_service.create_task(payload.model_dump(), actor, ip=client_ip(request))


@router.patch("/{task_id}")
def update_task(
    task_id: int,
    payload: TaskPatchIn,
    request: Request,
    actor: dict = Depends(require_user),
) -> dict:
    return tasks_service.update_task(task_id, payload.model_dump(exclude_none=True), actor, ip=client_ip(request))


@router.delete("/{task_id}")
def delete_task(
    task_id: int,
    request: Request,
    actor: dict = Depends(require_user),
) -> dict:
    tasks_service.delete_task(task_id, actor, ip=client_ip(request))
    return {"ok": True}


@router.get("/{task_id}/invite.ics")
def download_ics(task_id: int, _: dict = Depends(require_user)) -> Response:
    ics_bytes, filename = tasks_service.build_task_ics(task_id)
    return Response(
        content=ics_bytes,
        media_type="text/calendar; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
