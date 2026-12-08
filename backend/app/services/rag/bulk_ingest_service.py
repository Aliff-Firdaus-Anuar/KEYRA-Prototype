"""Bulk Multi-Format & ZIP Batch Ingestion Engine supporting up to 2,500 files with Zip-Slip & SHA-256 deduplication."""
from __future__ import annotations

import hashlib
import io
import json
import os
import posixpath
import threading
import zipfile
from pathlib import Path

from db.connection import session
from repositories import audit_repo, rag_repo
from services import event_bus
from services.errors import AppError
from services.rag import rag_service, readers

MAX_BATCH_FILES = 2500
MAX_BATCH_UNCOMPRESSED_BYTES = 600 * 1024 * 1024
BATCH_COMMIT_SIZE = 25


def max_uncompressed_bytes() -> int:
    """Decompressed safety ceiling per batch, overridable via KEYRA_BULK_UNCOMPRESSED_MB (50-4096)."""
    raw = os.environ.get("KEYRA_BULK_UNCOMPRESSED_MB", "").strip()
    try:
        megabytes = int(raw) if raw else MAX_BATCH_UNCOMPRESSED_BYTES // (1024 * 1024)
    except ValueError:
        megabytes = MAX_BATCH_UNCOMPRESSED_BYTES // (1024 * 1024)
    return max(50, min(megabytes, 4096)) * 1024 * 1024


def _is_safe_zip_member(raw_name: str) -> bool:
    norm = raw_name.replace("\\", "/")
    if not norm or norm.startswith("/") or "\x00" in norm:
        return False
    parts = [p for p in norm.split("/") if p]
    if not parts or any(p in (".", "..") for p in parts):
        return False
    cleaned = posixpath.normpath(norm)
    if cleaned.startswith("../") or cleaned == "..":
        return False
    base = Path(norm).name
    if base.startswith(".") or base.startswith("__MACOSX"):
        return False
    return True


def expand_archive_entries(zip_bytes: bytes, source_name: str) -> list[tuple[str, bytes]]:
    """Public Zip-Slip & bomb-safe archive expander for other ingestion services."""
    return _unpack_zip_entries(zip_bytes, source_name)


def _unpack_zip_entries(zip_bytes: bytes, source_name: str) -> list[tuple[str, bytes]]:
    entries: list[tuple[str, bytes]] = []
    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            infos = [i for i in zf.infolist() if not i.is_dir()]
            if len(infos) > MAX_BATCH_FILES:
                raise AppError(422, f"{source_name}: archive exceeds {MAX_BATCH_FILES}-file batch cap.", "ZIP_LIMIT_EXCEEDED")
            total_uncomp = 0
            ceiling = max_uncompressed_bytes()
            for info in infos:
                if not _is_safe_zip_member(info.filename):
                    entries.append((Path(info.filename).name or "blocked_traversal", b"__ZIP_SLIP_REJECTED__"))
                    continue
                if info.file_size > readers.MAX_DOC_BYTES:
                    entries.append((Path(info.filename).name, b""))
                    continue
                total_uncomp += info.file_size
                if total_uncomp > ceiling:
                    raise AppError(
                        422,
                        f"{source_name}: decompressed payload exceeds the {ceiling // (1024 * 1024)} MB safety limit.",
                        "ZIP_BOMB_BLOCKED",
                    )
                data = zf.read(info.filename)
                entries.append((Path(info.filename).name, data))
    except zipfile.BadZipFile as exc:
        raise AppError(422, f"Corrupt ZIP archive: {source_name}", "INVALID_ZIP") from exc
    return entries


