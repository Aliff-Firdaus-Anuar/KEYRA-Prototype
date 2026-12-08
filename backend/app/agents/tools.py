"""Level 2/3 scoped property tools: read-only Unit/Lease/Finance lookups, SLA triage, PDF & VLM extraction."""
from __future__ import annotations

import base64
import json
import re
from datetime import date, timedelta

from services import (
    analytics_service,
    approvals_service,
    finance_service,
    leasing_service,
    maintenance_service,
    portfolio_service,
    system_ops_service,
    tasks_service,
)
from services.errors import AppError
from services.rag import ollama_client, readers

_UNIT_CODE_RE = re.compile(r"\b([A-Z]\d?-\d{2}-\d{2}|[A-Z]\d?-\d{2})\b", re.I)
_COMPACT_UNIT_RE = re.compile(r"\b([A-Za-z])(\d{2})(\d{2})\b")
_SPACED_UNIT_RE = re.compile(r"\b([A-Za-z])[-\s](\d{1,2})[-\s](\d{2})\b")


def extract_unit_code(text: str) -> str | None:
    raw = text or ""
    m = _UNIT_CODE_RE.search(raw)
    if m:
        return m.group(1).upper()
    cm = _COMPACT_UNIT_RE.search(raw)
    if cm:
        return f"{cm.group(1).upper()}-{cm.group(2)}-{cm.group(3)}"
    sm = _SPACED_UNIT_RE.search(raw)
    if sm and sm.group(1).upper() not in ("R", "M"):
        return f"{sm.group(1).upper()}-{int(sm.group(2)):02d}-{sm.group(3)}"
    return None


def resolve_unit(unit_code: str | None = None, unit_id: int | None = None) -> dict | None:
    units = portfolio_service.list_units()
    if unit_id is not None:
        return next((u for u in units if u["id"] == unit_id), None)
    if unit_code:
        target = unit_code.strip().upper()
        return next((u for u in units if u["unit_code"].upper() == target), None)
    return None


def tool_get_unit_360(unit_code: str | None = None, unit_id: int | None = None) -> dict | None:
    u = resolve_unit(unit_code=unit_code, unit_id=unit_id)
    if not u:
        return None
    u360 = portfolio_service.get_unit_360(u["id"])
    invs = finance_service.list_invoices(unit_id=u["id"])
    unpaid_rm = round(sum(float(i.get("balance_rm") or 0.0) for i in invs if i["status"] in ("unpaid", "partial")), 2)
    open_wos = [w for w in u360.get("work_orders", []) if w["status"] not in ("resolved", "closed")]
    lease = u360.get("active_lease")

    return {
        "type": "Unit360Card",
        "unit_id": u["id"],
        "property_code": u["property_code"],
        "unit_code": u["unit_code"],
        "occupancy_status": u["occupancy_status"],
        "tenant_name": (lease.get("tenant_company") or lease.get("tenant_name")) if lease else None,
        "lease_no": lease.get("lease_no") if lease else None,
        "lease_end_date": lease.get("end_date") if lease else None,
        "monthly_rent_rm": lease.get("monthly_rent_rm") if lease else u["base_rent_rm"],
        "deposits_held_rm": u360["deposit_summary_rm"]["total_held_rm"],
        "unpaid_arrears_rm": unpaid_rm,
        "open_work_orders": len(open_wos),
    }


def tool_compute_deposit_refund(unit_code: str | None = None, unit_id: int | None = None) -> dict | None:
    u = resolve_unit(unit_code=unit_code, unit_id=unit_id)
    if not u:
        return None
    u360 = portfolio_service.get_unit_360(u["id"])
    lease = u360.get("active_lease")
    if not lease:
        return None

    invs = finance_service.list_invoices(unit_id=u["id"])
    unpaid_rm = round(sum(float(i.get("balance_rm") or 0.0) for i in invs if i["status"] in ("unpaid", "partial")), 2)
    sec = float(u360["deposit_summary_rm"]["security"])
    util = float(u360["deposit_summary_rm"]["utility"])
    reno = float(u360["deposit_summary_rm"]["renovation"])
    total_held = round(sec + util + reno, 2)
    # Deterministic arithmetic self-check
    net_refund = round(max(0.0, total_held - unpaid_rm), 2)
    notices = u360.get("notices") or []
    refund_due = next((n["refund_due_date"] for n in notices if n.get("refund_due_date")), "")

    return {
        "type": "DepositRefundCard",
        "unit_id": u["id"],
        "unit_code": u["unit_code"],
        "property_code": u["property_code"],
        "lease_id": lease["id"],
        "lease_no": lease["lease_no"],
        "tenant_name": lease.get("tenant_company") or lease.get("tenant_name"),
        "security_held_rm": sec,
        "utility_held_rm": util,
        "renovation_held_rm": reno,
        "total_held_rm": total_held,
        "arrears_deduction_rm": unpaid_rm,
        "net_refund_rm": net_refund,
        "refund_due_date": refund_due,
    }


