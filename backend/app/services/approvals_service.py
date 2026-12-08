"""Human-in-the-Loop (HITL) Approval Inbox with role + step-up gating and atomic execution."""
from __future__ import annotations

import json
import time

from db.connection import session
from repositories import audit_repo, finance_repo, leasing_repo, maintenance_repo, rag_repo
from services import security
from services.errors import AppError

ACTION_TYPES = (
    "vendor_spend",
    "deposit_refund",
    "deposit_deduction",
    "fee_waiver",
    "lease_termination",
    "sublet_request",
    "confidential_share",
)
FINANCE_STEPUP_ACTIONS = frozenset({"deposit_refund", "deposit_deduction", "fee_waiver"})
OPS_APPROVAL_ACTIONS = frozenset({"lease_termination", "sublet_request"})


def list_rules() -> list[dict]:
    return finance_repo.list_approval_rules()


def list_requests(status: str | None = None) -> list[dict]:
    if status and status not in ("pending", "approved", "rejected", "expired"):
        raise AppError(422, "Invalid approval status filter.", "INVALID_STATUS")
    return finance_repo.list_approval_requests(status=status)


def create_request(data: dict, actor: dict, ip: str = "") -> dict:
    action_type = (data.get("action_type") or "").strip().lower()
    if action_type not in ACTION_TYPES:
        raise AppError(422, "Unsupported approval action_type.", "INVALID_ACTION_TYPE")
    resource_type = security.sanitize_cell(data.get("resource_type", "")).lower()
    resource_id = int(data["resource_id"])
    title = security.sanitize_cell(data.get("title", ""))
    if not resource_type or not title:
        raise AppError(422, "resource_type and title are required.", "INVALID_REQUEST")
    amount = round(float(data.get("amount_rm") or 0.0), 2)
    if amount < 0:
        raise AppError(422, "amount_rm cannot be negative.", "INVALID_AMOUNT")

    payload_obj = data.get("payload") if isinstance(data.get("payload"), dict) else {}
    rule_key = f"{action_type}_any" if action_type != "vendor_spend" else "vendor_spend_over_500"

    with session(write=True) as con:
        rid = finance_repo.create_approval_request(
            con,
            rule_key=rule_key,
            action_type=action_type,
            resource_type=resource_type,
            resource_id=resource_id,
            title=title,
            payload_json=json.dumps(payload_obj, ensure_ascii=False),
            amount_rm=amount,
            requested_by=actor["id"],
            requested_by_ai=1 if data.get("requested_by_ai") else 0,
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="approval_requested",
            resource_type="approval_request",
            resource_id=rid,
            detail_redacted=f"action={action_type} rm={amount:.2f}",
            ip=ip,
        )
        return finance_repo.get_approval_request(con, rid)


def _check_approver_authority(req: dict, actor: dict, has_stepup: bool) -> None:
    role = actor["role"]
    atype = req["action_type"]
    amount = float(req["amount_rm"] or 0.0)

    if atype in FINANCE_STEPUP_ACTIONS:
        if role not in ("super_admin", "finance_officer"):
            raise AppError(403, "Only Finance Officer or Super Admin can decide financial approvals.", "FORBIDDEN")
        if not has_stepup:
            raise AppError(403, "Step-up password confirmation required.", "STEPUP_REQUIRED")
        return

    if atype == "vendor_spend":
        if amount > 2000.0:
            if role != "super_admin":
                raise AppError(403, "Vendor spend above RM 2,000 requires Super Admin approval.", "FORBIDDEN")
            if not has_stepup:
                raise AppError(403, "Step-up password confirmation required.", "STEPUP_REQUIRED")
        else:
            if role not in ("super_admin", "pmo_manager"):
                raise AppError(403, "Only PMO Manager or Super Admin can approve vendor spend.", "FORBIDDEN")
        return

    if atype in OPS_APPROVAL_ACTIONS:
        if role not in ("super_admin", "pmo_manager"):
            raise AppError(403, "Only PMO Manager or Super Admin can decide tenancy approvals.", "FORBIDDEN")
        return

    if role != "super_admin":
        raise AppError(403, "Super Admin approval required.", "FORBIDDEN")