def _process_job(
    job_id: int,
    entries: list[tuple[str, bytes]],
    *,
    access_tier: str,
    department: str,
    doc_type: str,
    property_id: int | None,
    actor: dict,
    ip: str,
) -> None:
    total = len(entries)
    skip_embed = total > 20
    sync_disk = total <= 50
    processed = indexed = dupes = failed = unembedded = 0

    for batch_start in range(0, total, BATCH_COMMIT_SIZE):
        slice_entries = entries[batch_start : batch_start + BATCH_COMMIT_SIZE]
        with session(write=True) as con:
            for offset, (fname, data) in enumerate(slice_entries, 1):
                idx = batch_start + offset
                sha = hashlib.sha256(data).hexdigest() if data else ""
                try:
                    if data == b"__ZIP_SLIP_REJECTED__":
                        raise AppError(422, "Blocked unsafe path traversal entry in ZIP archive.", "ZIP_SLIP_BLOCKED")
                    res = rag_service.ingest_document_bytes(
                        filename=fname,
                        content=data,
                        access_tier=access_tier,
                        department=department,
                        property_id=property_id,
                        doc_type=doc_type,
                        actor=actor,
                        ip=ip,
                        skip_embed=skip_embed,
                        deduplicate=True,
                        invalidate_cache=False,
                        sync_disk=sync_disk,
                        active_con=con,
                    )
                    processed += 1
                    if res.get("duplicate"):
                        dupes += 1
                        st, doc_id, err_msg = "duplicate", int(res["id"]), "Identical SHA-256 file already indexed"
                    else:
                        indexed += 1
                        st, doc_id, err_msg = "indexed", int(res["id"]), ""
                        unembedded += int(res.get("unembedded_chunks") or 0)
                except Exception as exc:
                    processed += 1
                    failed += 1
                    st, doc_id = "failed", None
                    err_msg = str(getattr(exc, "message", None) or exc)[:240]

                rag_repo.insert_ingestion_item(
                    con, job_id=job_id, filename=fname, sha256=sha, status=st, error_message=err_msg, document_id=doc_id
                )

            end_idx = batch_start + len(slice_entries)
            rag_repo.update_ingestion_job(
                con,
                job_id,
                status="running" if end_idx < total else "completed",
                processed_files=processed,
                indexed_files=indexed,
                skipped_duplicates=dupes,
                failed_files=failed,
                summary_json=json.dumps({"skip_embed": skip_embed, "unembedded_chunks": unembedded}),
                finished=(end_idx == total),
            )

        event_bus.publish("ingestion_progress", {"job_id": job_id, "processed": processed, "total": total})

    with session(write=True) as con:
        rag_repo.cache_invalidate_all(con)
        if actor.get("id") is not None:
            audit_repo.record_audit(
                con,
                actor_id=actor["id"],
                actor_email=actor.get("email", ""),
                action="bulk_ingestion_completed",
                resource_type="ingestion_job",
                resource_id=job_id,
                detail_redacted=f"total={total} indexed={indexed} dupes={dupes} failed={failed} unembedded={unembedded}",
                ip=ip,
            )


def enqueue_bulk_ingestion(
    *,
    items: list[tuple[str, bytes]],
    access_tier: str,
    department: str,
    doc_type: str,
    property_id: int | None,
    actor: dict,
    ip: str = "",
    run_sync: bool = False,
) -> dict:
    if access_tier not in rag_service.ACCESS_TIERS:
        raise AppError(422, "Invalid access_tier.", "INVALID_ACCESS_TIER")
    if department not in rag_service.DEPARTMENTS:
        raise AppError(422, "Invalid department.", "INVALID_DEPARTMENT")
    if access_tier == "admin_confidential" and actor.get("role") != "super_admin":
        raise AppError(403, "Only Super Admin can bulk-upload Private documents.", "FORBIDDEN")

    expanded: list[tuple[str, bytes]] = []
    for fname, raw in items:
        if fname.lower().endswith(".zip"):
            expanded.extend(_unpack_zip_entries(raw, fname))
        else:
            expanded.append((Path(fname).name or "document.txt", raw))

    if not expanded:
        raise AppError(422, "No files found in batch.", "EMPTY_BATCH")
    if len(expanded) > MAX_BATCH_FILES:
        raise AppError(422, f"Batch exceeds {MAX_BATCH_FILES} files limit.", "BATCH_LIMIT_EXCEEDED")

    with session(write=True) as con:
        job_id = rag_repo.create_ingestion_job(
            con,
            created_by=actor.get("id"),
            access_tier=access_tier,
            department=department,
            doc_type=doc_type,
            total_files=len(expanded),
        )

    args = (job_id, expanded)
    kwargs = {
        "access_tier": access_tier,
        "department": department,
        "doc_type": doc_type,
        "property_id": property_id,
        "actor": dict(actor),
        "ip": ip,
    }
    if run_sync or len(expanded) <= 10:
        _process_job(*args, **kwargs)
    else:
        t = threading.Thread(target=_process_job, args=args, kwargs=kwargs, name=f"keyra-ingest-{job_id}", daemon=True)
        t.start()
    return rag_repo.get_ingestion_job_detail(job_id) or {"id": job_id}


def list_jobs(limit: int = 25) -> list[dict]:
    return rag_repo.list_ingestion_jobs(limit=limit)


def get_job(job_id: int) -> dict:
    job = rag_repo.get_ingestion_job_detail(job_id)
    if not job:
        raise AppError(404, "Ingestion job not found.", "NOT_FOUND")
    return job