def tool_triage_maintenance(text: str, unit_code: str | None = None, unit_id: int | None = None) -> dict:
    low = (text or "").lower()
    if any(w in low for w in ("leak", "bocor", "flood", "banjir", "trip", "blackout", "lift", "lif", "entrap", "fire", "api", "burst", "paip")):
        severity = "emergency"
        sla_hours = 4
    elif any(w in low for w in ("no water", "tiada air", "aircond", "ac ", "hvac", "panas", "sejuk", "urgent", "segera")):
        severity = "urgent"
        sla_hours = 24
    else:
        severity = "normal"
        sla_hours = 72

    if any(w in low for w in ("pipe", "paip", "leak", "bocor", "water", "air ", "sink", "toilet", "plumb")):
        category = "plumbing"
    elif any(w in low for w in ("electric", "elektrik", "power", "trip", "light", "lampu", "breaker", "socket")):
        category = "electrical"
    elif any(w in low for w in ("lift", "lif", "elevator")):
        category = "lift"
    elif any(w in low for w in ("aircond", "air-cond", "hvac", "chiller", "fcu", "penghawa")):
        category = "aircond"
    elif any(w in low for w in ("fire", "api", "smoke", "sprinkler", "bomba")):
        category = "fire_safety"
    else:
        category = "general"

    responsibility = "common_area" if any(w in low for w in ("corridor", "lobby", "lift", "lif", "common", "riser", "roof")) else "landlord"
    if any(w in low for w in ("tenant", "penyewa", "split unit", "inside unit")):
        responsibility = "tenant"

    u = resolve_unit(unit_code=unit_code, unit_id=unit_id)
    vendors = maintenance_service.list_vendors(trade=category, approved_only=True)
    if not vendors:
        vendors = maintenance_service.list_vendors(approved_only=True)
    vendor = vendors[0] if vendors else None

    props = portfolio_service.list_properties()
    prop_id = u["property_id"] if u else (props[0]["id"] if props else 1)
    prop_code = u["property_code"] if u else (props[0]["code"] if props else "GPG")

    return {
        "type": "SlaStatusCard",
        "property_id": prop_id,
        "property_code": prop_code,
        "unit_id": u["id"] if u else None,
        "unit_code": u["unit_code"] if u else None,
        "title": (text.strip()[:90] if text.strip() else f"{category.title()} defect triage"),
        "category": category,
        "severity": severity,
        "sla_hours": sla_hours,
        "responsibility": responsibility,
        "vendor_id": vendor["id"] if vendor else None,
        "suggested_vendor": vendor["company_name"] if vendor else "Unassigned",
        "vendor_hotline": vendor["hotline_24h"] if vendor else "",
        "estimated_cost_rm": vendor["callout_fee_rm"] if vendor else 0.0,
    }