def _apply_approved_side_effect(con, req: dict, actor: dict) -> None:
    atype = req["action_type"]
    res_type = req["resource_type"]
    res_id = int(req["resource_id"])
    amount = round(float(req["amount_rm"] or 0.0), 2)
    try:
        payload = json.loads(req.get("payload_json") or "{}")
    except ValueError:
        payload = {}

    if atype == "fee_waiver" and res_type == "invoice":
        inv = finance_repo.get_invoice(con, res_id)
        if not inv:
            raise AppError(404, "Target invoice not found.", "NOT_FOUND")
        new_waived = round(float(inv["waived_rm"]) + amount, 2)
        new_total = round(max(0.0, float(inv["subtotal_rm"]) + float(inv["late_interest_rm"]) - new_waived), 2)
        paid = float(inv["paid_rm"])
        new_status = "paid" if paid >= new_total - 0.005 else ("partial" if paid > 0 else "unpaid")
        finance_repo.update_invoice_amounts(
            con,
            res_id,
            late_interest_rm=float(inv["late_interest_rm"]),
            waived_rm=new_waived,
            total_rm=new_total,
            paid_rm=paid,
            status=new_status,
        )

    elif atype in ("deposit_refund", "deposit_deduction") and res_type == "lease":
        lease = leasing_repo.get_lease(con, res_id)
        if not lease:
            raise AppError(404, "Target lease not found.", "NOT_FOUND")
        dep_type = str(payload.get("deposit_type") or "security").lower()
        if dep_type not in ("security", "utility", "renovation"):
            dep_type = "security"
        existing = leasing_repo.list_deposits(con, res_id)
        held = sum(
            float(d["amount_rm"]) if d["entry_type"] == "received" else -float(d["amount_rm"])
            for d in existing
            if d["deposit_type"] == dep_type
        )
        if amount > held + 0.005:
            raise AppError(422, f"Insufficient {dep_type} deposit balance (RM {held:.2f}).", "INSUFFICIENT_DEPOSIT")
        entry_type = "refund" if atype == "deposit_refund" else "deduction"
        leasing_repo.insert_deposit_entry(
            con,
            lease_id=res_id,
            unit_id=lease["unit_id"],
            deposit_type=dep_type,
            entry_type=entry_type,
            amount_rm=amount,
            description=security.sanitize_cell(payload.get("description") or req["title"]),
            recorded_by=actor["id"],
        )

    elif atype == "vendor_spend" and res_type == "work_order":
        wo = maintenance_repo.get_work_order(con, res_id)
        if wo and wo["status"] == "awaiting_approval":
            maintenance_repo.update_work_order(
                con,
                res_id,
                {"status": "in_progress", "requires_approval": 0, "responded_at": wo.get("responded_at") or time.time()},
            )
            maintenance_repo.add_comment(
                con,
                work_order_id=res_id,
                author_id=actor["id"],
                author_name=actor["name"],
                kind="status_change",
                body=f"HITL Approval #{req['id']} granted by {actor['name']} (RM {amount:.2f}).",
            )

    elif atype == "confidential_share" and res_type == "document":
        doc = rag_repo.get_document(con, res_id)
        if not doc:
            raise AppError(404, "Target document not found.", "NOT_FOUND")
        target_uid = int(payload.get("requester_id") or req.get("requested_by") or 0)
        if target_uid <= 0:
            raise AppError(422, "Missing requester user for document access grant.", "INVALID_REQUESTER")
        grant_note = security.sanitize_cell(str(payload.get("reason") or req["title"]))
        rag_repo.grant_document_access(
            con,
            document_id=res_id,
            user_id=target_uid,
            granted_by=actor["id"],
            approval_request_id=int(req["id"]),
            note=grant_note,
        )
        rag_repo.cache_invalidate_all(con)
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="document_access_granted",
            resource_type="document",
            resource_id=res_id,
            detail_redacted=f"user_id={target_uid} file={doc['filename']}",
        )


def decide_request(
    request_id: int,
    decision: str,
    note: str,
    actor: dict,
    *,
    has_stepup: bool,
    ip: str = "",
) -> dict:
    if decision not in ("approved", "rejected"):
        raise AppError(422, "Decision must be approved or rejected.", "INVALID_DECISION")

    with session(write=True) as con:
        req = finance_repo.get_approval_request(con, request_id)
        if not req:
            raise AppError(404, "Approval request not found.", "NOT_FOUND")
        if req["status"] != "pending":
            raise AppError(409, f"Approval request is already {req['status']}.", "ALREADY_DECIDED")

        _check_approver_authority(req, actor, has_stepup)

        if decision == "approved":
            _apply_approved_side_effect(con, req, actor)

        clean_note = security.sanitize_cell(note)
        finance_repo.decide_approval_request(
            con,
            request_id=request_id,
            status=decision,
            reviewed_by=actor["id"],
            decision_note=clean_note,
        )
        audit_repo.record_audit(
            con,
            actor_id=actor["id"],
            actor_email=actor["email"],
            action="approval_decided",
            resource_type="approval_request",
            resource_id=request_id,
            detail_redacted=f"action={req['action_type']} decision={decision} rm={float(req['amount_rm']):.2f}",
            ip=ip,
        )
        return finance_repo.get_approval_request(con, request_id)
