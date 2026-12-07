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
