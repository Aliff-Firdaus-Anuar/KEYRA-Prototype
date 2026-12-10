"""AI Training Studio routes: Q&A curation, RAG promotion & ChatML LoRA JSONL export."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile
from pydantic import BaseModel, Field

from routes.deps import client_ip, require_roles, require_stepup, require_user
from services import training_service

router = APIRouter(prefix="/api/training", tags=["training"])
_REVIEWERS = ("super_admin", "pmo_manager")
_UPLOAD_ADMINS = ("super_admin",)


class TrainingPairIn(BaseModel):
    question: str = Field(min_length=4, max_length=1000)
    approved_answer: str = Field(min_length=4, max_length=4000)
    department: str = Field(default="general", max_length=40)
    source_message_id: int | None = None
    auto_approve: bool = False


class PairReviewIn(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")


class GeneratePolicyQaIn(BaseModel):
    document_id: int = Field(gt=0)
    max_pairs: int = Field(default=6, ge=1, le=20)
    auto_approve: bool = False


@router.get("/studio")
def get_studio(_: dict = Depends(require_user)) -> dict:
    return training_service.get_studio_overview()


@router.get("/rag-status")
def get_rag_status(_: dict = Depends(require_user)) -> dict:
    return training_service.get_rag_status()


@router.post("/reindex")
def reindex_rag(request: Request, actor: dict = Depends(require_roles(*_REVIEWERS))) -> dict:
    return training_service.reindex_rag_knowledge(actor, ip=client_ip(request))


@router.post("/run-eval")
def run_eval(request: Request, actor: dict = Depends(require_roles(*_REVIEWERS))) -> dict:
    return training_service.run_live_rag_eval(actor, ip=client_ip(request))


@router.post("/pairs", status_code=201)
def submit_pair(
    payload: TrainingPairIn,
    request: Request,
    actor: dict = Depends(require_user),
) -> dict:
    return training_service.submit_pair(
        question=payload.question,
        approved_answer=payload.approved_answer,
        department=payload.department,
        source_message_id=payload.source_message_id,
        auto_approve=payload.auto_approve,
        actor=actor,
        ip=client_ip(request),
    )


@router.post("/pairs/{pair_id}/review")
def review_pair(
    pair_id: int,
    payload: PairReviewIn,
    request: Request,
    actor: dict = Depends(require_roles(*_REVIEWERS)),
) -> dict:
    return training_service.review_pair(pair_id, payload.decision, actor, ip=client_ip(request))


@router.post("/generate-from-doc", status_code=201)
def generate_from_doc(
    payload: GeneratePolicyQaIn,
    request: Request,
    actor: dict = Depends(require_roles(*_REVIEWERS)),
) -> dict:
    return training_service.generate_policy_qa_drafts(
        payload.document_id,
        actor,
        max_pairs=payload.max_pairs,
        auto_approve=payload.auto_approve,
        ip=client_ip(request),
    )


@router.post("/learn-policy", status_code=201)
async def learn_policy(
    request: Request,
    files: list[UploadFile] = File(...),
    department: str = Form(default="general"),
    access_tier: str = Form(default="general"),
    auto_approve: bool = Form(default=True),
    supersede_previous: bool = Form(default=True),
    max_pairs_per_doc: int = Form(default=16),
    actor: dict = Depends(require_roles(*_UPLOAD_ADMINS)),
) -> dict:
    if access_tier == "admin_confidential":
        require_stepup(request, actor)
    items: list[tuple[str, bytes]] = []
    for f in files:
        data = await f.read()
        items.append((f.filename or "policy.md", data))
    return training_service.learn_policy_files(
        items=items,
        department=department,
        access_tier=access_tier,
        auto_approve=auto_approve,
        supersede_previous=supersede_previous,
        max_pairs_per_doc=max_pairs_per_doc,
        actor=actor,
        ip=client_ip(request),
    )


@router.post("/approve-pending")
def approve_pending(
    request: Request,
    actor: dict = Depends(require_roles(*_REVIEWERS)),
) -> dict:
    return training_service.approve_pending_pairs(actor, ip=client_ip(request))


@router.get("/modelfile")
def export_modelfile(_: dict = Depends(require_roles(*_REVIEWERS))) -> Response:
    content, filename = training_service.export_ollama_modelfile()
    return Response(
        content=content,
        media_type="text/plain; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/export.jsonl")
def export_jsonl(_: dict = Depends(require_roles(*_REVIEWERS))) -> Response:
    content, filename = training_service.export_lora_jsonl()
    return Response(
        content=content,
        media_type="application/x-ndjson; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
