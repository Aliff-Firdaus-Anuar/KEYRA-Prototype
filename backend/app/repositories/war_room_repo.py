"""Parameterized repository for AI War Room missions, specialist messages & Telegram dispatches."""
from __future__ import annotations

import sqlite3
import time

from db.connection import session


def list_missions(limit: int = 30) -> list[dict]:
    safe_limit = max(1, min(int(limit), 100))
    with session() as con:
        rows = con.execute(
            """
            SELECT m.*, u1.name AS requested_by_name, u2.name AS approved_by_name,
                   (SELECT COUNT(*) FROM war_room_messages msg WHERE msg.mission_id = m.id) AS message_count
            FROM war_room_missions m
            LEFT JOIN users u1 ON u1.id = m.requested_by
            LEFT JOIN users u2 ON u2.id = m.approved_by
            ORDER BY m.id DESC
            LIMIT ?
            """,
            (safe_limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_mission(mission_id: int) -> dict | None:
    with session() as con:
        row = con.execute(
            """
            SELECT m.*, u1.name AS requested_by_name, u2.name AS approved_by_name
            FROM war_room_missions m
            LEFT JOIN users u1 ON u1.id = m.requested_by
            LEFT JOIN users u2 ON u2.id = m.approved_by
            WHERE m.id = ?
            """,
            (mission_id,),
        ).fetchone()
    return dict(row) if row else None


def list_messages(mission_id: int) -> list[dict]:
    with session() as con:
        rows = con.execute(
            "SELECT * FROM war_room_messages WHERE mission_id = ? ORDER BY id ASC",
            (mission_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def insert_mission(
    con: sqlite3.Connection,
    *,
    title: str,
    prompt: str,
    requested_by: int | None,
    status: str = "awaiting_approval",
    decision_summary: str = "",
) -> int:
    cur = con.execute(
        """
        INSERT INTO war_room_missions(title, prompt, requested_by, status, decision_summary, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (title[:160], prompt[:3000], requested_by, status, decision_summary[:2000], time.time()),
    )
    return int(cur.lastrowid)


def insert_message(
    con: sqlite3.Connection,
    *,
    mission_id: int,
    agent_role: str,
    agent_name: str,
    stance: str,
    content: str,
) -> int:
    cur = con.execute(
        """
        INSERT INTO war_room_messages(mission_id, agent_role, agent_name, stance, content, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (mission_id, agent_role[:60], agent_name[:80], stance[:30], content[:2500], time.time()),
    )
    return int(cur.lastrowid)


def update_mission_decision(
    con: sqlite3.Connection,
    *,
    mission_id: int,
    status: str,
    decision_summary: str,
    approved_by: int | None,
) -> None:
    con.execute(
        """
        UPDATE war_room_missions
        SET status = ?, decision_summary = ?, approved_by = ?, approved_at = ?
        WHERE id = ?
        """,
        (status, decision_summary[:2000], approved_by, time.time(), mission_id),
    )


def insert_telegram_dispatch(
    con: sqlite3.Connection,
    *,
    event_kind: str,
    severity: str,
    redacted_message: str,
    delivered: bool,
    status_note: str,
) -> int:
    cur = con.execute(
        """
        INSERT INTO telegram_dispatches(event_kind, severity, redacted_message, delivered, status_note, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (event_kind[:60], severity[:20], redacted_message[:1500], 1 if delivered else 0, status_note[:200], time.time()),
    )
    return int(cur.lastrowid)


def list_telegram_dispatches(limit: int = 30) -> list[dict]:
    safe_limit = max(1, min(int(limit), 100))
    with session() as con:
        rows = con.execute(
            "SELECT * FROM telegram_dispatches ORDER BY id DESC LIMIT ?",
            (safe_limit,),
        ).fetchall()
    return [dict(r) for r in rows]