def tool_draft_bilingual_notice(
    text: str,
    unit_code: str | None = None,
    unit_id: int | None = None,
    lang: str = "en",
) -> dict:
    u = resolve_unit(unit_code=unit_code, unit_id=unit_id)
    u360 = portfolio_service.get_unit_360(u["id"]) if u else None
    lease = u360.get("active_lease") if u360 else None
    tenant_name = (lease.get("tenant_company") or lease.get("tenant_name")) if lease else "Valued Tenant"
    unit_label = f"{u['property_code']} · {u['unit_code']}" if u else "Your Leased Unit"
    lease_no = lease["lease_no"] if lease else "N/A"
    end_date = lease["end_date"] if lease else (date.today() + timedelta(days=60)).isoformat()

    invs = finance_service.list_invoices(unit_id=u["id"]) if u else []
    arrears_rm = round(sum(float(i.get("balance_rm") or 0.0) for i in invs if i["status"] in ("unpaid", "partial")), 2)
    dep_total = u360["deposit_summary_rm"]["total_held_rm"] if u360 else 0.0
    net_refund = round(max(0.0, dep_total - arrears_rm), 2)

    low = (text or "").lower()
    is_term = any(w in low for w in ("terminat", "tamat", "move out", "keluar", "notis"))
    if lang == "ms":
        if is_term:
            subject = f"Pengesahan Notis Penamatan Sewaan 60 Hari — {unit_label} ({lease_no})"
            body = (
                f"Kepada {tenant_name},\n\n"
                f"Pihak Pengurusan Glenmarie Properties mengesahkan penerimaan notis penamatan bertulis 60 hari bagi unit {unit_label} (Pajakan {lease_no}), berkuat kuasa pada {end_date}.\n\n"
                f"Ringkasan Deposit & Baki Semasa:\n"
                f"- Jumlah Deposit Dipegang: RM {dep_total:,.2f}\n"
                f"- Tunggakan Semasa: RM {arrears_rm:,.2f}\n"
                f"- Anggaran Baki Pulangan Bersih (selepas pemeriksaan keluar): RM {net_refund:,.2f}\n\n"
                f"Mengikut SOP Sewaan Glenmarie [1], pemeriksaan keluar bersama akan dijadualkan sebelum penyerahan kunci dan baki deposit akan dipulangkan dalam tempoh 30 hari selepas tamat tempoh sewaan.\n\n"
                f"Yang benar,\nPejabat Pengurusan Hartanah (PMO) Glenmarie Properties"
            )
        else:
            subject = f"Notis Peringatan Sewaan & Akaun — {unit_label} ({lease_no})"
            body = (
                f"Kepada {tenant_name},\n\n"
                f"Merujuk kepada unit {unit_label} (Pajakan {lease_no}), sila ambil maklum bahawa baki belum jelas semasa adalah RM {arrears_rm:,.2f}.\n"
                f"Sila hubungi pasukan Kewangan kami sekiranya pembayaran telah dibuat.\n\n"
                f"Yang benar,\nPejabat Pengurusan Hartanah Glenmarie Properties"
            )
    else:
        if is_term:
            subject = f"60-Day Tenancy Termination & Deposit Refund Timeline — {unit_label} ({lease_no})"
            body = (
                f"Dear {tenant_name},\n\n"
                f"Glenmarie Properties acknowledges your 60-day written termination notice for {unit_label} (Lease {lease_no}), effective {end_date}.\n\n"
                f"Preliminary Deposit Summary:\n"
                f"- Total Deposits Held: RM {dep_total:,.2f}\n"
                f"- Outstanding Arrears: RM {arrears_rm:,.2f}\n"
                f"- Estimated Net Refund (subject to joint move-out inspection): RM {net_refund:,.2f}\n\n"
                f"Per Glenmarie Tenancy SOP [1], deposits are refunded within 30 days after move-out inspection and settlement of outstanding charges.\n\n"
                f"Regards,\nGlenmarie Properties Management Office (PMO)"
            )
        else:
            subject = f"Tenancy Account & Renewal Notice — {unit_label} ({lease_no})"
            body = (
                f"Dear {tenant_name},\n\n"
                f"This is a courtesy notice regarding {unit_label} (Lease {lease_no}, expiring {end_date}). "
                f"Your current outstanding balance is RM {arrears_rm:,.2f}.\n"
                f"Please contact our Leasing or Finance desk at least 3 months prior to expiry if you wish to renew.\n\n"
                f"Regards,\nGlenmarie Properties Management Office"
            )

    return {
        "type": "DraftNoticeCard",
        "lang": lang,
        "unit_code": u["unit_code"] if u else "",
        "subject": subject,
        "body": body,
    }


def tool_approval_gate_summary() -> dict:
    pending = approvals_service.list_requests(status="pending")
    return {
        "type": "ApprovalGateCard",
        "pending_count": len(pending),
        "items": [
            {
                "id": r["id"],
                "action_type": r["action_type"],
                "title": r["title"],
                "amount_rm": r["amount_rm"],
            }
            for r in pending[:5]
        ],
    }


