"""Corporate @glenmarieproperties.com Identity Detection, Staff Profile & Live SSE Event Stream."""
from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from routes.deps import client_ip, require_roles, require_user
from services import avatar_service, event_bus, identity_service, microsoft_sso_service

router = APIRouter(tags=["identity"])


class ProfilePatchIn(BaseModel):
    name: str = Field(default="", max_length=100)
    department: str = Field(default="", max_length=40)
    job_title: str = Field(default="", max_length=80)
    office_location: str = Field(default="", max_length=120)
    phone: str = Field(default="", max_length=40)


@router.get("/api/identity/directory-preview")
def directory_preview(request: Request, username: str = Query(default="", max_length=254)) -> dict:
    return identity_service.directory_preview(username, ip=client_ip(request))


@router.get("/api/identity/me")
def get_my_profile(actor: dict = Depends(require_user)) -> dict:
    return identity_service.get_my_profile(actor)


@router.patch("/api/identity/me")
def update_my_profile(
    payload: ProfilePatchIn,
    request: Request,
    actor: dict = Depends(require_user),
) -> dict:
    return identity_service.update_my_profile(
        actor,
        name=payload.name,
        department=payload.department,
        job_title=payload.job_title,
        office_location=payload.office_location,
        phone=payload.phone,
        ip=client_ip(request),
    )


@router.get("/api/identity/avatar/{user_id}")
def get_avatar(user_id: int, _: dict = Depends(require_user)) -> FileResponse:
    """Authenticated staff-directory photo. The stored file is always re-encoded WebP."""
    path = avatar_service.avatar_path(user_id)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Profile photo not found.")
    return FileResponse(
        path,
        media_type="image/webp",
        headers={
            "Cache-Control": "private, max-age=300",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/api/identity/me/avatar")
async def update_my_avatar(
    request: Request,
    file: UploadFile = File(...),
    actor: dict = Depends(require_roles("super_admin")),
) -> dict:
    content = await file.read(avatar_service.MAX_AVATAR_BYTES + 1)
    # Pillow decoding and LANCZOS re-encoding are CPU-bound; keep them off the event loop.
    return await run_in_threadpool(
        identity_service.update_my_avatar, actor, content, ip=client_ip(request)
    )


@router.delete("/api/identity/me/avatar")
def remove_my_avatar(request: Request, actor: dict = Depends(require_roles("super_admin"))) -> dict:
    return identity_service.remove_my_avatar(actor, ip=client_ip(request))


@router.get("/api/identity/outlook-summary")
def outlook_summary(request: Request, actor: dict = Depends(require_user)) -> dict:
    return microsoft_sso_service.get_outlook_summary(getattr(request.state, "session_token", ""), actor)


@router.get("/api/events/stream")
async def event_stream(_: dict = Depends(require_user)) -> StreamingResponse:
    async def generator():
        sub = event_bus.subscribe()
        _, q = sub
        try:
            yield ": connected\n\n"
            while True:
                try:
                    ev = await asyncio.wait_for(q.get(), timeout=25.0)
                    yield f"data: {json.dumps(ev)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            event_bus.unsubscribe(sub)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
