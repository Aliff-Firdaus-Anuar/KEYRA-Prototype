"""Copilot chat, conversations, feedback, PDF/VLM tools, Knowledge Base & observability routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from agents import copilot, tools
from routes.deps import client_ip, require_roles, require_stepup, require_user
from services import chat_file_service, voice_service
from services.rag import bulk_ingest_service, rag_service, suggest_service

router = APIRouter(tags=["copilot"])
_DOC_MANAGERS = ("super_admin", "pmo_manager")
_LEASE_EXTRACTORS = ("super_admin", "pmo_manager", "leasing_officer")
_DEFECT_TRIAGERS = ("super_admin", "pmo_manager", "maintenance_tech", "front_desk")


class ChatAttachmentIn(BaseModel):
    filename: str = Field(min_length=1, max_length=160)
    category: str = Field(default="document", max_length=32)
    summary: str = Field(default="", max_length=400)
    extracted_text: str = Field(default="", max_length=6500)


class ChatIn(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    conversation_id: int | None = Field(default=None, gt=0)
    context_unit_id: int | None = Field(default=None, gt=0)
    mode: str = Field(default="auto", pattern="^(auto|sop_only|data_tools)$")
    persona: str = Field(default="executive", pattern="^(executive|jarvis|friendly_my)$")
    model: str | None = Field(default=None, max_length=80)
    attachments: list[ChatAttachmentIn] = Field(default_factory=list, max_length=5)


class VoiceSpeakIn(BaseModel):
    text: str = Field(min_length=1, max_length=1200)
    persona: str = Field(default="jarvis", pattern="^(executive|jarvis|friendly_my)$")
    lang: str = Field(default="en", pattern="^(en|ms)$")


class FeedbackIn(BaseModel):
    message_id: int = Field(gt=0)
    rating: int
    reason: str = Field(default="", max_length=300)


class DocAccessIn(BaseModel):
    access_tier: str = Field(min_length=3, max_length=30)
    department: str = Field(min_length=2, max_length=40)


class DocAccessRequestIn(BaseModel):
    reason: str = Field(default="", max_length=240)


@router.get("/api/copilot/capabilities")
def capabilities(actor: dict = Depends(require_user)) -> dict:
    return copilot.get_copilot_capabilities(actor)


@router.get("/api/copilot/suggest")
def suggest_query(
    q: str = Query(default="", max_length=400),
    actor: dict = Depends(require_user),
) -> dict:
    return suggest_service.suggest_query(q, actor)


@router.get("/api/copilot/conversations")
def list_conversations(
    archived: bool = Query(default=False),
    actor: dict = Depends(require_user),
) -> dict:
    return {"conversations": copilot.list_conversations(actor["id"], archived=archived)}


@router.get("/api/copilot/conversations/{conv_id}")
def get_conversation(conv_id: int, actor: dict = Depends(require_user)) -> dict:
    return copilot.get_conversation_detail(conv_id, actor)


@router.delete("/api/copilot/conversations/{conv_id}")
def delete_conversation(conv_id: int, actor: dict = Depends(require_user)) -> dict:
    copilot.delete_conversation(conv_id, actor)
    return {"ok": True}


@router.post("/api/copilot/conversations/{conv_id}/archive")
def archive_conversation(conv_id: int, actor: dict = Depends(require_user)) -> dict:
    copilot.archive_conversation(conv_id, actor)
    return {"ok": True}


@router.post("/api/copilot/conversations/{conv_id}/unarchive")
def unarchive_conversation(conv_id: int, actor: dict = Depends(require_user)) -> dict:
    copilot.unarchive_conversation(conv_id, actor)
    return {"ok": True}


@router.post("/api/copilot/chat")
def chat(payload: ChatIn, request: Request, actor: dict = Depends(require_user)) -> dict:
    return copilot.handle_chat(
        question=payload.question,
        actor=actor,
        conversation_id=payload.conversation_id,
        context_unit_id=payload.context_unit_id,
        mode=payload.mode,
        persona=payload.persona,
        model=payload.model,
        attachments=[a.model_dump() for a in payload.attachments],
        ip=client_ip(request),
    )


@router.post("/api/copilot/chat/stream")
def chat_stream(payload: ChatIn, request: Request, actor: dict = Depends(require_user)) -> StreamingResponse:
    gen = copilot.stream_chat(
        question=payload.question,
        actor=actor,
        conversation_id=payload.conversation_id,
        context_unit_id=payload.context_unit_id,
        mode=payload.mode,
        persona=payload.persona,
        model=payload.model,
        attachments=[a.model_dump() for a in payload.attachments],
        ip=client_ip(request),
    )
    return StreamingResponse(
        gen,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/api/copilot/chat-upload")
async def chat_upload(
    file: UploadFile = File(...),
    _: dict = Depends(require_user),
) -> dict:
    content = await file.read()
    return {"attachment": chat_file_service.parse_chat_attachment(file.filename or "upload.txt", content)}


@router.post("/api/copilot/voice-speak")
def voice_speak(
    payload: VoiceSpeakIn,
    _: dict = Depends(require_user),
) -> dict:
    return voice_service.synthesize_speech_wav(payload.text, persona=payload.persona, lang=payload.lang)


@router.post("/api/copilot/feedback", status_code=201)
def feedback(payload: FeedbackIn, actor: dict = Depends(require_user)) -> dict:
    return {"feedback": copilot.record_feedback(payload.message_id, payload.rating, payload.reason, actor)}


@router.post("/api/copilot/extract-lease")
async def extract_lease(
    file: UploadFile = File(...),
    _: dict = Depends(require_roles(*_LEASE_EXTRACTORS)),
) -> dict:
    content = await file.read()
    return tools.tool_extract_lease_pdf(content, file.filename or "lease.pdf")


@router.post("/api/copilot/triage-photo")
async def triage_photo(
    file: UploadFile = File(...),
    note: str = Form(default=""),
    unit_code: str = Form(default=""),
    _: dict = Depends(require_roles(*_DEFECT_TRIAGERS)),
) -> dict:
    content = await file.read()
    card = tools.tool_triage_defect_photo(content, file.filename or "defect.jpg", note=note, unit_code=unit_code or None)
    return {"card": card}


@router.post("/api/copilot/voice-transcribe")
async def voice_transcribe(
    file: UploadFile = File(...),
    lang: str = Form(default="auto"),
    _: dict = Depends(require_user),
) -> dict:
    content = await file.read()
    return voice_service.transcribe_audio_bytes(file.filename or "voice.webm", content, lang=lang)


@router.get("/api/copilot/runs")
def list_runs(
    limit: int = Query(default=50, ge=1, le=200),
    _: dict = Depends(require_roles(*_DOC_MANAGERS)),
) -> dict:
    return {"runs": copilot.list_agent_runs(limit=limit)}


@router.get("/api/documents")
def list_documents(
    department: str | None = Query(default=None),
    access_tier: str | None = Query(default=None),
    doc_type: str | None = Query(default=None),
    q: str | None = Query(default=None),
    actor: dict = Depends(require_user),
) -> dict:
    return {
        "documents": rag_service.list_documents(
            actor,
            department=department,
            access_tier=access_tier,
            doc_type=doc_type,
            q=q,
        )
    }


@router.get("/api/documents/private-catalog")
def list_private_catalog(actor: dict = Depends(require_user)) -> dict:
    return {"documents": rag_service.list_private_catalog(actor)}


@router.get("/api/documents/grants")
def list_document_grants(
    document_id: int | None = Query(default=None, gt=0),
    _: dict = Depends(require_roles("super_admin")),
) -> dict:
    return {"grants": rag_service.list_document_grants(document_id=document_id)}


@router.get("/api/documents/ingestion-jobs")
def list_ingestion_jobs(
    limit: int = Query(default=25, ge=1, le=100),
    _: dict = Depends(require_roles(*_DOC_MANAGERS)),
) -> dict:
    return {"jobs": bulk_ingest_service.list_jobs(limit=limit)}


@router.get("/api/documents/ingestion-jobs/{job_id}")
def get_ingestion_job(
    job_id: int,
    _: dict = Depends(require_roles(*_DOC_MANAGERS)),
) -> dict:
    return {"job": bulk_ingest_service.get_job(job_id)}


@router.post("/api/documents/bulk", status_code=201)
async def bulk_upload_documents(
    request: Request,
    files: list[UploadFile] = File(...),
    access_tier: str = Form(default="general"),
    department: str = Form(default="general"),
    doc_type: str = Form(default="sop"),
    property_id: int | None = Form(default=None),
    actor: dict = Depends(require_roles(*_DOC_MANAGERS)),
) -> dict:
    if access_tier == "admin_confidential":
        require_stepup(request, actor)
    items: list[tuple[str, bytes]] = []
    for f in files:
        data = await f.read()
        items.append((f.filename or "document.txt", data))
    job = bulk_ingest_service.enqueue_bulk_ingestion(
        items=items,
        access_tier=access_tier,
        department=department,
        doc_type=doc_type,
        property_id=property_id,
        actor=actor,
        ip=client_ip(request),
    )
    return {"job": job}


@router.delete("/api/documents/grants/{grant_id}")
def revoke_document_grant(
    grant_id: int,
    request: Request,
    actor: dict = Depends(require_roles("super_admin")),
) -> dict:
    rag_service.revoke_document_grant(grant_id, actor, ip=client_ip(request))
    return {"ok": True}


@router.post("/api/documents/{doc_id}/request-access", status_code=201)
def request_document_access(
    doc_id: int,
    payload: DocAccessRequestIn,
    request: Request,
    actor: dict = Depends(require_user),
) -> dict:
    req = rag_service.request_document_access(doc_id, payload.reason, actor, ip=client_ip(request))
    return {"request": req}


@router.get("/api/documents/{doc_id}/markdown")
def get_document_markdown(doc_id: int, actor: dict = Depends(require_user)) -> dict:
    return {"document": rag_service.get_document_markdown(doc_id, actor)}


@router.get("/api/documents/{doc_id}/download")
def download_document(doc_id: int, actor: dict = Depends(require_user)) -> Response:
    content, filename, media_type = rag_service.get_document_file(doc_id, actor)
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/api/documents", status_code=201)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    access_tier: str = Form(default="general"),
    department: str = Form(default="general"),
    doc_type: str = Form(default="sop"),
    property_id: int | None = Form(default=None),
    actor: dict = Depends(require_roles(*_DOC_MANAGERS)),
) -> dict:
    if access_tier == "admin_confidential":
        require_stepup(request, actor)
    content = await file.read()
    doc = rag_service.ingest_document_bytes(
        filename=file.filename or "document.txt",
        content=content,
        access_tier=access_tier,
        department=department,
        property_id=property_id,
        doc_type=doc_type,
        actor=actor,
        ip=client_ip(request),
    )
    return {"document": doc}


@router.patch("/api/documents/{doc_id}/access")
def update_doc_access(
    doc_id: int,
    payload: DocAccessIn,
    request: Request,
    actor: dict = Depends(require_roles("super_admin")),
) -> dict:
    if payload.access_tier == "admin_confidential":
        require_stepup(request, actor)
    return {
        "document": rag_service.update_document_access(
            doc_id, payload.access_tier, payload.department, actor, ip=client_ip(request)
        )
    }


@router.delete("/api/documents/{doc_id}")
def delete_document(
    doc_id: int,
    request: Request,
    actor: dict = Depends(require_roles("super_admin")),
) -> dict:
    rag_service.delete_document(doc_id, actor, ip=client_ip(request))
    return {"ok": True}