def tool_extract_lease_pdf(file_bytes: bytes, filename: str) -> dict:
    text = readers.extract_text(filename, file_bytes)
    if not text.strip():
        raise AppError(422, "Could not extract text from uploaded lease file.", "EMPTY_LEASE_FILE")

    if ollama_client.is_up():
        prompt = (
            "Extract JSON only with keys: tenant_name, unit_code, start_date (YYYY-MM-DD), "
            "end_date (YYYY-MM-DD), monthly_rent_rm (number), security_deposit_rm (number), "
            "utility_deposit_rm (number), special_clauses (list of strings). Text:\n" + text[:5000]
        )
        raw = ollama_client.chat([{"role": "user", "content": prompt}], temperature=0.0)
        if raw:
            m = re.search(r"\{.*\}", raw, re.S)
            if m:
                try:
                    parsed = json.loads(m.group(0))
                    if isinstance(parsed, dict) and parsed.get("monthly_rent_rm"):
                        return {"source": "ollama", "filename": filename, "draft": parsed}
                except ValueError:
                    pass

    # Deterministic structured fallback extractor
    tenant_m = re.search(r"(?:Tenant|Penyewa)\s*[:\-]\s*(.+)", text, re.I)
    unit_m = _UNIT_CODE_RE.search(text)
    dates = re.findall(r"\b(\d{4}-\d{2}-\d{2})\b", text)
    rent_m = re.search(r"(?:Monthly\s*Rent|Rental|Sewa\s*Bulanan)\s*[:\-]?\s*RM\s*([\d,]+(?:\.\d{1,2})?)", text, re.I)
    sec_m = re.search(r"(?:Security\s*Deposit|Deposit\s*Keselamatan)\s*[:\-]?\s*RM\s*([\d,]+(?:\.\d{1,2})?)", text, re.I)
    util_m = re.search(r"(?:Utility\s*Deposit|Deposit\s*Utiliti)\s*[:\-]?\s*RM\s*([\d,]+(?:\.\d{1,2})?)", text, re.I)

    rent_val = float(rent_m.group(1).replace(",", "")) if rent_m else 0.0
    sec_val = float(sec_m.group(1).replace(",", "")) if sec_m else round(rent_val * 2.0, 2)
    util_val = float(util_m.group(1).replace(",", "")) if util_m else round(rent_val * 0.5, 2)

    return {
        "source": "deterministic_extractor",
        "filename": filename,
        "draft": {
            "tenant_name": tenant_m.group(1).strip()[:120] if tenant_m else "",
            "unit_code": unit_m.group(1).upper() if unit_m else "",
            "start_date": dates[0] if len(dates) >= 1 else "",
            "end_date": dates[1] if len(dates) >= 2 else "",
            "monthly_rent_rm": rent_val,
            "security_deposit_rm": sec_val,
            "utility_deposit_rm": util_val,
            "special_clauses": [
                line.strip()
                for line in text.splitlines()
                if any(k in line.lower() for k in ("sublet", "notice", "deposit", "renovation", "parking"))
            ][:5],
        },
    }


def _validate_image_magic(image_bytes: bytes) -> None:
    if not image_bytes or len(image_bytes) > 10 * 1024 * 1024:
        raise AppError(422, "Image must be between 1 byte and 10 MB.", "INVALID_IMAGE_SIZE")
    is_jpeg = image_bytes.startswith(b"\xff\xd8\xff")
    is_png = image_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    is_webp = image_bytes[:4] == b"RIFF" and image_bytes[8:12] == b"WEBP"
    if not (is_jpeg or is_png or is_webp):
        raise AppError(422, "Only valid JPEG, PNG, or WebP photos are accepted.", "INVALID_IMAGE_FORMAT")


def tool_triage_defect_photo(image_bytes: bytes, filename: str, note: str = "", unit_code: str | None = None) -> dict:
    _validate_image_magic(image_bytes)
    triage_text = note.strip() or f"Defect photo inspection ({filename})"
    if ollama_client.is_up():
        b64 = base64.b64encode(image_bytes).decode("ascii")
        vlm = ollama_client.vision_chat(
            f"Inspect this building/property defect photo. Note: {note}. Briefly describe the issue, trade (plumbing/electrical/aircond/lift/civil), and severity (emergency/urgent/normal).",
            b64,
        )
        if vlm:
            triage_text = vlm
    card = tool_triage_maintenance(triage_text, unit_code=unit_code)
    card["vision_notes"] = triage_text[:300]
    return card


