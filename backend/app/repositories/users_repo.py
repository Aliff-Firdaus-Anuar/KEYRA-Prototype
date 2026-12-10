"""Parameterized repository for users, sessions, and account lockout flags."""
from __future__ import annotations

import sqlite3
import time

from db.connection import session

_USER_PUBLIC_COLS = (
    "id, email, name, role, department, status, job_title, office_location, phone, "
    "voice_enabled, avatar_updated_at, created_at, approved_at, approved_by, last_login"
)


def get_by_id(con: sqlite3.Connection, user_id: int) -> dict | None:
    row = con.execute(f"SELECT {_USER_PUBLIC_COLS} FROM users WHERE id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def get_by_email_with_hash(con: sqlite3.Connection, email: str) -> dict | None:
    row = con.execute(
        f"SELECT {_USER_PUBLIC_COLS}, password_hash FROM users WHERE email = ?",
        (email,),
    ).fetchone()
    return dict(row) if row else None


def get_directory_preview_by_email(email: str) -> dict | None:
    with session() as con:
        row = con.execute(
            """
            SELECT name, email, role, department, job_title, office_location
            FROM users
            WHERE email = ? AND status = 'active'
            """,
            (email,),
        ).fetchone()
    return dict(row) if row else None


def update_user_profile(
    con: sqlite3.Connection,
    user_id: int,
    *,
    name: str | None = None,
    department: str | None = None,
    job_title: str,
    office_location: str,
    phone: str,
) -> None:
    if name and department:
        con.execute(
            "UPDATE users SET name = ?, department = ?, job_title = ?, office_location = ?, phone = ? WHERE id = ?",
            (name[:100], department[:40], job_title[:80], office_location[:120], phone[:40], user_id),
        )
    elif department:
        con.execute(
            "UPDATE users SET department = ?, job_title = ?, office_location = ?, phone = ? WHERE id = ?",
            (department[:40], job_title[:80], office_location[:120], phone[:40], user_id),
        )
    elif name:
        con.execute(
            "UPDATE users SET name = ?, job_title = ?, office_location = ?, phone = ? WHERE id = ?",
            (name[:100], job_title[:80], office_location[:120], phone[:40], user_id),
        )
    else:
        con.execute(
            "UPDATE users SET job_title = ?, office_location = ?, phone = ? WHERE id = ?",
            (job_title[:80], office_location[:120], phone[:40], user_id),
        )


def set_avatar_updated_at(con: sqlite3.Connection, user_id: int, updated_at: float | None) -> None:
    con.execute("UPDATE users SET avatar_updated_at = ? WHERE id = ?", (updated_at, user_id))


def list_users() -> list[dict]:
    with session() as con:
        rows = con.execute(
            f"SELECT {_USER_PUBLIC_COLS} FROM users ORDER BY CASE status WHEN 'pending' THEN 0 WHEN 'active' THEN 1 ELSE 2 END, id ASC"
        ).fetchall()
    return [dict(r) for r in rows]


OFFICE_LOCATIONS = (
    "Wisma DRB-Hicom - Level 1",
    "Wisma DRB-Hicom - Level 2",
    "Wisma DRB-Hicom - Level 3",
    "Wisma DRB-Hicom - Level 4",
    "Wisma DRB-Hicom - Level 5",
    "Wisma DRB-Hicom - Level 6",
)

_DEFAULT_OFFICES = {
    "management": "Wisma DRB-Hicom - Level 6",
    "pmo": "Wisma DRB-Hicom - Level 5",
    "finance": "Wisma DRB-Hicom - Level 4",
    "hr": "Wisma DRB-Hicom - Level 3",
    "it": "Wisma DRB-Hicom - Level 3",
    "leasing": "Wisma DRB-Hicom - Level 2",
    "sales": "Wisma DRB-Hicom - Level 2",
    "project": "Wisma DRB-Hicom - Level 2",
    "maintenance": "Wisma DRB-Hicom - Level 1",
    "front_desk": "Wisma DRB-Hicom - Level 1",
    "general": "Wisma DRB-Hicom - Level 1",
}


def create_user(
    con: sqlite3.Connection,
    *,
    email: str,
    name: str,
    password_hash: str,
    role: str = "front_desk",
    department: str = "front_desk",
    status: str = "pending",
    job_title: str = "",
    office_location: str = "",
    phone: str = "",
    approved_by: int | None = None,
) -> int:
    now = time.time()
    approved_at = now if status == "active" else None
    resolved_office = (office_location or _DEFAULT_OFFICES.get(department, OFFICE_LOCATIONS[0])).strip()
    cur = con.execute(
        """
        INSERT INTO users(
            email, name, password_hash, role, department, status,
            job_title, office_location, phone, created_at, approved_at, approved_by
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (email, name, password_hash, role, department, status, job_title, resolved_office, phone, now, approved_at, approved_by),
    )
    uid = int(cur.lastrowid)
    con.execute("INSERT OR IGNORE INTO account_flags(user_id) VALUES (?)", (uid,))
    con.execute("INSERT OR IGNORE INTO notification_prefs(user_id) VALUES (?)", (uid,))
    return uid


def update_user_approval(
    con: sqlite3.Connection,
    *,
    user_id: int,
    role: str,
    department: str,
    approved_by: int,
) -> None:
    con.execute(
        """
        UPDATE users
        SET status = 'active', role = ?, department = ?, approved_at = ?, approved_by = ?
        WHERE id = ?
        """,
        (role, department, time.time(), approved_by, user_id),
    )


def update_user_role_dept(con: sqlite3.Connection, *, user_id: int, role: str, department: str) -> None:
    con.execute("UPDATE users SET role = ?, department = ? WHERE id = ?", (role, department, user_id))


def update_user_status(con: sqlite3.Connection, *, user_id: int, status: str) -> None:
    con.execute("UPDATE users SET status = ? WHERE id = ?", (status, user_id))


def update_user_password(con: sqlite3.Connection, *, user_id: int, password_hash: str) -> None:
    con.execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id))


def touch_last_login(con: sqlite3.Connection, user_id: int) -> None:
    con.execute("UPDATE users SET last_login = ? WHERE id = ?", (time.time(), user_id))


def get_account_flags(con: sqlite3.Connection, user_id: int) -> dict:
    row = con.execute(
        "SELECT user_id, must_change_password, failed_attempts, locked_until FROM account_flags WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    if row:
        return dict(row)
    con.execute("INSERT OR IGNORE INTO account_flags(user_id) VALUES (?)", (user_id,))
    return {"user_id": user_id, "must_change_password": 0, "failed_attempts": 0, "locked_until": None}


def set_failed_attempts(
    con: sqlite3.Connection, user_id: int, attempts: int, locked_until: float | None
) -> None:
    con.execute(
        "UPDATE account_flags SET failed_attempts = ?, locked_until = ? WHERE user_id = ?",
        (attempts, locked_until, user_id),
    )


def clear_failed_attempts(con: sqlite3.Connection, user_id: int) -> None:
    con.execute(
        "UPDATE account_flags SET failed_attempts = 0, locked_until = NULL WHERE user_id = ?",
        (user_id,),
    )


def create_session(
    con: sqlite3.Connection,
    *,
    token_hash: str,
    user_id: int,
    csrf_token: str,
    ip: str,
    user_agent: str,
    expires_at: float,
) -> None:
    now = time.time()
    con.execute(
        """
        INSERT INTO sessions(token_hash, user_id, csrf_token, ip, user_agent, created_at, expires_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (token_hash, user_id, csrf_token, ip[:64], user_agent[:200], now, expires_at),
    )


def get_session_with_user(token_hash: str) -> dict | None:
    now = time.time()
    with session() as con:
        row = con.execute(
            """
            SELECT s.token_hash, s.csrf_token, s.expires_at, s.revoked_at, s.last_reauth_at,
                   u.id, u.email, u.name, u.role, u.department, u.status, u.job_title,
                   u.office_location, u.phone, u.avatar_updated_at
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ? AND s.revoked_at IS NULL AND s.expires_at > ?
            """,
            (token_hash, now),
        ).fetchone()
    return dict(row) if row else None


def revoke_session(con: sqlite3.Connection, token_hash: str) -> None:
    con.execute("UPDATE sessions SET revoked_at = ? WHERE token_hash = ? AND revoked_at IS NULL", (time.time(), token_hash))


def revoke_all_user_sessions(con: sqlite3.Connection, user_id: int) -> None:
    con.execute("UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL", (time.time(), user_id))


def touch_session_reauth(con: sqlite3.Connection, token_hash: str) -> float:
    now = time.time()
    con.execute("UPDATE sessions SET last_reauth_at = ? WHERE token_hash = ?", (now, token_hash))
    return now
