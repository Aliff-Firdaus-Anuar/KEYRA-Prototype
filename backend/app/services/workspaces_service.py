"""Department Workspaces & Cross-Department Sharing/Invite service."""
from __future__ import annotations

import re

from db.connection import session
from repositories import audit_repo, users_repo, workspaces_repo
from services import auth_service, security, system_ops_service
from services.errors import AppError
from services.rag import rag_service

VALID_ACCESS_LEVELS = frozenset({"owner", "editor", "viewer"})
VALID_POST_KINDS = frozenset({"brief", "decision", "task", "handoff"})
VALID_VISIBILITIES = frozenset({"department", "open"})

DEPARTMENT_LABELS = {
    "general": "General",
    "management": "Management",
    "pmo": "PMO",
    "leasing": "Leasing",
    "maintenance": "Maintenance",
    "finance": "Finance",
    "front_desk": "Front Desk",
    "hr": "Human Resources",
    "sales": "Sales",
    "it": "Information Technology",
    "project": "Project",
}
DEPT_SKILL_SLUGS = {
    "finance": "dept-finance",
    "hr": "dept-hr",
    "sales": "dept-sales",
    "it": "dept-it",
    "project": "dept-project",
    "pmo": "chief-of-staff",
}


def department_options() -> list[dict]:
    return [{"code": code, "label": DEPARTMENT_LABELS.get(code, code)} for code in auth_service.DEPARTMENTS]


def list_colleagues(actor: dict, query: str = "") -> list[dict]:
    return workspaces_repo.search_colleagues(query or "", exclude_user_id=actor["id"])


def _slugify(name: str, department_code: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:48].strip("-")
    return slug or department_code


def create_workspace(
    name: str,
    department_code: str,
    description: str,
    visibility: str,
    actor: dict,
    ip: str = "",
) -> dict:
    clean_name = security.sanitize_cell(name or "").strip()
    if len(clean_name) < 3:
        raise AppError(422, "Workspace name must be at least 3 characters.", "INVALID_NAME")
    dept = (department_code or "").strip().lower()
    if dept not in auth_service.DEPARTMENTS:
        raise AppError(422, "Invalid department selection.", "INVALID_DEPARTMENT")
    clean_desc = security.sanitize_cell(description or "").strip()
    if len(clean_desc) > 500:
        raise AppError(422, "Description must be at most 500 characters.", "INVALID_DESCRIPTION")
    clean_visibility = (visibility or "department").strip().lower()
    if clean_visibility not in VALID_VISIBILITIES:
        raise AppError(422, "Visibility must be 'department' or 'open'.", "INVALID_VISIBILITY")

    with session(write=True) as con:
        base_slug = _slugify(clean_name, dept)
        slug = base_slug
        suffix = 2
        while workspaces_repo.get_workspace_by_slug_in(con, slug):
            slug = f"{base_slug}-{suffix}"
            suffix += 1
        workspace_id = workspaces_repo.create_workspace(
            con,
            slug=slug,
            name=clean_name[:120],
            department_code=dept,
            description=clean_desc,
            skill_slug=DEPT_SKILL_SLUGS.get(dept, ""),
            visibility=clean_visibility,
        )
        workspaces_repo.upsert_member(
            con,
            workspace_id=workspace_id,
            user_id=actor["id"],
            access_level="owner",
            invited_by=actor["id"],
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="workspace_created",
            resource_type="workspace",
            resource_id=workspace_id,
            detail_redacted=f"slug={slug} dept={dept} visibility={clean_visibility}",
            ip=ip,
        )

    ws = workspaces_repo.get_workspace(workspace_id)
    return {
        **(ws or {}),
        "member_count": 1,
        "post_count": 0,
        "my_access": "owner",
        "can_manage": True,
        "can_post": True,
        "is_shared_invite": False,
    }


def _can_access_workspace(ws: dict, actor: dict, membership: dict | None) -> bool:
    if actor.get("role") in ("super_admin", "pmo_manager"):
        return True
    if ws.get("visibility") == "open":
        return True
    if ws.get("department_code") == actor.get("department"):
        return True
    return membership is not None


def _can_manage_workspace(ws: dict, actor: dict, membership: dict | None) -> bool:
    if actor.get("role") in ("super_admin", "pmo_manager"):
        return True
    if membership and membership.get("access_level") == "owner":
        return True
    return ws.get("department_code") == actor.get("department")


def _can_post(ws: dict, actor: dict, membership: dict | None) -> bool:
    if _can_manage_workspace(ws, actor, membership):
        return True
    if membership and membership.get("access_level") in ("owner", "editor"):
        return True
    return ws.get("visibility") == "open"


def list_workspaces_for_actor(actor: dict) -> list[dict]:
    workspaces_repo.ensure_default_workspaces()
    all_ws = workspaces_repo.list_workspaces()
    visible: list[dict] = []
    for ws in all_ws:
        membership = workspaces_repo.get_membership(ws["id"], actor["id"])
        if not _can_access_workspace(ws, actor, membership):
            continue
        my_access = "admin" if actor.get("role") in ("super_admin", "pmo_manager") else (
            membership["access_level"]
            if membership
            else ("department" if ws["department_code"] == actor.get("department") else "open")
        )
        visible.append(
            {
                **ws,
                "my_access": my_access,
                "can_manage": _can_manage_workspace(ws, actor, membership),
                "can_post": _can_post(ws, actor, membership),
                "is_shared_invite": membership is not None and ws["department_code"] != actor.get("department"),
            }
        )
    return visible