def tool_portfolio_kpi_snapshot() -> dict:
    """Return live portfolio KPI metrics and per-property breakdown."""
    bi = analytics_service.get_bi_dataset()
    k = bi.get("kpis") or {}
    props = [
        {
            "property_code": p.get("property_code"),
            "property_name": p.get("property_name"),
            "occupancy_pct": round(float(p.get("occupancy_pct") or 0.0), 1),
            "monthly_rent_roll_rm": round(float(p.get("monthly_rent_roll_rm") or 0.0), 2),
            "arrears_rm": round(float(p.get("arrears_rm") or 0.0), 2),
        }
        for p in (bi.get("by_property") or [])[:4]
    ]
    return {
        "type": "PortfolioKpiCard",
        "occupancy_pct": round(float(k.get("occupancy_pct") or 0.0), 1),
        "occupied_units": int(k.get("occupied_units") or 0),
        "total_units": int(k.get("total_units") or 0),
        "monthly_rent_roll_rm": round(float(k.get("monthly_rent_roll_rm") or 0.0), 2),
        "total_arrears_rm": round(float(k.get("total_arrears_rm") or 0.0), 2),
        "total_deposits_rm": round(float(k.get("total_deposits_rm") or 0.0), 2),
        "open_work_orders": int(k.get("open_work_orders") or 0),
        "sla_compliance_pct": round(float(k.get("sla_compliance_pct") or 0.0), 1),
        "by_property": props,
    }


def tool_lease_expiry_radar() -> dict:
    """Return 90-day expiring leases, pending handovers, and 30-day deposit refunds due."""
    alerts = leasing_service.get_lifecycle_alerts()
    expiring = alerts.get("expiring_90d") or []
    handovers = alerts.get("pending_handovers") or []
    refunds = alerts.get("refunds_due_30d") or []
    items = [
        {
            "lease_no": it.get("lease_no"),
            "unit_code": it.get("unit_code"),
            "tenant_name": it.get("tenant_company") or it.get("tenant_name") or "Tenant",
            "end_date": it.get("end_date"),
            "days_remaining": it.get("days_remaining"),
        }
        for it in expiring[:5]
    ]
    return {
        "type": "LeaseRadarCard",
        "expiring_count": len(expiring),
        "pending_handover_count": len(handovers),
        "refunds_due_count": len(refunds),
        "expiring_items": items,
    }


def tool_security_ops_pulse(actor: dict) -> dict | None:
    """Admin/PMO-only 24h security, backup, skills, and RAG health pulse."""
    if actor.get("role") not in ("super_admin", "pmo_manager"):
        return None
    ov = system_ops_service.get_system_ops_overview()
    sec = ov.get("security_24h") or {}
    bkp = ov.get("backup_scheduler") or {}
    rag = ov.get("rag_stats") or {}
    return {
        "type": "SecurityPulseCard",
        "threat_level": str(sec.get("threat_level") or "normal"),
        "total_events_24h": int(sec.get("total_events_24h") or 0),
        "failed_logins_24h": int(sec.get("failed_logins_24h") or 0),
        "rbac_denials_24h": int(sec.get("rbac_denials_24h") or 0),
        "active_sessions_count": int(sec.get("active_sessions_count") or 0),
        "backup_snapshots": int(bkp.get("total_snapshots") or 0),
        "skills_count": int(ov.get("skills_count") or 0),
        "documents_total": int(rag.get("documents_total") or 0),
    }


def tool_draft_task_action(text: str, unit_code: str | None = None) -> dict:
    """Parse task shortcuts into a HITL confirmation card without mutating SQLite."""
    cleaned = re.sub(r"^/(?:task|todo)\s*", "", (text or "").strip(), flags=re.IGNORECASE)
    parsed = tasks_service.parse_shortcuts(cleaned)
    return {
        "type": "TaskDraftCard",
        "title": (parsed.get("title") or cleaned or "Follow-up Operational Task")[:160],
        "category": parsed.get("category") or "operations",
        "priority": parsed.get("priority") or "normal",
        "due_date": parsed.get("due_date") or "",
        "unit_code": parsed.get("unit_code") or unit_code or "",
    }
