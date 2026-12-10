"""Department Workspaces & Cross-Department Sharing/Invite HTTP routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from routes.deps import client_ip, require_user
from services import workspaces_service

router = APIRouter(prefix="/api/workspaces", tags=["workspaces"])


class InviteIn(BaseModel):
    email_or_username: str = Field(min_length=2, max_length=254)
    access_level: str = Field(default="viewer", pattern="^(owner|editor|viewer)$")


class PostIn(BaseModel):
    kind: str = Field(default="brief", pattern="^(brief|decision|task|handoff)$")
    title: str = Field(min_length=2, max_length=140)
    body: str = Field(default="", max_length=2500)


class CreateWorkspaceIn(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    department_code: str = Field(min_length=1, max_length=32)
    description: str = Field(default="", max_length=500)
    visibility: str = Field(default="department", pattern="^(department|open)$")


@router.get("/department-options")
def department_options(actor: dict = Depends(require_user)) -> dict:
    return {"departments": workspaces_service.department_options()}


@router.get("/colleagues")
def list_colleagues(q: str = "", actor: dict = Depends(require_user)) -> dict:
    return {"colleagues": workspaces_service.list_colleagues(actor, q)}


@router.post("", status_code=201)
def create_workspace(
    payload: CreateWorkspaceIn,
    request: Request,
    actor: dict = Depends(require_user),
) -> dict:
    return {
        "workspace": workspaces_service.create_workspace(
            payload.name,
            payload.department_code,
            payload.description,
            payload.visibility,
            actor,
            ip=client_ip(request),
        )
    }


@router.get("")
def list_workspaces(actor: dict = Depends(require_user)) -> dict:
    return {"workspaces": workspaces_service.list_workspaces_for_actor(actor)}


@router.get("/{workspace_id}")
def get_workspace(workspace_id: int, actor: dict = Depends(require_user)) -> dict:
    return workspaces_service.get_workspace_detail(workspace_id, actor)


@router.post("/{workspace_id}/invite", status_code=201)
def invite_member(
    workspace_id: int,
    payload: InviteIn,
    request: Request,
    actor: dict = Depends(require_user),
) -> dict:
    return workspaces_service.invite_member(
        workspace_id,
        payload.email_or_username,
        payload.access_level,
        actor,
        ip=client_ip(request),
    )


@router.delete("/{workspace_id}/members/{target_user_id}")
def remove_member(
    workspace_id: int,
    target_user_id: int,
    request: Request,
    actor: dict = Depends(require_user),
) -> dict:
    workspaces_service.remove_member(workspace_id, target_user_id, actor, ip=client_ip(request))
    return {"ok": True}


@router.post("/{workspace_id}/posts", status_code=201)
def create_post(
    workspace_id: int,
    payload: PostIn,
    request: Request,
    actor: dict = Depends(require_user),
) -> dict:
    return workspaces_service.create_post(
        workspace_id,
        payload.kind,
        payload.title,
        payload.body,
        actor,
        ip=client_ip(request),
    )