def get_workspace_detail(workspace_id: int, actor: dict) -> dict:
    workspaces_repo.ensure_default_workspaces()
    ws = workspaces_repo.get_workspace(workspace_id)
    if not ws:
        raise AppError(404, "Workspace not found.", "NOT_FOUND")
    membership = workspaces_repo.get_membership(workspace_id, actor["id"])
    if not _can_access_workspace(ws, actor, membership):
        raise AppError(403, "Forbidden: you do not have access to this department workspace.", "FORBIDDEN")

    members = workspaces_repo.list_members(workspace_id)
    posts = workspaces_repo.list_posts(workspace_id)
    skills = {s["slug"]: s for s in system_ops_service.list_installed_skills()}
    dept_docs = rag_service.list_documents(actor, department=ws["department_code"])

    return {
        "workspace": {
            **ws,
            "can_manage": _can_manage_workspace(ws, actor, membership),
            "can_post": _can_post(ws, actor, membership),
        },
        "members": members,
        "posts": posts,
        "skill": skills.get(ws.get("skill_slug") or ""),
        "vault_doc_count": len(dept_docs),
    }


def invite_member(workspace_id: int, email_or_username: str, access_level: str, actor: dict, ip: str = "") -> dict:
    if access_level not in VALID_ACCESS_LEVELS:
        raise AppError(422, "Invalid workspace access_level.", "INVALID_ACCESS_LEVEL")
    ws = workspaces_repo.get_workspace(workspace_id)
    if not ws:
        raise AppError(404, "Workspace not found.", "NOT_FOUND")
    actor_mem = workspaces_repo.get_membership(workspace_id, actor["id"])
    if not _can_manage_workspace(ws, actor, actor_mem):
        raise AppError(403, "Forbidden: only department leads or managers can share this workspace.", "FORBIDDEN")

    target_email = auth_service.normalize_company_email(email_or_username)
    with session(write=True) as con:
        target_user = users_repo.get_by_email_with_hash(con, target_email)
        if not target_user or target_user.get("status") != "active":
            raise AppError(404, f"Active colleague '{target_email}' not found.", "USER_NOT_FOUND")
        workspaces_repo.upsert_member(
            con,
            workspace_id=workspace_id,
            user_id=target_user["id"],
            access_level=access_level,
            invited_by=actor["id"],
        )
        if target_user["id"] != actor["id"]:
            workspaces_repo.insert_invite_notification(
                con,
                user_id=target_user["id"],
                workspace_id=workspace_id,
                workspace_name=ws["name"],
                inviter_name=actor["name"],
            )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="workspace_member_invited",
            resource_type="workspace",
            resource_id=workspace_id,
            detail_redacted=f"invited={target_email} level={access_level}",
            ip=ip,
        )
    return {"members": workspaces_repo.list_members(workspace_id)}


def remove_member(workspace_id: int, target_user_id: int, actor: dict, ip: str = "") -> None:
    ws = workspaces_repo.get_workspace(workspace_id)
    if not ws:
        raise AppError(404, "Workspace not found.", "NOT_FOUND")
    actor_mem = workspaces_repo.get_membership(workspace_id, actor["id"])
    if not _can_manage_workspace(ws, actor, actor_mem):
        raise AppError(403, "Forbidden: only workspace owners or managers can revoke sharing.", "FORBIDDEN")

    with session(write=True) as con:
        deleted = workspaces_repo.delete_member(con, workspace_id, target_user_id)
        if not deleted:
            raise AppError(404, "Shared member entry not found.", "NOT_FOUND")
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="workspace_member_removed",
            resource_type="workspace",
            resource_id=workspace_id,
            detail_redacted=f"removed_user_id={target_user_id}",
            ip=ip,
        )


def create_post(workspace_id: int, kind: str, title: str, body: str, actor: dict, ip: str = "") -> dict:
    if kind not in VALID_POST_KINDS:
        raise AppError(422, "Invalid post kind.", "INVALID_KIND")
    clean_title = security.sanitize_cell(title).strip()
    clean_body = security.sanitize_cell(body).strip()
    if len(clean_title) < 2:
        raise AppError(422, "Title must be at least 2 characters.", "INVALID_TITLE")

    ws = workspaces_repo.get_workspace(workspace_id)
    if not ws:
        raise AppError(404, "Workspace not found.", "NOT_FOUND")
    actor_mem = workspaces_repo.get_membership(workspace_id, actor["id"])
    if not _can_post(ws, actor, actor_mem):
        raise AppError(403, "Viewers cannot publish posts in this workspace.", "FORBIDDEN")

    with session(write=True) as con:
        post_id = workspaces_repo.insert_post(
            con,
            workspace_id=workspace_id,
            author_id=actor["id"],
            kind=kind,
            title=clean_title,
            body=clean_body,
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="workspace_post_created",
            resource_type="workspace",
            resource_id=workspace_id,
            detail_redacted=f"post_id={post_id} kind={kind}",
            ip=ip,
        )
    return {"post_id": post_id, "posts": workspaces_repo.list_posts(workspace_id)}
