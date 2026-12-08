"""Parameterized repository for Safe AI Training Studio Q&A pairs & staff feedback."""
from __future__ import annotations

import sqlite3
import time

from db.connection import session


def list_pairs(limit: int = 60) -> list[dict]:
    safe_limit = max(1, min(int(limit), 200))
    with session() as con:
        rows = con.execute(
            """
            SELECT t.*, u1.name AS submitted_by_name, u2.name AS reviewed_by_name
            FROM training_pairs t
            LEFT JOIN users u1 ON u1.id = t.submitted_by
            LEFT JOIN users u2 ON u2.id = t.reviewed_by
            ORDER BY CASE t.status WHEN 'pending' THEN 1 WHEN 'approved' THEN 2 ELSE 3 END, t.id DESC
            LIMIT ?
            """,
            (safe_limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def list_approved_pairs() -> list[dict]:
    with session() as con:
        rows = con.execute(
            "SELECT * FROM training_pairs WHERE status = 'approved' ORDER BY id ASC"
        ).fetchall()
    return [dict(r) for r in rows]


def get_pair(pair_id: int) -> dict | None:
    with session() as con:
        row = con.execute("SELECT * FROM training_pairs WHERE id = ?", (pair_id,)).fetchone()
    return dict(row) if row else None


def insert_pair(
    con: sqlite3.Connection,
    *,
    question: str,
    approved_answer: str,
    department: str,
    source_message_id: int | None,
    submitted_by: int | None,
    source_document_id: int | None = None,
) -> int:
    cur = con.execute(
        """
        INSERT INTO training_pairs(
            question, approved_answer, department, source_message_id, source_document_id,
            status, submitted_by, created_at
        ) VALUES (?, ?, ?, ?, ?, 'pending', ?, ?)
        """,
        (
            question[:1000],
            approved_answer[:4000],
            department[:40],
            source_message_id,
            source_document_id,
            submitted_by,
            time.time(),
        ),
    )
    return int(cur.lastrowid)


def update_pair_review(con: sqlite3.Connection, *, pair_id: int, status: str, reviewed_by: int | None) -> None:
    con.execute(
        "UPDATE training_pairs SET status = ?, reviewed_by = ?, reviewed_at = ? WHERE id = ?",
        (status, reviewed_by, time.time(), pair_id),
    )


def list_recent_feedback(limit: int = 25) -> list[dict]:
    safe_limit = max(1, min(int(limit), 100))
    with session() as con:
        rows = con.execute(
            """
            SELECT f.id, f.message_id, f.rating, f.reason, f.created_at,
                   u.email AS user_email, m.content AS message_excerpt,
                   (
                       SELECT m2.content
                       FROM messages m2
                       WHERE m2.conversation_id = m.conversation_id
                         AND m2.role = 'user'
                         AND m2.id < m.id
                       ORDER BY m2.id DESC
                       LIMIT 1
                   ) AS user_question
            FROM feedback f
            JOIN users u ON u.id = f.user_id
            JOIN messages m ON m.id = f.message_id
            ORDER BY f.id DESC
            LIMIT ?
            """,
            (safe_limit,),
        ).fetchall()
    return [dict(r) for r in rows]
