"""Production Hybrid RAG v3: bilingual EN/BM, metadata pre-filtering, FTS5 + vector, caching, abstention."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

import config
from db.connection import session
from repositories import audit_repo, finance_repo, rag_repo
from services import security
from services.errors import AppError
from services.rag import advanced_rag, chunker, ollama_client, readers

ACCESS_TIERS = ("general", "department", "admin_confidential")
DEPARTMENTS = (
    "general", "management", "pmo", "leasing", "maintenance",
    "finance", "front_desk", "hr", "sales", "it", "project",
)
ABSTAIN_THRESHOLD = 0.30


def _min_free_disk_bytes() -> int:
    """Refuse new uploads before the volume runs dry; SQLite corruption on a full disk is unrecoverable."""
    raw = os.environ.get("KEYRA_MIN_FREE_DISK_MB", "").strip()
    try:
        megabytes = int(raw) if raw else 2048
    except ValueError:
        megabytes = 2048
    return max(128, min(megabytes, 102400)) * 1024 * 1024


def _assert_disk_headroom(path: Path) -> None:
    try:
        free = shutil.disk_usage(str(path)).free
    except OSError:
        return
    required = _min_free_disk_bytes()
    if free < required:
        raise AppError(
            507,
            f"Storage is nearly full ({free // (1024 * 1024)} MB free, {required // (1024 * 1024)} MB required). "
            "Free space or raise KEYRA_MIN_FREE_DISK_MB before uploading more documents.",
            "INSUFFICIENT_DISK",
        )

_STRONG_MALAY = {
    "adakah", "adalah", "apa", "apakah", "atau", "bagaimana", "bagaimanakah",
    "berapa", "berapakah", "berikan", "bila", "bilakah", "bocor", "boleh",
    "bolehkah", "dalam", "dan", "dengan", "di", "hendak", "ialah", "jelaskan",
    "kenapa", "mahu", "mana", "paip", "penyewa", "perlu", "rumah", "saya",
    "senaraikan", "terangkan", "tidak", "untuk", "yang", "siapa", "siapakah",
    "esok", "sekarang", "nak", "rosak", "tolong", "notis", "sewa", "sewaan",
    "deposit", "keselamatan", "pulangan", "ubah", "suai", "denda", "kecemasan",
}

MALAY_TO_ENGLISH: dict[str, str] = {
    "deposit keselamatan": "security deposit",
    "deposit utiliti": "utility deposit",
    "pulangan deposit": "deposit refund",
    "notis penamatan": "termination notice",
    "ubah suai": "renovation fit-out",
    "kad akses": "access card",
    "paip bocor": "water pipe leak plumbing",
    "lif rosak": "lift breakdown",
    "penghawa dingin": "aircond hvac",
    "tempat letak kereta": "season parking",
    "penyewa": "tenant tenancy",
    "sewaan": "tenancy lease",
    "sewa": "rent rental",
    "kecemasan": "emergency",
    "penyelenggaraan": "maintenance",
    "denda": "penalty fine",
    "yuran": "fee charges",
    "pembaharuan": "renewal",
    "subsewa": "subletting",
}

_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "be", "to", "of", "and", "or",
    "in", "on", "for", "with", "this", "that", "it", "as", "by", "from", "at",
    "what", "when", "where", "who", "how", "much", "many", "can", "i", "we", "our",
    "apa", "apakah", "berapa", "berapakah", "bagaimana", "bila", "yang", "dan", "di",
    "untuk", "dengan", "boleh", "saya", "kami", "adalah", "pada", "dalam", "ini", "itu",
    "glenmarie", "properties", "property", "group", "sdn", "bhd", "sample", "dummy",
    "sop", "policy", "guideline", "guidelines", "document",
}


def is_malay(text: str) -> bool:
    words = re.findall(r"[a-z]+", (text or "").lower())
    return sum(1 for w in words if w in _STRONG_MALAY) >= 2 or any(
        p in (text or "").lower() for p in ("berapakah", "bagaimanakah", "paip bocor", "ubah suai", "notis penamatan", "pulangan deposit")
    )


def expand_query(question: str) -> str:
    q = (question or "").lower()
    extras = [en for ms, en in MALAY_TO_ENGLISH.items() if ms in q]
    for tok in re.findall(r"[a-z0-9]+", q):
        if tok in MALAY_TO_ENGLISH:
            extras.append(MALAY_TO_ENGLISH[tok])
    return question + (" " + " ".join(extras) if extras else "")


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]{2,}", (text or "").lower()) if t not in _STOPWORDS]


def allowed_scope_for_actor(actor: dict) -> tuple[tuple[str, ...], str | None]:
    if actor.get("role") == "super_admin":
        return ("general", "department", "admin_confidential"), None
    return ("general", "department"), actor.get("department") or "general"


def _actor_granted_doc_ids(actor: dict) -> list[int]:
    if actor.get("role") == "super_admin" or actor.get("id") is None:
        return []
    return rag_repo.get_active_granted_doc_ids(int(actor["id"]))


def _scope_hash(
    tiers: tuple[str, ...],
    dept: str | None,
    property_id: int | None,
    *,
    granted_doc_ids: list[int] | None = None,
    source_vis: str = "admin",
) -> str:
    grants_tag = ",".join(str(g) for g in sorted(set(granted_doc_ids or []))) or "-"
    raw = f"{','.join(tiers)}|{dept or '*'}|{property_id or '*'}|{grants_tag}|{source_vis}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _cache_key(question: str, scope_hash: str) -> str:
    norm = " ".join(_tokens(question))
    return hashlib.sha256(f"{scope_hash}|{norm}".encode("utf-8")).hexdigest()


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).name).strip("._")
    return cleaned[:120] or "document.txt"


def canonical_policy_stem(filename: str) -> str:
    stem = Path(_safe_filename(filename)).stem.lower()
    stem = re.sub(r"(?:[._-]+(?:v\d+(?:\.\d+)?|rev\d+|20\d{2}|draft|final|updated|new))+$", "", stem)
    return stem.strip("._-") or Path(_safe_filename(filename)).stem.lower()


def list_documents(
    actor: dict,
    *,
    department: str | None = None,
    access_tier: str | None = None,
    doc_type: str | None = None,
    q: str | None = None,
) -> list[dict]:
    tiers, dept = allowed_scope_for_actor(actor)
    granted_ids = _actor_granted_doc_ids(actor)
    return rag_repo.list_documents_for_scope(
        tiers,
        dept,
        granted_doc_ids=granted_ids,
        filter_department=department or None,
        filter_tier=access_tier or None,
        filter_doc_type=doc_type or None,
        query=q or None,
    )


def list_private_catalog(actor: dict) -> list[dict]:
    uid = int(actor.get("id") or 0)
    is_super = actor.get("role") == "super_admin"
    rows = rag_repo.list_private_documents_catalog(uid)
    for row in rows:
        if is_super or row.get("has_grant"):
            row["access_status"] = "granted"
        elif row.get("has_pending_request"):
            row["access_status"] = "pending"
        else:
            row["access_status"] = "locked"
    return rows


def request_document_access(doc_id: int, reason: str, actor: dict, ip: str = "") -> dict:
    doc = rag_repo.get_document_by_id(doc_id)
    if not doc or doc.get("status") != "indexed":
        raise AppError(404, "Document not found.", "NOT_FOUND")
    if doc.get("access_tier") != "admin_confidential":
        raise AppError(422, "Only private documents require permission requests.", "NOT_PRIVATE_DOCUMENT")
    if actor.get("role") == "super_admin":
        raise AppError(409, "Super Admin already has access to this private document.", "ALREADY_GRANTED")

    uid = int(actor["id"])
    clean_reason = security.sanitize_cell(" ".join((reason or "").split()))[:200] or "Operational review requested"
    payload = {
        "requester_id": uid,
        "requester_email": actor.get("email", ""),
        "filename": doc["filename"],
        "reason": clean_reason,
    }
    with session(write=True) as con:
        if rag_repo.has_active_document_grant(con, doc_id, uid):
            raise AppError(409, "You already have access to this private document.", "ALREADY_GRANTED")
        if rag_repo.has_pending_doc_access_request(con, doc_id, uid):
            raise AppError(409, "An access request for this document is already pending Admin approval.", "REQUEST_PENDING")
        rid = finance_repo.create_approval_request(
            con,
            rule_key="confidential_share_any",
            action_type="confidential_share",
            resource_type="document",
            resource_id=doc_id,
            title=f"Private Document Access: {doc['filename']}",
            payload_json=json.dumps(payload, ensure_ascii=False),
            amount_rm=0.0,
            requested_by=uid,
            requested_by_ai=0,
        )
        audit_repo.record_audit(
            con,
            actor_id=uid,
            actor_email=actor.get("email", ""),
            action="document_access_requested",
            resource_type="document",
            resource_id=doc_id,
            detail_redacted=f"request_id={rid} file={doc['filename']}",
            ip=ip,
        )
        return finance_repo.get_approval_request(con, rid)


def list_document_grants(document_id: int | None = None) -> list[dict]:
    return rag_repo.list_document_grants(document_id=document_id)


def revoke_document_grant(grant_id: int, actor: dict, ip: str = "") -> None:
    with session(write=True) as con:
        ok = rag_repo.revoke_document_grant(con, grant_id)
        if not ok:
            raise AppError(404, "Active document grant not found.", "NOT_FOUND")
        rag_repo.cache_invalidate_all(con)
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor.get("email", ""),
            action="document_access_revoked",
            resource_type="document_grant",
            resource_id=grant_id,
            ip=ip,
        )


def _assert_doc_in_scope(doc_id: int, actor: dict) -> dict:
    doc = rag_repo.get_document_by_id(doc_id)
    if not doc or doc.get("status") != "indexed":
        raise AppError(404, "Document not found.", "NOT_FOUND")
    granted_ids = _actor_granted_doc_ids(actor)
    if doc["id"] in granted_ids:
        return doc
    tiers, dept = allowed_scope_for_actor(actor)
    if doc["access_tier"] not in tiers:
        raise AppError(403, "Forbidden: document outside your access tier.", "FORBIDDEN")
    if dept is not None and doc["access_tier"] == "department" and doc["department"] != dept:
        raise AppError(403, "Forbidden: document belongs to another department.", "FORBIDDEN")
    return doc


def _assert_confidential_stepup(doc: dict, actor: dict) -> None:
    """Opening a Private (admin_confidential) file always needs a fresh password confirmation.

    Applies to the Super Admin opening it directly and to staff holding an approved grant:
    account access alone is not enough to open confidential content (15-minute step-up window).
    """
    if doc.get("access_tier") != "admin_confidential":
        return
    from services import auth_service

    last_reauth = actor.get("last_reauth_at")
    fresh = last_reauth is not None and (time.time() - float(last_reauth)) <= auth_service.REAUTH_TTL_SECONDS
    if not fresh:
        raise AppError(403, "Password confirmation required before opening a private document.", "STEPUP_REQUIRED")


def get_document_markdown(doc_id: int, actor: dict) -> dict:
    doc = _assert_doc_in_scope(doc_id, actor)
    _assert_confidential_stepup(doc, actor)
    vault_dir = (config.get_data_root() / "vault").resolve()
    rel = doc.get("storage_relpath") or ""
    candidate = (vault_dir / rel).resolve()
    markdown_text = ""
    if rel and candidate.parent == vault_dir and candidate.is_file():
        try:
            markdown_text = readers.extract_markdown(doc["filename"], candidate.read_bytes())
        except Exception:
            markdown_text = ""
    if not markdown_text:
        chunks = rag_repo.get_document_chunks_text(doc_id)
        markdown_text = "\n\n".join(c["text"] for c in chunks if c.get("text"))
    return {
        "id": doc["id"],
        "filename": doc["filename"],
        "department": doc["department"],
        "access_tier": doc["access_tier"],
        "doc_type": doc["doc_type"],
        "chunk_count": doc.get("chunk_count", 0),
        "markdown": markdown_text,
    }


def get_document_file(doc_id: int, actor: dict) -> tuple[bytes, str, str]:
    doc = _assert_doc_in_scope(doc_id, actor)
    _assert_confidential_stepup(doc, actor)
    vault_dir = (config.get_data_root() / "vault").resolve()
    rel = doc.get("storage_relpath") or ""
    candidate = (vault_dir / rel).resolve()
    if not rel or candidate.parent != vault_dir or not candidate.is_file():
        chunks = rag_repo.get_document_chunks_text(doc_id)
        if not chunks:
            raise AppError(404, "Stored file not found.", "FILE_NOT_FOUND")
        md = "\n\n".join(c["text"] for c in chunks)
        return md.encode("utf-8"), f"{_safe_filename(doc['filename'])}.md", "text/markdown; charset=utf-8"

    ext = (doc.get("file_ext") or "").lower()
    mime_map = {
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".csv": "text/csv; charset=utf-8",
        ".md": "text/markdown; charset=utf-8",
        ".html": "text/html; charset=utf-8",
        ".htm": "text/html; charset=utf-8",
        ".txt": "text/plain; charset=utf-8",
    }
    return candidate.read_bytes(), _safe_filename(doc["filename"]), mime_map.get(ext, "application/octet-stream")


def ingest_document_bytes(
    *,
    filename: str,
    content: bytes,
    access_tier: str,
    department: str,
    property_id: int | None,
    doc_type: str,
    actor: dict,
    ip: str = "",
    skip_embed: bool = False,
    deduplicate: bool = False,
    invalidate_cache: bool = True,
    sync_disk: bool = True,
    supersede_previous: bool = False,
    source_document_id: int | None = None,
    active_con=None,
) -> dict:
    if access_tier not in ACCESS_TIERS:
        raise AppError(422, "Invalid access_tier.", "INVALID_ACCESS_TIER")
    if department not in DEPARTMENTS:
        raise AppError(422, "Invalid department.", "INVALID_DEPARTMENT")
    if access_tier == "admin_confidential" and actor.get("role") != "super_admin":
        raise AppError(403, "Only Super Admin can upload admin_confidential documents.", "FORBIDDEN")

    readers.validate_upload_bytes(filename, content)
    sha = hashlib.sha256(content).hexdigest()
    if deduplicate:
        if active_con is not None:
            existing = rag_repo.find_indexed_document_by_sha256(active_con, sha)
        else:
            with session() as con:
                existing = rag_repo.find_indexed_document_by_sha256(con, sha)
        if existing:
            return {**existing, "duplicate": True, "chunk_count": 0, "superseded_doc_ids": []}

    text = readers.extract_text(filename, content)
    if not text.strip():
        raise AppError(422, "No readable text found in document.", "EMPTY_DOCUMENT")

    safe_name = _safe_filename(filename)
    ext = "." + safe_name.rsplit(".", 1)[-1].lower() if "." in safe_name else ".txt"

    config.ensure_storage()
    vault_dir = (config.get_data_root() / "vault").resolve()
    _assert_disk_headroom(vault_dir)
    relpath = f"{sha[:12]}_{safe_name}"
    target = (vault_dir / relpath).resolve()
    if target.parent != vault_dir:
        raise AppError(400, "Invalid storage path.", "INVALID_PATH")

    fd, tmp = tempfile.mkstemp(prefix=".doc-", dir=vault_dir)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(content)
            fh.flush()
            if sync_disk:
                os.fsync(fh.fileno())
        os.replace(tmp, target)
    finally:
        Path(tmp).unlink(missing_ok=True)

    chunks = chunker.chunk_document(text, safe_name)
    vecs = ([] if skip_embed else (ollama_client.embed([c["text"] for c in chunks]) if chunks else []))
    embedded_chunks = sum(1 for v in vecs if v)
    embed_used = ollama_client.embed_model() if embedded_chunks else ""
    if vecs:
        for c, v in zip(chunks, vecs):
            c["vec"] = v
    unembedded_chunks = len(chunks) - embedded_chunks

    superseded_ids: list[int] = []

    def _write_db(con) -> dict:
        if supersede_previous:
            stem = canonical_policy_stem(safe_name)
            if len(stem) >= 4:
                prior_docs = rag_repo.find_indexed_policies_matching_stem(con, stem, department=department)
                for pdoc in prior_docs:
                    if canonical_policy_stem(pdoc["filename"]) == stem and pdoc.get("sha256") != sha:
                        rag_repo.archive_document(con, int(pdoc["id"]))
                        superseded_ids.append(int(pdoc["id"]))
                        rag_repo.archive_derived_documents(con, int(pdoc["id"]))

        doc_id = rag_repo.insert_document(
            con,
            filename=safe_name,
            sha256=sha,
            file_ext=ext,
            storage_relpath=relpath,
            access_tier=access_tier,
            department=department,
            property_id=property_id,
            doc_type=security.sanitize_cell(doc_type or "sop")[:40],
            uploaded_by=actor.get("id"),
            source_document_id=source_document_id,
        )
        rag_repo.insert_chunks(con, doc_id, chunks, embed_used)
        if invalidate_cache:
            rag_repo.cache_invalidate_all(con)
        if actor.get("id") is not None and active_con is None:
            audit_repo.record_audit(
                con,
                actor_id=actor["id"],
                actor_email=actor.get("email", ""),
                action="document_uploaded",
                resource_type="document",
                resource_id=doc_id,
                detail_redacted=f"tier={access_tier} dept={department} chunks={len(chunks)} superseded={len(superseded_ids)}",
                ip=ip,
            )
        return rag_repo.get_document(con, doc_id)

    if active_con is not None:
        doc = _write_db(active_con)
    else:
        with session(write=True) as con:
            doc = _write_db(con)
    doc["chunk_count"] = len(chunks)
    doc["duplicate"] = False
    doc["superseded_doc_ids"] = superseded_ids
    doc["unembedded_chunks"] = unembedded_chunks
    return doc


def ingest_text_document(
    *,
    filename: str,
    text: str,
    access_tier: str,
    department: str,
    doc_type: str = "sop",
    actor: dict | None = None,
    source_document_id: int | None = None,
) -> dict:
    return ingest_document_bytes(
        filename=filename,
        content=text.encode("utf-8"),
        access_tier=access_tier,
        department=department,
        property_id=None,
        doc_type=doc_type,
        actor=actor or {"id": None, "email": "system", "role": "super_admin", "department": "management"},
        source_document_id=source_document_id,
    )


def update_document_access(doc_id: int, access_tier: str, department: str, actor: dict, ip: str = "") -> dict:
    if access_tier not in ACCESS_TIERS or department not in DEPARTMENTS:
        raise AppError(422, "Invalid access_tier or department.", "INVALID_SCOPE")
    with session(write=True) as con:
        if not rag_repo.get_document(con, doc_id):
            raise AppError(404, "Document not found.", "NOT_FOUND")
        rag_repo.update_document_access(con, doc_id, access_tier, department)
        rag_repo.cache_invalidate_all(con)
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="document_access_changed",
            resource_type="document",
            resource_id=doc_id,
            detail_redacted=f"tier={access_tier} dept={department}",
            ip=ip,
        )
        return rag_repo.get_document(con, doc_id)


def delete_document(doc_id: int, actor: dict, ip: str = "") -> None:
    with session(write=True) as con:
        if not rag_repo.get_document(con, doc_id):
            raise AppError(404, "Document not found.", "NOT_FOUND")
        rag_repo.archive_document(con, doc_id)
        rag_repo.cache_invalidate_all(con)
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="document_archived",
            resource_type="document",
            resource_id=doc_id,
            ip=ip,
        )


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return sum(x * y for x, y in zip(a, b)) / (na * nb)


def _merge_fts_variants(question: str, expanded: str) -> dict[int, float]:
    """Run multi-query FTS5 lookups across generated query variants."""
    merged: dict[int, float] = {}
    for variant in advanced_rag.generate_search_queries(question, expanded):
        v_tokens = _tokens(variant)
        if not v_tokens:
            continue
        fts_query = " OR ".join(dict.fromkeys(v_tokens[:12]))
        for cid, fscore in rag_repo.fts_search_ids(fts_query, limit=40).items():
            if fscore > merged.get(cid, 0.0):
                merged[cid] = fscore
    return merged


def _merge_scoped_fts_variants(
    question: str,
    expanded: str,
    allowed_tiers: tuple[str, ...],
    department: str | None,
    property_id: int | None = None,
    *,
    granted_doc_ids: list[int] | None = None,
) -> dict[int, float]:
    """Run RBAC-scoped FTS5 lookups so large 2,000+ file corpora stay fast and never miss department chunks."""
    merged: dict[int, float] = {}
    for variant in advanced_rag.generate_search_queries(question, expanded):
        v_tokens = _tokens(variant)
        if not v_tokens:
            continue
        fts_query = " OR ".join(dict.fromkeys(v_tokens[:12]))
        hits = rag_repo.fts_search_scoped_ids(
            fts_query,
            allowed_tiers,
            department,
            property_id=property_id,
            granted_doc_ids=granted_doc_ids,
            limit=80,
        )
        for cid, fscore in hits.items():
            if fscore > merged.get(cid, 0.0):
                merged[cid] = fscore
    return merged


def _score_and_rank_chunks(chunks: list[dict], question: str, expanded: str) -> tuple[list[tuple[float, dict]], bool]:
    """Score RBAC-filtered chunks with IDF lexical, char-trigram, FTS5, Ollama dense cosine & RRF."""
    q_tokens = _tokens(expanded)
    q_set = set(q_tokens)
    if not q_set:
        return [], False

    chunk_token_sets = [set(_tokens(c["text"])) for c in chunks]
    idf_map = advanced_rag.compute_idf(chunk_token_sets)
    fts_scores = _merge_fts_variants(question, expanded)
    max_fts = max(fts_scores.values(), default=1.0) or 1.0

    q_vecs = ollama_client.embed([expanded]) if any(c["embedding_json"] not in ("[]", "") for c in chunks) else []
    q_vec = q_vecs[0] if q_vecs else []

    q_phrases = [
        p for p in re.findall(r"[a-z]{4,}\s+[a-z]{4,}", expanded.lower())
        if len([w for w in p.split() if w not in _STOPWORDS]) == 2
    ]

    q_clean_str = " ".join(q_tokens)
    metrics: dict[int, dict] = {}
    for c, c_tokens in zip(chunks, chunk_token_sets):
        cid = int(c["id"])
        overlap = len(q_set & c_tokens) / max(1, len(q_set))
        idf_sc = advanced_rag.idf_overlap_score(q_set, c_tokens, idf_map)
        tri_sc = advanced_rag.char_trigram_cosine(q_clean_str, " ".join(sorted(c_tokens))) if c_tokens else 0.0
        fts_norm = (fts_scores.get(cid, 0.0) / max_fts) if fts_scores else 0.0
        sem = 0.0
        if q_vec and c["embedding_json"] not in ("[]", ""):
            try:
                sem = max(0.0, _cosine(q_vec, json.loads(c["embedding_json"])))
            except ValueError:
                sem = 0.0
        metrics[cid] = {
            "chunk": c,
            "overlap": overlap,
            "idf": idf_sc,
            "tri": tri_sc,
            "fts": fts_norm,
            "sem": sem,
        }

    fts_rank = [cid for cid, _ in sorted(fts_scores.items(), key=lambda x: x[1], reverse=True)]
    idf_rank = [cid for cid, m in sorted(metrics.items(), key=lambda x: x[1]["idf"], reverse=True) if m["idf"] > 0]
    tri_rank = [cid for cid, m in sorted(metrics.items(), key=lambda x: x[1]["tri"], reverse=True) if m["tri"] > 0.15]
    sem_rank = [cid for cid, m in sorted(metrics.items(), key=lambda x: x[1]["sem"], reverse=True) if m["sem"] > 0.25]
    rrf_scores = advanced_rag.reciprocal_rank_fusion([fts_rank, idf_rank, tri_rank, sem_rank])

    scored: list[tuple[float, dict]] = []
    for cid, m in metrics.items():
        c = m["chunk"]
        overlap, idf_sc, tri_sc, fts_norm, sem = m["overlap"], m["idf"], m["tri"], m["fts"], m["sem"]
        if not (overlap >= 0.24 or tri_sc >= 0.36 or sem >= 0.45):
            continue
        c_low = c["text"].lower()
        phrase_bonus = 0.14 if any(p in c_low for p in q_phrases) else 0.0
        file_bonus = 0.04 if overlap > 0.0 and any(t in c["filename"].lower() for t in q_set) else 0.0
        doc_type = c.get("doc_type") or ""
        if doc_type == "training_qa":
            authority_bonus = 0.26
        elif doc_type in ("policy", "official_policy"):
            authority_bonus = 0.18
        elif doc_type == "sample_template":
            authority_bonus = -0.22
        else:
            authority_bonus = 0.0
        fts_gated = fts_norm * min(1.0, max(overlap, tri_sc) * 2.5)
        rrf_gated = rrf_scores.get(cid, 0.0) * min(1.0, overlap * 2.2 + 0.25 * tri_sc)

        if sem > 0.0:
            base = 0.38 * sem + 0.24 * idf_sc + 0.16 * rrf_gated + 0.12 * fts_gated + 0.10 * tri_sc
        else:
            base = 0.36 * idf_sc + 0.24 * overlap + 0.18 * fts_gated + 0.12 * rrf_gated + 0.10 * tri_sc
        scored.append((round(base + phrase_bonus + file_bonus + authority_bonus, 4), c))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return scored, bool(q_vec)


def search(
    question: str,
    actor: dict,
    *,
    property_id: int | None = None,
    top_k: int = 5,
    use_cache: bool = True,
) -> dict:
    lang = "ms" if is_malay(question) else "en"
    tiers, dept = allowed_scope_for_actor(actor)
    granted_ids = _actor_granted_doc_ids(actor)
    source_vis = "admin" if actor.get("role") == "super_admin" else "staff"
    shash = _scope_hash(tiers, dept, property_id, granted_doc_ids=granted_ids, source_vis=source_vis)
    ckey = _cache_key(question, shash)

    if use_cache:
        cached = rag_repo.cache_get(ckey, shash)
        if cached:
            try:
                sources = json.loads(cached["sources_json"])
            except ValueError:
                sources = []
            return {
                "hits": sources,
                "abstained": False,
                "cache_hit": True,
                "cached_answer": cached["answer_text"],
                "lang": lang,
                "best_score": 1.0,
                "scope_hash": shash,
                "cache_key": ckey,
                "rag_engine": "instant_cache",
            }

    # 1. Metadata-first pre-filter BEFORE any scoring (use RBAC-scoped FTS5 candidate narrowing on large corpora >400 chunks)
    expanded = expand_query(question)
    chunks: list[dict] = []
    if rag_repo.count_indexed_chunks() > 400:
        cand_scores = _merge_scoped_fts_variants(
            question,
            expanded,
            tiers,
            dept,
            property_id=property_id,
            granted_doc_ids=granted_ids,
        )
        if len(cand_scores) >= 1:
            top_ids = [cid for cid, _ in sorted(cand_scores.items(), key=lambda x: x[1], reverse=True)[:240]]
            chunks = rag_repo.fetch_scoped_chunks_by_ids(
                top_ids, tiers, dept, property_id=property_id, granted_doc_ids=granted_ids
            )
    if not chunks:
        chunks = rag_repo.fetch_scoped_chunks(tiers, dept, property_id=property_id, granted_doc_ids=granted_ids)
    if not chunks:
        return {
            "hits": [],
            "abstained": True,
            "cache_hit": False,
            "cached_answer": None,
            "lang": lang,
            "best_score": 0.0,
            "scope_hash": shash,
            "cache_key": ckey,
            "rag_engine": "offline_advanced_rag_v4",
        }

    scored, used_vec = _score_and_rank_chunks(chunks, question, expanded)
    best_score = scored[0][0] if scored else 0.0
    engine = "hybrid_rrf_ollama" if used_vec else "offline_advanced_rag_v4"

    if not scored or best_score < ABSTAIN_THRESHOLD:
        return {
            "hits": [],
            "abstained": True,
            "cache_hit": False,
            "cached_answer": None,
            "lang": lang,
            "best_score": best_score,
            "scope_hash": shash,
            "cache_key": ckey,
            "rag_engine": engine,
        }

    diversified = advanced_rag.mmr_diversify(scored, top_k=top_k)
    hits = [
        {
            "citation": idx,
            "chunk_id": c["id"],
            "document_id": c["document_id"],
            "filename": c["filename"],
            "access_tier": c["access_tier"],
            "department": c["department"],
            "doc_type": c.get("doc_type", "sop"),
            "score": sc,
            "text": c["text"],
        }
        for idx, (sc, c) in enumerate(diversified, 1)
    ]
    return {
        "hits": hits,
        "abstained": False,
        "cache_hit": False,
        "cached_answer": None,
        "lang": lang,
        "best_score": best_score,
        "scope_hash": shash,
        "cache_key": ckey,
        "rag_engine": engine,
    }


def save_search_cache(cache_key: str, scope_hash: str, answer_text: str, sources: list[dict]) -> None:
    rag_repo.cache_set(cache_key, scope_hash, answer_text, json.dumps(sources, ensure_ascii=False))
