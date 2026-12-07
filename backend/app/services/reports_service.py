"""Formula-safe Excel Board Pack exporter and grounded EN/BM 30-day Executive Brief."""
from __future__ import annotations

import io
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from services import finance_service, leasing_service, maintenance_service, portfolio_service, security

_HEADER_FILL = PatternFill(start_color="1A1E28", end_color="1A1E28", fill_type="solid")
_HEADER_FONT = Font(color="D4A24C", bold=True)


def _style_header(ws, headers: list[str]) -> None:
    ws.append([security.sanitize_cell(h) for h in headers])
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT


def export_board_pack_xlsx() -> bytes:
    wb = Workbook()
    summary = portfolio_service.get_dashboard_summary()
    arrears = finance_service.get_arrears_aging()
    leases = leasing_service.list_leases()
    work_orders = maintenance_service.list_work_orders()

    # Sheet 1: Executive Overview
    ws1 = wb.active
    ws1.title = "Executive Overview"
    _style_header(ws1, ["Metric", "Value", "Notes"])
    rows_ov = [
        ("Report Date", date.today().isoformat(), "Glenmarie Property Group — KEYRA V3"),
        ("Portfolio Occupancy (%)", summary["occupancy_pct"], f"{summary['occupied_units']}/{summary['total_units']} units"),
        ("Monthly Rent Roll (RM)", summary["monthly_rent_roll_rm"], f"{summary['active_leases']} active leases"),
        ("Collection Rate (%)", summary.get("collection_rate_pct", 100.0), f"Collected RM {summary.get('total_collected_rm', 0):.2f}"),
        ("Total Arrears (RM)", summary.get("total_arrears_rm", 0.0), "Overdue unpaid/partial invoices"),
        ("Total Deposits Held (RM)", summary["total_deposits_held_rm"], "Security + Utility + Renovation"),
        ("Maintenance SLA Compliance (%)", summary.get("sla_compliance_pct", 100.0), f"{summary.get('open_work_orders', 0)} open tickets"),
        ("Pending HITL Approvals", summary.get("pending_approvals_count", 0), "Awaiting Finance/PMO/Admin sign-off"),
    ]
    for m, v, n in rows_ov:
        ws1.append([security.sanitize_cell(m), v if isinstance(v, (int, float)) else security.sanitize_cell(v), security.sanitize_cell(n)])

    # Sheet 2: Arrears Aging
    ws2 = wb.create_sheet("Arrears Aging")
    _style_header(ws2, ["Invoice No", "Property", "Unit", "Tenant", "Due Date", "Days Overdue", "Bucket", "Balance (RM)"])
    for inv in arrears["overdue_invoices"]:
        ws2.append([
            security.sanitize_cell(inv["invoice_no"]),
            security.sanitize_cell(inv["property_code"]),
            security.sanitize_cell(inv["unit_code"]),
            security.sanitize_cell(inv.get("tenant_company") or inv.get("tenant_name") or ""),
            security.sanitize_cell(inv["due_date"]),
            int(inv["days_overdue"]),
            security.sanitize_cell(inv["bucket"]),
            float(inv["balance_rm"]),
        ])

    # Sheet 3: Deposit Liabilities
    ws3 = wb.create_sheet("Deposit Liabilities")
    _style_header(ws3, ["Lease No", "Property", "Unit", "Tenant", "Status", "End Date", "Security (RM)", "Utility (RM)"])
    for l in leases:
        ws3.append([
            security.sanitize_cell(l["lease_no"]),
            security.sanitize_cell(l["property_code"]),
            security.sanitize_cell(l["unit_code"]),
            security.sanitize_cell(l.get("tenant_company") or l.get("tenant_name") or ""),
            security.sanitize_cell(l["status"]),
            security.sanitize_cell(l["end_date"]),
            float(l["security_deposit_rm"]),
            float(l["utility_deposit_rm"]),
        ])

    # Sheet 4: Maintenance SLAs
    ws4 = wb.create_sheet("Maintenance SLAs")
    _style_header(ws4, ["Ticket No", "Property", "Unit", "Title", "Severity", "SLA State", "Est Cost (RM)", "Status"])
    for w in work_orders:
        ws4.append([
            security.sanitize_cell(w["ticket_no"]),
            security.sanitize_cell(w.get("property_code") or ""),
            security.sanitize_cell(w.get("unit_code") or "Common Area"),
            security.sanitize_cell(w["title"]),
            security.sanitize_cell(w["severity"]),
            security.sanitize_cell(w.get("sla_state") or "on_track"),
            float(w["estimated_cost_rm"]),
            security.sanitize_cell(w["status"]),
        ])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def generate_executive_brief(lang: str = "en") -> dict:
    s = portfolio_service.get_dashboard_summary()
    aging = s.get("arrears_aging", {})
    if lang == "ms":
        title = f"Ringkasan Eksekutif 30 Hari — {date.today().isoformat()}"
        bullets = [
            f"Kadar Penghunian Portfolio: {s['occupancy_pct']:.1f}% ({s['occupied_units']}/{s['total_units']} unit aktif; {s['vacant_units']} kosong).",
            f"Kadar Kutipan Sewa: {s.get('collection_rate_pct', 100.0):.1f}% (Terkumpul RM {s.get('total_collected_rm', 0.0):,.2f} daripada RM {s.get('total_billed_rm', 0.0):,.2f}).",
            f"Jumlah Tunggakan Semasa: RM {s.get('total_arrears_rm', 0.0):,.2f} (31-60h: RM {aging.get('days_31_60', 0.0):,.2f}; 61-90h: RM {aging.get('days_61_90', 0.0):,.2f}; 90+h: RM {aging.get('days_90_plus', 0.0):,.2f}).",
            f"Pematuhan SLA Penyelenggaraan: {s.get('sla_compliance_pct', 100.0):.1f}% ({s.get('open_work_orders', 0)} tiket terbuka, {s.get('emergency_open_count', 0)} kecemasan 4 jam).",
            f"Tindakan Menunggu Kelulusan (HITL): {s.get('pending_approvals_count', 0)} permohonan kewangan/operasi & {s['expiring_90d_count']} pajakan tamat dalam 90 hari.",
        ]
    else:
        title = f"30-Day Executive Pulse — {date.today().isoformat()}"
        bullets = [
            f"Portfolio Occupancy: {s['occupancy_pct']:.1f}% ({s['occupied_units']}/{s['total_units']} occupied; {s['vacant_units']} vacant) with RM {s['monthly_rent_roll_rm']:,.2f}/mo active rent roll.",
            f"Rent Collection Rate: {s.get('collection_rate_pct', 100.0):.1f}% (RM {s.get('total_collected_rm', 0.0):,.2f} collected vs RM {s.get('total_billed_rm', 0.0):,.2f} billed).",
            f"Total Arrears: RM {s.get('total_arrears_rm', 0.0):,.2f} (31-60d: RM {aging.get('days_31_60', 0.0):,.2f}; 61-90d: RM {aging.get('days_61_90', 0.0):,.2f}; 90+d: RM {aging.get('days_90_plus', 0.0):,.2f}).",
            f"Maintenance SLA Compliance: {s.get('sla_compliance_pct', 100.0):.1f}% ({s.get('open_work_orders', 0)} open tickets, {s.get('emergency_open_count', 0)} active 4h emergencies).",
            f"Pending HITL Approvals & Renewals: {s.get('pending_approvals_count', 0)} items awaiting sign-off; {s['expiring_90d_count']} leases expiring within 90 days.",
        ]
    return {"lang": lang, "title": title, "bullets": bullets, "metrics": s}
