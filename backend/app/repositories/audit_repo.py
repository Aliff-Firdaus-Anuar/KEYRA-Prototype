"""Append-only redacted audit log repository."""
from __future__ import annotations

import sqlite3
import time

from db.connection import session


def record_audit(
    con: sqlite3.Connection,
    *,
    actor_id: int | None,
    actor_email: str,
    action: str,
    resource_type: str = "",
    resource_id: str | int = "",
    detail_redacted: str = "",
    result: str = "ok",
    ip: str = "",
) -> None:
    con.execute(
        """
        INSERT INTO audit_log(
            ts, actor_id, actor_email, action, resource_type, resource_id, detail_redacted, result, ip
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            time.time(),
            actor_id,
            (actor_email or "")[:254],
            action[:80],
            resource_type[:60],
            str(resource_id)[:60],
            detail_redacted[:500],
            result[:20],
            (ip or "")[:64],
        ),
    )


def list_audit(limit: int = 100) -> list[dict]:
    safe_limit = max(1, min(int(limit), 500))
    with session() as con:
        rows = con.execute(
            """
            SELECT id, ts, actor_id, actor_email, action, resource_type, resource_id, detail_redacted, result, ip
            FROM audit_log
            ORDER BY id DESC
            LIMIT ?
            """,
            (safe_limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def list_audit_for_actor(actor_id: int, limit: int = 30) -> list[dict]:
    safe_limit = max(1, min(int(limit), 100))
    with session() as con:
        rows = con.execute(
            """
            SELECT id, ts, action, resource_type, resource_id, detail_redacted, result, ip
            FROM audit_log
            WHERE actor_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (actor_id, safe_limit),
        ).fetchall()
    return [dict(r) for r in rows]


def get_security_metrics_24h() -> dict:
    since = time.time() - 86400.0
    now = time.time()
    with session() as con:
        total_24h = int(
            con.execute("SELECT COUNT(*) AS c FROM audit_log WHERE ts >= ?", (since,)).fetchone()["c"]
        )
        failed_logins_24h = int(
            con.execute(
                "SELECT COUNT(*) AS c FROM audit_log WHERE ts >= ? AND action IN ('login_failed', 'reauth_failed', 'account_locked')",
                (since,),
            ).fetchone()["c"]
        )
        rbac_denials_24h = int(
            con.execute(
                "SELECT COUNT(*) AS c FROM audit_log WHERE ts >= ? AND (result = 'denied' OR action LIKE '%denied%' OR action LIKE '%blocked%')",
                (since,),
            ).fetchone()["c"]
        )
        admin_actions_24h = int(
            con.execute(
                "SELECT COUNT(*) AS c FROM audit_log WHERE ts >= ? AND action IN ('user_approved','user_role_updated','user_status_updated','backup_created','document_access_changed','approval_approved','approval_rejected','system_audit_run')",
                (since,),
            ).fetchone()["c"]
        )
        active_sessions = int(
            con.execute(
                "SELECT COUNT(*) AS c FROM sessions WHERE revoked_at IS NULL AND expires_at > ?",
                (now,),
            ).fetchone()["c"]
        )
        recent_rows = con.execute(
            """
            SELECT id, ts, actor_id, actor_email, action, resource_type, resource_id, detail_redacted, result, ip
            FROM audit_log
            ORDER BY id DESC
            LIMIT 40
            """
        ).fetchall()

    threat_level = "normal"
    if failed_logins_24h >= 5 or rbac_denials_24h >= 5:
        threat_level = "elevated"
    if failed_logins_24h >= 15:
        threat_level = "critical"

    return {
        "threat_level": threat_level,
        "total_events_24h": total_24h,
        "failed_logins_24h": failed_logins_24h,
        "rbac_denials_24h": rbac_denials_24h,
        "admin_actions_24h": admin_actions_24h,
        "active_sessions_count": active_sessions,
        "recent_events": [dict(r) for r in recent_rows],
    }


def get_rag_inventory_stats() -> dict:
    with session() as con:
        docs_total = int(
            con.execute("SELECT COUNT(*) AS c FROM documents WHERE status = 'indexed'").fetchone()["c"]
        )
        chunks_total = int(
            con.execute(
                "SELECT COUNT(*) AS c FROM document_chunks c JOIN documents d ON d.id = c.document_id WHERE d.status = 'indexed'"
            ).fetchone()["c"]
        )
        dept_rows = con.execute(
            "SELECT department, COUNT(*) AS count FROM documents WHERE status = 'indexed' GROUP BY department ORDER BY count DESC"
        ).fetchall()
        tier_rows = con.execute(
            "SELECT access_tier, COUNT(*) AS count FROM documents WHERE status = 'indexed' GROUP BY access_tier ORDER BY count DESC"
        ).fetchall()
    return {
        "documents_total": docs_total,
        "chunks_total": chunks_total,
        "by_department": [dict(r) for r in dept_rows],
        "by_tier": [dict(r) for r in tier_rows],
    }


def quick_check_db() -> str:
    with session() as con:
        row = con.execute("PRAGMA quick_check").fetchone()
    return str(row[0]) if row else "unknown"


def count_sample_template_docs() -> int:
    with session() as con:
        row = con.execute(
            "SELECT COUNT(*) AS c FROM documents WHERE status = 'indexed' AND doc_type = 'sample_template'"
        ).fetchone()
    return int(row["c"]) if row else 0
