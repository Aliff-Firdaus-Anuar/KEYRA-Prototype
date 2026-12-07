"""Proactive Alert Feed service: SLA risks, overdue arrears, lease expiries, and HITL approvals with EN/BM messages."""
from __future__ import annotations

from urllib.parse import quote

from services import approvals_service, finance_service, leasing_service, maintenance_service, tasks_service


def _wa_url(text: str) -> str:
    return f"https://wa.me/?text={quote(text)}"


def get_proactive_alerts(actor: dict) -> dict:
    role = actor.get("role", "front_desk")
    alerts: list[dict] = []

    # 1. Maintenance SLA Breaches & At-Risk Work Orders (all roles)
    wos = maintenance_service.list_work_orders()
    for w in wos:
        if w["status"] in ("resolved", "closed"):
            continue
        state = w.get("sla_state")
        if state in ("breached", "at_risk"):
            sev = "critical" if state == "breached" else "warning"
            unit_label = f"{w['property_code']} {w['unit_code'] or 'Common'}"
            alerts.append(
                {
                    "id": f"wo-{w['id']}",
                    "kind": "sla",
                    "severity": sev,
                    "title": f"{w['ticket_no']} ({w['severity'].upper()}) — {w['title']}",
                    "detail": f"{unit_label} · SLA {state.replace('_', ' ')} ({w.get('sla_remaining_minutes', 0)}m remaining)",
                    "route": "/maintenance",
                    "action_label": "Open Maintenance",
                }
            )

    # 2. Financial & Leasing Alerts (hidden for maintenance_tech)
    if role != "maintenance_tech":
        arrears = finance_service.get_arrears_aging()
        for inv in arrears.get("overdue_invoices", [])[:15]:
            days = int(inv.get("days_overdue") or 0)
            if days < 15:
                continue
            sev = "critical" if days >= 60 else "warning"
            tenant = inv.get("tenant_company") or inv.get("tenant_name") or "Tenant"
            unit = f"{inv['property_code']} {inv['unit_code']}"
            bal = float(inv["balance_rm"])
            msg_en = (
                f"Dear {tenant}, gentle reminder from Glenmarie Properties Finance regarding {inv['invoice_no']} "
                f"for {unit}: RM {bal:,.2f} is {days} days overdue (due {inv['due_date']}). Kindly settle via FPX or bank transfer."
            )
            msg_ms = (
                f"Kepada {tenant}, peringatan mesra daripada Kewangan Glenmarie Properties bagi invois {inv['invoice_no']} "
                f"({unit}): baki RM {bal:,.2f} telah melebihi {days} hari (tarikh akhir {inv['due_date']}). Mohon selesaikan pembayaran."
            )
            alerts.append(
                {
                    "id": f"inv-{inv['id']}",
                    "kind": "arrears",
                    "severity": sev,
                    "title": f"{inv['invoice_no']} · {tenant} ({days}d overdue)",
                    "detail": f"{unit} · Outstanding RM {bal:,.2f} ({inv['bucket']})",
                    "route": "/finance",
                    "action_label": "Open Ledger",
                    "wa_message_en": msg_en,
                    "wa_message_ms": msg_ms,
                    "wa_url_en": _wa_url(msg_en),
                    "wa_url_ms": _wa_url(msg_ms),
                }
            )

        lease_alerts = leasing_service.get_lifecycle_alerts()
        for rf in lease_alerts.get("refunds_due_30d", []):
            days_left = rf.get("days_remaining")
            sev = "critical" if (days_left is not None and days_left <= 7) else "warning"
            tenant = rf.get("tenant_name") or "Tenant"
            unit = f"{rf['property_code']} {rf['unit_code']}"
            held = float(rf["security_deposit_rm"]) + float(rf["utility_deposit_rm"])
            alerts.append(
                {
                    "id": f"refund-{rf['notice_id']}",
                    "kind": "deposit_refund",
                    "severity": sev,
                    "title": f"30-Day Refund SLA · {unit} ({rf['lease_no']})",
                    "detail": f"{tenant} · Due {rf['refund_due_date']} ({days_left}d) · Deposits Held RM {held:,.2f}",
                    "route": "/tenancies",
                    "action_label": "Review Lease",
                }
            )

        for exp in lease_alerts.get("expiring_90d", []):
            days_left = int(exp["days_remaining"])
            sev = "warning" if days_left <= 60 else "info"
            tenant = exp.get("tenant_company") or exp.get("tenant_name") or "Tenant"
            unit = f"{exp['property_code']} {exp['unit_code']}"
            msg_en = (
                f"Dear {tenant}, your tenancy {exp['lease_no']} for {unit} expires on {exp['end_date']} "
                f"({days_left} days left). Please advise Leasing if you wish to renew."
            )
            msg_ms = (
                f"Kepada {tenant}, tempoh pajakan {exp['lease_no']} bagi {unit} akan tamat pada {exp['end_date']} "
                f"(tinggal {days_left} hari). Sila maklumkan pasukan Sewaan jika ingin memperbaharui."
            )
            alerts.append(
                {
                    "id": f"exp-{exp['id']}",
                    "kind": "lease_expiry",
                    "severity": sev,
                    "title": f"Expiring Lease ({days_left}d) · {unit}",
                    "detail": f"{tenant} · Ends {exp['end_date']} · RM {float(exp['monthly_rent_rm']):,.2f}/mo",
                    "route": "/tenancies",
                    "action_label": "Open Tenancies",
                    "wa_message_en": msg_en,
                    "wa_message_ms": msg_ms,
                    "wa_url_en": _wa_url(msg_en),
                    "wa_url_ms": _wa_url(msg_ms),
                }
            )

    # 3. Pending HITL Approvals
    pending = approvals_service.list_requests(status="pending")
    if pending:
        alerts.append(
            {
                "id": "hitl-pending",
                "kind": "approval",
                "severity": "warning",
                "title": f"{len(pending)} HITL Approval Request(s) Awaiting Review",
                "detail": f"Top item: #{pending[0]['id']} {pending[0]['title']} (RM {float(pending[0]['amount_rm']):,.2f})",
                "route": "/approvals",
                "action_label": "Open Inbox",
            }
        )

    # 4. Overdue Tasks & Upcoming Outlook/Teams Meetings
    task_feed = tasks_service.list_tasks_with_reminders()
    for t in task_feed.get("tasks", []):
        if t.get("is_overdue"):
            alerts.append(
                {
                    "id": f"task-overdue-{t['id']}",
                    "kind": "task_overdue",
                    "severity": "critical",
                    "title": f"Overdue Task: {t['title']}",
                    "detail": f"Due {t['due_date']} | {t['category']} | priority {t['priority']}",
                    "route": "/tasks",
                    "action_label": "Open Task Hub",
                }
            )
        elif t.get("has_meeting") and t.get("status") != "done":
            alerts.append(
                {
                    "id": f"meeting-{t['id']}",
                    "kind": "meeting",
                    "severity": "info",
                    "title": f"Meeting Reminder: {t['title']}",
                    "detail": f"Scheduled {t['meeting_at']} | Outlook / Teams .ics ready",
                    "route": "/tasks",
                    "action_label": "View Meeting",
                }
            )

    order = {"critical": 0, "warning": 1, "info": 2}
    alerts.sort(key=lambda a: order.get(a["severity"], 9))
    counts = {
        "critical": sum(1 for a in alerts if a["severity"] == "critical"),
        "warning": sum(1 for a in alerts if a["severity"] == "warning"),
        "info": sum(1 for a in alerts if a["severity"] == "info"),
        "total": len(alerts),
    }
    return {"counts": counts, "alerts": alerts}
