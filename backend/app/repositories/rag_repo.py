"""Parameterized repository for scoped RAG documents, FTS5 chunks, cache, conversations, and agent runs."""
from __future__ import annotations

import json
import sqlite3
import time

from db.connection import session


def list_documents_for_scope(
    allowed_tiers: tuple[str, ...],
    department: str | None,
    *,
    granted_doc_ids: list[int] | None = None,
    filter_department: str | None = None,
    filter_tier: str | None = None,
    filter_doc_type: str | None = None,
    query: str | None = None,
) -> list[dict]:
    placeholders = ", ".join("?" for _ in allowed_tiers)
    params: list = list(allowed_tiers)
    if department is not None:
        scope_expr = f"(d.access_tier IN ({placeholders}) AND (d.access_tier = 'general' OR d.department = ?))"
        params.append(department)
    else:
        scope_expr = f"d.access_tier IN ({placeholders})"
    clean_grants = [int(g) for g in (granted_doc_ids or []) if int(g) > 0]
    if clean_grants:
        g_placeholders = ", ".join("?" for _ in clean_grants)
        scope_expr = f"({scope_expr} OR d.id IN ({g_placeholders}))"
        params.extend(clean_grants)
    clauses = ["d.status = 'indexed'", scope_expr]
    if filter_department:
        clauses.append("d.department = ?")
        params.append(filter_department)
    if filter_tier:
        clauses.append("d.access_tier = ?")
        params.append(filter_tier)
    if filter_doc_type:
        clauses.append("d.doc_type = ?")
        params.append(filter_doc_type)
    if query:
        clauses.append("(lower(d.filename) LIKE ? OR lower(d.department) LIKE ?)")
        like_q = f"%{query.strip().lower()}%"
        params.extend([like_q, like_q])
    where_sql = " AND ".join(clauses)
    with session() as con:
        rows = con.execute(
            f"""
            SELECT d.*, u.name AS uploaded_by_name,
                   (SELECT COUNT(*) FROM document_chunks c WHERE c.document_id = d.id) AS chunk_count
            FROM documents d
            LEFT JOIN users u ON u.id = d.uploaded_by
            WHERE {where_sql}
            ORDER BY d.id DESC
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def get_active_granted_doc_ids(user_id: int) -> list[int]:
    now = time.time()
    with session() as con:
        rows = con.execute(
            """
            SELECT DISTINCT document_id
            FROM document_access_grants
            WHERE user_id = ? AND revoked_at IS NULL AND (expires_at IS NULL OR expires_at > ?)
            ORDER BY document_id ASC
            """,
            (user_id, now),
        ).fetchall()
    return [int(r["document_id"]) for r in rows]


def has_active_document_grant(con: sqlite3.Connection, document_id: int, user_id: int) -> bool:
    now = time.time()
    row = con.execute(
        """
        SELECT id FROM document_access_grants
        WHERE document_id = ? AND user_id = ? AND revoked_at IS NULL AND (expires_at IS NULL OR expires_at > ?)
        LIMIT 1
        """,
        (document_id, user_id, now),
    ).fetchone()
    return row is not None


def grant_document_access(
    con: sqlite3.Connection,
    *,
    document_id: int,
    user_id: int,
    granted_by: int,
    approval_request_id: int | None = None,
    note: str = "",
    expires_at: float | None = None,
) -> int:
    now = time.time()
    existing = con.execute(
        """
        SELECT id FROM document_access_grants
        WHERE document_id = ? AND user_id = ? AND revoked_at IS NULL AND (expires_at IS NULL OR expires_at > ?)
        LIMIT 1
        """,
        (document_id, user_id, now),
    ).fetchone()
    if existing:
        con.execute(
            """
            UPDATE document_access_grants
            SET granted_by = ?, approval_request_id = ?, note = ?, expires_at = ?
            WHERE id = ?
            """,
            (granted_by, approval_request_id, note[:240], expires_at, existing["id"]),
        )
        return int(existing["id"])
    cur = con.execute(
        """
        INSERT INTO document_access_grants(
            document_id, user_id, granted_by, approval_request_id, note, expires_at, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (document_id, user_id, granted_by, approval_request_id, note[:240], expires_at, now),
    )
    return int(cur.lastrowid)


def revoke_document_grant(con: sqlite3.Connection, grant_id: int) -> bool:
    cur = con.execute(
        "UPDATE document_access_grants SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL",
        (time.time(), grant_id),
    )
    return cur.rowcount > 0


def list_document_grants(document_id: int | None = None) -> list[dict]:
    now = time.time()
    clauses = ["dg.revoked_at IS NULL", "(dg.expires_at IS NULL OR dg.expires_at > ?)"]
    params: list = [now]
    if document_id is not None:
        clauses.append("dg.document_id = ?")
        params.append(document_id)
    where_sql = " AND ".join(clauses)
    with session() as con:
        rows = con.execute(
            f"""
            SELECT dg.*, d.filename, d.department AS doc_department,
                   u.email AS user_email, u.name AS user_name, u.role AS user_role,
                   g.name AS granted_by_name
            FROM document_access_grants dg
            JOIN documents d ON d.id = dg.document_id
            JOIN users u ON u.id = dg.user_id
            LEFT JOIN users g ON g.id = dg.granted_by
            WHERE {where_sql}
            ORDER BY dg.id DESC
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def has_pending_doc_access_request(con: sqlite3.Connection, document_id: int, user_id: int) -> bool:
    row = con.execute(
        """
        SELECT id FROM approval_requests
        WHERE action_type = 'confidential_share' AND resource_type = 'document'
          AND resource_id = ? AND requested_by = ? AND status = 'pending'
        LIMIT 1
        """,
        (document_id, user_id),
    ).fetchone()
    return row is not None


def list_private_documents_catalog(user_id: int) -> list[dict]:
    now = time.time()
    with session() as con:
        rows = con.execute(
            """
            SELECT d.id, d.filename, d.file_ext, d.access_tier, d.department, d.doc_type, d.indexed_at,
                   u.name AS uploaded_by_name,
                   EXISTS(
                       SELECT 1 FROM document_access_grants dg
                       WHERE dg.document_id = d.id AND dg.user_id = ?
                         AND dg.revoked_at IS NULL AND (dg.expires_at IS NULL OR dg.expires_at > ?)
                   ) AS has_grant,
                   EXISTS(
                       SELECT 1 FROM approval_requests ar
                       WHERE ar.action_type = 'confidential_share' AND ar.resource_type = 'document'
                         AND ar.resource_id = d.id AND ar.requested_by = ? AND ar.status = 'pending'
                   ) AS has_pending_request
            FROM documents d
            LEFT JOIN users u ON u.id = d.uploaded_by
            WHERE d.status = 'indexed' AND d.access_tier = 'admin_confidential'
            ORDER BY d.id DESC
            """,
            (user_id, now, user_id),
        ).fetchall()
    return [dict(r) for r in rows]


def get_document_by_id(doc_id: int) -> dict | None:
    with session() as con:
        row = con.execute(
            """
            SELECT d.*, u.name AS uploaded_by_name,
                   (SELECT COUNT(*) FROM document_chunks c WHERE c.document_id = d.id) AS chunk_count
            FROM documents d
            LEFT JOIN users u ON u.id = d.uploaded_by
            WHERE d.id = ?
            """,
            (doc_id,),
        ).fetchone()
    return dict(row) if row else None


def get_document_chunks_text(doc_id: int) -> list[dict]:
    with session() as con:
        rows = con.execute(
            """
            SELECT chunk_order, group_key, text
            FROM document_chunks
            WHERE document_id = ?
            ORDER BY chunk_order ASC
            """,
            (doc_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_document(con: sqlite3.Connection, doc_id: int) -> dict | None:
    row = con.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
    return dict(row) if row else None


def insert_document(
    con: sqlite3.Connection,
    *,
    filename: str,
    sha256: str,
    file_ext: str,
    storage_relpath: str,
    access_tier: str,
    department: str,
    property_id: int | None,
    doc_type: str,
    uploaded_by: int | None,
) -> int:
    cur = con.execute(
        """
        INSERT INTO documents(
            filename, sha256, file_ext, storage_relpath, access_tier, department,
            property_id, doc_type, uploaded_by, indexed_at, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'indexed')
        """,
        (filename, sha256, file_ext, storage_relpath, access_tier, department, property_id, doc_type, uploaded_by, time.time()),
    )
    return int(cur.lastrowid)


def insert_chunks(con: sqlite3.Connection, document_id: int, chunks: list[dict], embed_model: str) -> None:
    for c in chunks:
        cur = con.execute(
            """
            INSERT INTO document_chunks(
                document_id, chunk_order, group_key, text, metadata_json, embedding_json, embed_model, token_count
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                document_id,
                c["order"],
                c.get("group_key", ""),
                c["text"],
                json.dumps(c.get("metadata", {}), ensure_ascii=False),
                json.dumps(c.get("vec", [])),
                embed_model,
                len(c["text"].split()),
            ),
        )
        cid = int(cur.lastrowid)
        con.execute("INSERT INTO document_chunks_fts(chunk_id, text) VALUES (?, ?)", (cid, c["text"]))


def update_document_access(con: sqlite3.Connection, doc_id: int, access_tier: str, department: str) -> None:
    con.execute("UPDATE documents SET access_tier = ?, department = ? WHERE id = ?", (access_tier, department, doc_id))


def archive_document(con: sqlite3.Connection, doc_id: int) -> None:
    con.execute("UPDATE documents SET status = 'archived' WHERE id = ?", (doc_id,))
    con.execute(
        "DELETE FROM document_chunks_fts WHERE chunk_id IN (SELECT id FROM document_chunks WHERE document_id = ?)",
        (doc_id,),
    )


def fetch_scoped_chunks(
    allowed_tiers: tuple[str, ...],
    department: str | None,
    property_id: int | None = None,
    *,
    granted_doc_ids: list[int] | None = None,
) -> list[dict]:
    placeholders = ", ".join("?" for _ in allowed_tiers)
    params: list = list(allowed_tiers)
    if department is not None:
        scope_expr = f"(d.access_tier IN ({placeholders}) AND (d.access_tier = 'general' OR d.department = ?))"
        params.append(department)
    else:
        scope_expr = f"d.access_tier IN ({placeholders})"
    clean_grants = [int(g) for g in (granted_doc_ids or []) if int(g) > 0]
    if clean_grants:
        g_placeholders = ", ".join("?" for _ in clean_grants)
        scope_expr = f"({scope_expr} OR d.id IN ({g_placeholders}))"
        params.extend(clean_grants)
    prop_clause = ""
    if property_id is not None:
        prop_clause = "AND (d.property_id IS NULL OR d.property_id = ?)"
        params.append(property_id)

    with session() as con:
        rows = con.execute(
            f"""
            SELECT c.id, c.document_id, c.chunk_order, c.group_key, c.text, c.metadata_json, c.embedding_json,
                   d.filename, d.access_tier, d.department, d.doc_type
            FROM document_chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE d.status = 'indexed' AND {scope_expr} {prop_clause}
            ORDER BY c.document_id ASC, c.chunk_order ASC
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def fts_search_ids(fts_query: str, limit: int = 30) -> dict[int, float]:
    if not fts_query.strip():
        return {}
    with session() as con:
        try:
            rows = con.execute(
                """
                SELECT chunk_id, bm25(document_chunks_fts) AS score
                FROM document_chunks_fts
                WHERE document_chunks_fts MATCH ?
                ORDER BY score ASC
                LIMIT ?
                """,
                (fts_query, limit),
            ).fetchall()
        except sqlite3.OperationalError:
            return {}
    # bm25() in SQLite FTS5 returns negative numbers where more negative = better match
    return {int(r["chunk_id"]): max(0.01, -float(r["score"])) for r in rows}


def cache_get(cache_key: str, scope_hash: str) -> dict | None:
    now = time.time()
    with session(write=True) as con:
        row = con.execute(
            "SELECT * FROM rag_cache WHERE cache_key = ? AND scope_hash = ? AND expires_at > ?",
            (cache_key, scope_hash, now),
        ).fetchone()
        if not row:
            return None
        con.execute("UPDATE rag_cache SET hit_count = hit_count + 1 WHERE cache_key = ?", (cache_key,))
        return dict(row)


def cache_set(cache_key: str, scope_hash: str, answer_text: str, sources_json: str, ttl_seconds: int = 3600) -> None:
    now = time.time()
    with session(write=True) as con:
        con.execute(
            """
            INSERT OR REPLACE INTO rag_cache(cache_key, scope_hash, answer_text, sources_json, hit_count, created_at, expires_at)
            VALUES (?, ?, ?, ?, 1, ?, ?)
            """,
            (cache_key, scope_hash, answer_text, sources_json, now, now + ttl_seconds),
        )


def cache_invalidate_all(con: sqlite3.Connection) -> None:
    con.execute("DELETE FROM rag_cache")


# Conversations & Messages (strict user_id ownership)
def list_conversations(user_id: int) -> list[dict]:
    with session() as con:
        rows = con.execute(
            """
            SELECT id, user_id, title, context_property_id, context_unit_id, created_at, updated_at
            FROM conversations
            WHERE user_id = ? AND archived_at IS NULL
            ORDER BY updated_at DESC, id DESC
            LIMIT 50
            """,
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_conversation_for_user(con: sqlite3.Connection, conv_id: int, user_id: int) -> dict | None:
    row = con.execute(
        "SELECT * FROM conversations WHERE id = ? AND user_id = ? AND archived_at IS NULL",
        (conv_id, user_id),
    ).fetchone()
    return dict(row) if row else None


def create_conversation(con: sqlite3.Connection, user_id: int, title: str, context_unit_id: int | None = None) -> int:
    now = time.time()
    cur = con.execute(
        """
        INSERT INTO conversations(user_id, title, context_unit_id, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, title[:120], context_unit_id, now, now),
    )
    return int(cur.lastrowid)


def list_messages(con: sqlite3.Connection, conv_id: int) -> list[dict]:
    rows = con.execute("SELECT * FROM messages WHERE conversation_id = ? ORDER BY id ASC", (conv_id,)).fetchall()
    return [dict(r) for r in rows]


def insert_message(
    con: sqlite3.Connection,
    *,
    conversation_id: int,
    role: str,
    content: str,
    cards_json: str = "[]",
    sources_json: str = "[]",
    stats_json: str = "{}",
) -> int:
    now = time.time()
    cur = con.execute(
        """
        INSERT INTO messages(conversation_id, role, content, cards_json, sources_json, stats_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (conversation_id, role, content, cards_json, sources_json, stats_json, now),
    )
    con.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conversation_id))
    return int(cur.lastrowid)


def delete_conversation_for_user(con: sqlite3.Connection, conv_id: int, user_id: int) -> bool:
    cur = con.execute("DELETE FROM conversations WHERE id = ? AND user_id = ?", (conv_id, user_id))
    return cur.rowcount > 0


def insert_feedback(con: sqlite3.Connection, *, message_id: int, user_id: int, rating: int, reason: str) -> int:
    cur = con.execute(
        "INSERT INTO feedback(message_id, user_id, rating, reason, created_at) VALUES (?, ?, ?, ?, ?)",
        (message_id, user_id, rating, reason[:300], time.time()),
    )
    return int(cur.lastrowid)


def insert_agent_run(
    con: sqlite3.Connection,
    *,
    user_id: int,
    conversation_id: int | None,
    intent: str,
    tools_called: list[str],
    hitl_triggered: bool,
    model: str,
    latency_ms: int,
    status: str = "ok",
) -> int:
    cur = con.execute(
        """
        INSERT INTO agent_runs(
            user_id, conversation_id, intent, tools_called_json, hitl_triggered, model, latency_ms, status, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            conversation_id,
            intent,
            json.dumps(tools_called),
            1 if hitl_triggered else 0,
            model,
            latency_ms,
            status,
            time.time(),
        ),
    )
    return int(cur.lastrowid)


def list_agent_runs(limit: int = 50) -> list[dict]:
    safe_limit = max(1, min(int(limit), 200))
    with session() as con:
        rows = con.execute(
            """
            SELECT ar.*, u.email AS user_email
            FROM agent_runs ar JOIN users u ON u.id = ar.user_id
            ORDER BY ar.id DESC LIMIT ?
            """,
            (safe_limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def list_all_indexed_chunks() -> list[dict]:
    with session() as con:
        rows = con.execute(
            """
            SELECT c.id, c.document_id, c.text, c.embed_model
            FROM document_chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE d.status = 'indexed'
            ORDER BY c.id ASC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def update_chunk_embedding(con: sqlite3.Connection, chunk_id: int, vec: list[float], embed_model: str) -> None:
    con.execute(
        "UPDATE document_chunks SET embedding_json = ?, embed_model = ? WHERE id = ?",
        (json.dumps(vec), embed_model[:80], chunk_id),
    )


def get_rag_engine_metrics() -> dict:
    with session() as con:
        docs_total = int(con.execute("SELECT COUNT(*) FROM documents WHERE status = 'indexed'").fetchone()[0])
        chunks_total = int(
            con.execute(
                "SELECT COUNT(*) FROM document_chunks c JOIN documents d ON d.id = c.document_id WHERE d.status = 'indexed'"
            ).fetchone()[0]
        )
        embedded_chunks = int(
            con.execute(
                """
                SELECT COUNT(*)
                FROM document_chunks c
                JOIN documents d ON d.id = c.document_id
                WHERE d.status = 'indexed' AND c.embedding_json NOT IN ('', '[]')
                """
            ).fetchone()[0]
        )
        training_qa_docs = int(
            con.execute("SELECT COUNT(*) FROM documents WHERE status = 'indexed' AND doc_type = 'training_qa'").fetchone()[0]
        )
        cache_entries = int(con.execute("SELECT COUNT(*) FROM rag_cache").fetchone()[0])
    return {
        "documents_total": docs_total,
        "chunks_total": chunks_total,
        "embedded_chunks": embedded_chunks,
        "training_qa_docs": training_qa_docs,
        "cache_entries": cache_entries,
    }
