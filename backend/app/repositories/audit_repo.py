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


def get_telemetry_timeseries_24h() -> dict:
    """Build 24 hourly telemetry buckets + action & AI intent breakdowns from audit_log and agent_runs."""
    from datetime import datetime

    now = time.time()
    cur_hour_start = int(now // 3600) * 3600
    window_start = cur_hour_start - 23 * 3600

    buckets: dict[int, dict] = {}
    for idx in range(24):
        b_ts = window_start + idx * 3600
        buckets[b_ts] = {
            "hour_ts": b_ts,
            "hour_label": datetime.fromtimestamp(b_ts).strftime("%H:00"),
            "total_events": 0,
            "alert_events": 0,
            "ai_queries": 0,
            "latency_sum": 0,
        }

    with session() as con:
        audit_rows = con.execute(
            "SELECT ts, action, result FROM audit_log WHERE ts >= ?",
            (float(window_start),),
        ).fetchall()
        agent_rows = con.execute(
            "SELECT created_at, intent, latency_ms FROM agent_runs WHERE created_at >= ?",
            (float(window_start),),
        ).fetchall()
        action_rows = con.execute(
            """
            SELECT action, COUNT(*) AS count
            FROM audit_log
            WHERE ts >= ?
            GROUP BY action
            ORDER BY count DESC
            LIMIT 6
            """,
            (float(window_start),),
        ).fetchall()
        intent_rows = con.execute(
            """
            SELECT intent, COUNT(*) AS count, ROUND(AVG(latency_ms), 0) AS avg_latency_ms
            FROM agent_runs
            WHERE created_at >= ?
            GROUP BY intent
            ORDER BY count DESC
            LIMIT 6
            """,
            (float(window_start),),
        ).fetchall()

    for r in audit_rows:
        bts = int(float(r["ts"]) // 3600) * 3600
        if bts in buckets:
            buckets[bts]["total_events"] += 1
            act = str(r["action"] or "")
            if r["result"] != "ok" or any(k in act for k in ("fail", "denied", "blocked", "lock")):
                buckets[bts]["alert_events"] += 1

    for r in agent_rows:
        bts = int(float(r["created_at"]) // 3600) * 3600
        if bts in buckets:
            buckets[bts]["ai_queries"] += 1
            buckets[bts]["latency_sum"] += int(r["latency_ms"] or 0)

    hourly: list[dict] = []
    for b_ts in sorted(buckets.keys()):
        b = buckets[b_ts]
        avg_lat = round(b["latency_sum"] / b["ai_queries"]) if b["ai_queries"] > 0 else 0
        hourly.append({
            "hour_label": b["hour_label"],
            "total_events": b["total_events"],
            "alert_events": b["alert_events"],
            "ai_queries": b["ai_queries"],
            "avg_latency_ms": avg_lat,
        })

    return {
        "hourly": hourly,
        "action_breakdown_24h": [dict(r) for r in action_rows],
        "ai_intent_breakdown_24h": [
            {"intent": r["intent"], "count": int(r["count"]), "avg_latency_ms": int(r["avg_latency_ms"] or 0)}
            for r in intent_rows
        ],
    }
