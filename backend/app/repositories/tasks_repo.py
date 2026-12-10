"""Parameterized repository for KEYRA Task Hub & scheduled items."""
from __future__ import annotations

import sqlite3
import time

from db.connection import session


def list_tasks(*, status: str | None = None, category: str | None = None) -> list[dict]:
    clauses: list[str] = []
    params: list = []
    if status:
        clauses.append("t.status = ?")
        params.append(status)
    if category:
        clauses.append("t.category = ?")
        params.append(category)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with session() as con:
        rows = con.execute(
            f"""
            SELECT t.*, u1.name AS assignee_name, u2.name AS created_by_name
            FROM tasks t
            LEFT JOIN users u1 ON u1.id = t.assignee_id
            LEFT JOIN users u2 ON u2.id = t.created_by
            {where_sql}
            ORDER BY CASE t.status WHEN 'done' THEN 2 ELSE 1 END,
                     CASE t.priority WHEN 'high' THEN 1 WHEN 'normal' THEN 2 ELSE 3 END,
                     t.id DESC
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def get_task(task_id: int) -> dict | None:
    with session() as con:
        row = con.execute(
            """
            SELECT t.*, u1.name AS assignee_name, u2.name AS created_by_name
            FROM tasks t
            LEFT JOIN users u1 ON u1.id = t.assignee_id
            LEFT JOIN users u2 ON u2.id = t.created_by
            WHERE t.id = ?
            """,
            (task_id,),
        ).fetchone()
    return dict(row) if row else None


def insert_task(
    con: sqlite3.Connection,
    *,
    title: str,
    description: str,
    category: str,
    priority: str,
    status: str,
    due_date: str,
    assignee_id: int | None,
    created_by: int | None,
    unit_code: str,
    meeting_at: str,
    meeting_link: str,
    calendar_state: str,
) -> int:
    now = time.time()
    cur = con.execute(
        """
        INSERT INTO tasks(
            title, description, category, priority, status, due_date, assignee_id, created_by,
            unit_code, meeting_at, meeting_link, outlook_sync_state, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            title[:160],
            description[:2000],
            category[:40],
            priority,
            status,
            due_date[:20],
            assignee_id,
            created_by,
            unit_code[:30],
            meeting_at[:30],
            meeting_link[:300],
            calendar_state[:30],
            now,
            now,
        ),
    )
    return int(cur.lastrowid)


def update_task(con: sqlite3.Connection, task_id: int, updates: dict) -> None:
    allowed = {"title", "description", "category", "priority", "status", "due_date", "unit_code", "meeting_at", "meeting_link", "outlook_sync_state"}
    sets: list[str] = []
    params: list = []
    for k, v in updates.items():
        if k == "calendar_state":
            k = "outlook_sync_state"
        if k in allowed:
            sets.append(f"{k} = ?")
            params.append(v)
    if not sets:
        return
    sets.append("updated_at = ?")
    params.append(time.time())
    params.append(task_id)
    con.execute(f"UPDATE tasks SET {', '.join(sets)} WHERE id = ?", params)


def delete_task(con: sqlite3.Connection, task_id: int) -> bool:
    cur = con.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    return cur.rowcount > 0
