"""Parameterized SQLite repository for PAC Department Workspaces, Memberships & Posts."""
from __future__ import annotations

import sqlite3
import time

from db.connection import session

DEFAULT_WORKSPACES = [
    (
        "finance",
        "Finance & Treasury Desk",
        "finance",
        "Rent roll reconciliation, arrears aging collections, deposit liability escrow, and Board Pack reporting.",
        "dept-finance",
        "department",
    ),
    (
        "hr",
        "Human Resources & Talent",
        "hr",
        "Staff onboarding, shift roster planning, RBAC role mapping, and PDPA-protected employee manuals.",
        "dept-hr",
        "department",
    ),
    (
        "sales",
        "Commercial Sales & Leasing",
        "sales",
        "Leasing pipeline, 90-day renewal radar, tenant mix optimization, and yield proposals.",
        "dept-sales",
        "department",
    ),
    (
        "it",
        "IT & Information Security",
        "it",
        "Hourly GFS backups, 24h intrusion telemetry, and static code security.",
        "dept-it",
        "department",
    ),
    (
        "project",
        "Project & Engineering",
        "project",
        "Renovation fit-out permits, M&E preventive maintenance, 4h contractor SLAs, and CAPEX gates.",
        "dept-project",
        "department",
    ),
    (
        "property-ops",
        "PAC Property Operations",
        "pmo",
        "Cross-functional building command center uniting Management, PMO, Maintenance, Leasing, and Front Desk.",
        "chief-of-staff",
        "open",
    ),
]


def ensure_default_workspaces() -> None:
    now = time.time()
    with session(write=True) as con:
        for slug, name, dept, desc, skill_slug, visibility in DEFAULT_WORKSPACES:
            con.execute(
                """
                INSERT OR IGNORE INTO workspaces(slug, name, department_code, description, skill_slug, visibility, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (slug, name, dept, desc, skill_slug, visibility, now),
            )


def list_workspaces() -> list[dict]:
    with session() as con:
        rows = con.execute(
            """
            SELECT w.*,
                   (SELECT COUNT(*) FROM workspace_members m WHERE m.workspace_id = w.id) AS member_count,
                   (SELECT COUNT(*) FROM workspace_posts p WHERE p.workspace_id = w.id) AS post_count
            FROM workspaces w
            ORDER BY w.id ASC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def get_workspace(workspace_id: int) -> dict | None:
    with session() as con:
        row = con.execute("SELECT * FROM workspaces WHERE id = ?", (workspace_id,)).fetchone()
    return dict(row) if row else None


def get_workspace_by_slug_in(con: sqlite3.Connection, slug: str) -> dict | None:
    row = con.execute("SELECT * FROM workspaces WHERE slug = ?", (slug,)).fetchone()
    return dict(row) if row else None


def create_workspace(
    con: sqlite3.Connection,
    *,
    slug: str,
    name: str,
    department_code: str,
    description: str,
    skill_slug: str,
    visibility: str,
) -> int:
    cur = con.execute(
        """
        INSERT INTO workspaces(slug, name, department_code, description, skill_slug, visibility, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (slug, name, department_code, description, skill_slug, visibility, time.time()),
    )
    return int(cur.lastrowid)


def search_colleagues(query: str, *, exclude_user_id: int, limit: int = 100) -> list[dict]:
    safe_limit = max(1, min(int(limit), 200))
    clauses = ["status = 'active'", "id != ?"]
    params: list = [exclude_user_id]
    cleaned = (query or "").strip()
    if cleaned:
        like = f"%{cleaned}%"
        clauses.append("(lower(name) LIKE lower(?) OR lower(email) LIKE lower(?) OR lower(department) LIKE lower(?) OR lower(job_title) LIKE lower(?))")
        params.extend([like, like, like, like])
    where = "WHERE " + " AND ".join(clauses)
    with session() as con:
        rows = con.execute(
            f"""
            SELECT id, email, name, role, department, job_title
            FROM users
            {where}
            ORDER BY name ASC
            LIMIT ?
            """,
            [*params, safe_limit],
        ).fetchall()
    return [dict(r) for r in rows]


def get_membership(workspace_id: int, user_id: int) -> dict | None:
    with session() as con:
        row = con.execute(
            "SELECT * FROM workspace_members WHERE workspace_id = ? AND user_id = ?",
            (workspace_id, user_id),
        ).fetchone()
    return dict(row) if row else None


def list_members(workspace_id: int) -> list[dict]:
    with session() as con:
        rows = con.execute(
            """
            SELECT m.workspace_id, m.user_id, m.access_level, m.invited_by, m.joined_at,
                   u.email, u.name, u.role, u.department, u.job_title
            FROM workspace_members m
            JOIN users u ON u.id = m.user_id
            WHERE m.workspace_id = ?
            ORDER BY CASE m.access_level WHEN 'owner' THEN 1 WHEN 'editor' THEN 2 ELSE 3 END, u.name ASC
            """,
            (workspace_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def upsert_member(
    con: sqlite3.Connection,
    *,
    workspace_id: int,
    user_id: int,
    access_level: str,
    invited_by: int | None,
) -> None:
    con.execute(
        """
        INSERT INTO workspace_members(workspace_id, user_id, access_level, invited_by, joined_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(workspace_id, user_id) DO UPDATE SET
            access_level = excluded.access_level,
            invited_by = excluded.invited_by
        """,
        (workspace_id, user_id, access_level, invited_by, time.time()),
    )


def delete_member(con: sqlite3.Connection, workspace_id: int, user_id: int) -> bool:
    cur = con.execute(
        "DELETE FROM workspace_members WHERE workspace_id = ? AND user_id = ?",
        (workspace_id, user_id),
    )
    return cur.rowcount > 0


def list_posts(workspace_id: int, limit: int = 40) -> list[dict]:
    safe_limit = max(1, min(int(limit), 100))
    with session() as con:
        rows = con.execute(
            """
            SELECT p.*, u.name AS author_name, u.email AS author_email, u.department AS author_department
            FROM workspace_posts p
            LEFT JOIN users u ON u.id = p.author_id
            WHERE p.workspace_id = ?
            ORDER BY p.pinned DESC, p.id DESC
            LIMIT ?
            """,
            (workspace_id, safe_limit),
        ).fetchall()
    return [dict(r) for r in rows]


def insert_post(
    con: sqlite3.Connection,
    *,
    workspace_id: int,
    author_id: int | None,
    kind: str,
    title: str,
    body: str,
) -> int:
    cur = con.execute(
        """
        INSERT INTO workspace_posts(workspace_id, author_id, kind, title, body, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (workspace_id, author_id, kind, title[:140], body[:2500], time.time()),
    )
    return int(cur.lastrowid)


def insert_invite_notification(
    con: sqlite3.Connection,
    *,
    user_id: int,
    workspace_id: int,
    workspace_name: str,
    inviter_name: str,
) -> None:
    dedupe = f"ws_invite_{workspace_id}_{int(time.time())}"
    con.execute(
        """
        INSERT INTO notifications(user_id, kind, title, body, link, resource_type, resource_id, dedupe_key, created_at)
        VALUES (?, 'workspace_invite', ?, ?, '/workspaces', 'workspace', ?, ?, ?)
        """,
        (
            user_id,
            f"Shared Workspace Access: {workspace_name}",
            f"{inviter_name} invited you to collaborate inside the {workspace_name} workspace.",
            str(workspace_id),
            dedupe,
            time.time(),
        ),
    )
