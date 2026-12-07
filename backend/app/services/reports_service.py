"""Formula-safe Excel Board Pack exporter, Branded Word (.docx) Studio & grounded EN/BM Executive Brief."""
from __future__ import annotations

import io
from datetime import date, datetime

from docx import Document as DocxDocument
from docx.shared import Pt, RGBColor
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from services import finance_service, leasing_service, maintenance_service, portfolio_service, security

_NAVY_FILL = PatternFill(start_color="0F1F3D", end_color="0F1F3D", fill_type="solid")
_SUB_FILL = PatternFill(start_color="1B335E", end_color="1B335E", fill_type="solid")
_ZEBRA_FILL = PatternFill(start_color="F4F7FB", end_color="F4F7FB", fill_type="solid")
_TOTAL_FILL = PatternFill(start_color="EDF3F8", end_color="EDF3F8", fill_type="solid")

_BANNER_FONT = Font(color="C89B3C", size=13, bold=True)
_SUB_FONT = Font(color="E6ECF5", size=9, italic=True)
_HEADER_FONT = Font(color="FFFFFF", size=10, bold=True)
_BODY_FONT = Font(color="182230", size=10)
_TOTAL_FONT = Font(color="0F1F3D", size=10, bold=True)

_THIN = Side(border_style="thin", color="D0DCE8")
_TOP_DOUBLE = Side(border_style="double", color="0F1F3D")
_CELL_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
_TOTAL_BORDER = Border(top=_THIN, bottom=_TOP_DOUBLE, left=_THIN, right=_THIN)


def _setup_sheet_banner(ws, title: str, subtitle: str, headers: list[str], widths: list[int]) -> None:
    col_count = max(len(headers), 3)
    end_col = get_column_letter(col_count)
    ws.merge_cells(f"A1:{end_col}1")
    ws.merge_cells(f"A2:{end_col}2")

    c1 = ws["A1"]
    c1.value = f"GLENMARIE PROPERTY GROUP | {title}"
    c1.data_type = "s"
    c1.fill = _NAVY_FILL
    c1.font = _BANNER_FONT
    c1.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 28

    c2 = ws["A2"]
    c2.value = f"{subtitle} | Generated {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    c2.data_type = "s"
    c2.fill = _NAVY_FILL
    c2.font = _SUB_FONT
    c2.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[2].height = 18
    ws.row_dimensions[3].height = 8

    for idx, head in enumerate(headers, 1):
        cell = ws.cell(row=4, column=idx, value=security.sanitize_cell(head))
        cell.data_type = "s"
        cell.fill = _SUB_FILL
        cell.font = _HEADER_FONT
        cell.border = _CELL_BORDER
        cell.alignment = Alignment(horizontal="center" if idx > 1 else "left", vertical="center")
        ws.column_dimensions[get_column_letter(idx)].width = widths[idx - 1] if idx - 1 < len(widths) else 18
    ws.row_dimensions[4].height = 22
    ws.freeze_panes = "A5"
    ws.views.sheetView[0].showGridLines = True


def _write_safe_row(
    ws,
    row_idx: int,
    values: list[object],
    *,
    num_formats: dict[int, str] | None = None,
    zebra: bool = False,
) -> None:
    formats = num_formats or {}
    for col_idx, raw in enumerate(values, 1):
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            cell = ws.cell(row=row_idx, column=col_idx, value=raw)
            if col_idx in formats:
                cell.number_format = formats[col_idx]
            cell.alignment = Alignment(horizontal="right", vertical="center")
        else:
            safe_val = security.sanitize_cell(str(raw if raw is not None else ""))
            cell = ws.cell(row=row_idx, column=col_idx, value=safe_val)
            # Explicit string type prevents Excel/LibreOffice formula evaluation on any user string
            cell.data_type = "s"
            cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        cell.font = _BODY_FONT
        cell.border = _CELL_BORDER
        if zebra:
            cell.fill = _ZEBRA_FILL


def _write_sum_footer(ws, row_idx: int, label: str, total_cols: dict[int, tuple[int, int, str]], col_count: int) -> None:
    for col_idx in range(1, col_count + 1):
        cell = ws.cell(row=row_idx, column=col_idx)
        cell.fill = _TOTAL_FILL
        cell.font = _TOTAL_FONT
        cell.border = _TOTAL_BORDER
        if col_idx == 1:
            cell.value = label
            cell.data_type = "s"
            cell.alignment = Alignment(horizontal="left", vertical="center")
        elif col_idx in total_cols:
            start_r, end_r, num_fmt = total_cols[col_idx]
            col_let = get_column_letter(col_idx)
            cell.value = f"=SUM({col_let}{start_r}:{col_let}{end_r})" if end_r >= start_r else 0.0
            cell.number_format = num_fmt
            cell.alignment = Alignment(horizontal="right", vertical="center")


def export_board_pack_xlsx() -> bytes:
    wb = Workbook()
    summary = portfolio_service.get_dashboard_summary()
    arrears = finance_service.get_arrears_aging()
    leases = leasing_service.list_leases()
    work_orders = maintenance_service.list_work_orders()

    # Sheet 1: Executive Overview
    ws1 = wb.active
    ws1.title = "Executive Overview"
    _setup_sheet_banner(
        ws1,
        "Executive Overview",
        "Glenmarie Commercial Centre Portfolio KPI Summary",
        ["Metric", "Value", "Notes"],
        [34, 20, 46],
    )
    rows_ov = [
        ("Report Date", date.today().isoformat(), "Glenmarie Property Group | KEYRA V3", None),
        ("Portfolio Occupancy (%)", round(float(summary["occupancy_pct"]), 1), f"{summary['occupied_units']}/{summary['total_units']} units occupied", '0.0"%"'),
        ("Monthly Rent Roll (RM)", float(summary["monthly_rent_roll_rm"]), f"{summary['active_leases']} active leases", "#,##0.00"),
        ("Collection Rate (%)", round(float(summary.get("collection_rate_pct", 100.0)), 1), f"Collected RM {summary.get('total_collected_rm', 0):,.2f}", '0.0"%"'),
        ("Total Arrears (RM)", float(summary.get("total_arrears_rm", 0.0)), "Overdue unpaid/partial invoices", "#,##0.00"),
        ("Total Deposits Held (RM)", float(summary["total_deposits_held_rm"]), "Security + Utility + Renovation", "#,##0.00"),
        ("Maintenance SLA Compliance (%)", round(float(summary.get("sla_compliance_pct", 100.0)), 1), f"{summary.get('open_work_orders', 0)} open tickets", '0.0"%"'),
        ("Pending HITL Approvals", int(summary.get("pending_approvals_count", 0)), "Awaiting Finance/PMO/Admin sign-off", "#,##0"),
    ]
    for offset, (m, v, n, fmt) in enumerate(rows_ov):
        r_idx = 5 + offset
        _write_safe_row(ws1, r_idx, [m, v, n], num_formats={2: fmt} if fmt else None, zebra=(offset % 2 == 1))

    # Sheet 2: Arrears Aging
    ws2 = wb.create_sheet("Arrears Aging")
    _setup_sheet_banner(
        ws2,
        "Arrears Aging",
        "Overdue Unpaid & Partial Rent Invoices",
        ["Invoice No", "Property", "Unit", "Tenant", "Due Date", "Days Overdue", "Bucket", "Balance (RM)"],
        [18, 12, 12, 30, 14, 15, 14, 18],
    )
    overdue = arrears.get("overdue_invoices", [])
    for offset, inv in enumerate(overdue):
        _write_safe_row(
            ws2,
            5 + offset,
            [
                inv["invoice_no"],
                inv["property_code"],
                inv["unit_code"],
                inv.get("tenant_company") or inv.get("tenant_name") or "",
                inv["due_date"],
                int(inv["days_overdue"]),
                inv["bucket"],
                float(inv["balance_rm"]),
            ],
            num_formats={6: "#,##0", 8: "#,##0.00"},
            zebra=(offset % 2 == 1),
        )
    end_arr = 4 + len(overdue)
    _write_sum_footer(ws2, end_arr + 1, "TOTAL OVERDUE ARREARS (RM)", {8: (5, end_arr, "#,##0.00")}, 8)

    # Sheet 3: Deposit Liabilities
    ws3 = wb.create_sheet("Deposit Liabilities")
    _setup_sheet_banner(
        ws3,
        "Deposit Liabilities",
        "Ring-Fenced Security & Utility Deposits by Lease",
        ["Lease No", "Property", "Unit", "Tenant", "Status", "End Date", "Security (RM)", "Utility (RM)"],
        [18, 12, 12, 30, 14, 14, 18, 18],
    )
    for offset, lease in enumerate(leases):
        _write_safe_row(
            ws3,
            5 + offset,
            [
                lease["lease_no"],
                lease["property_code"],
                lease["unit_code"],
                lease.get("tenant_company") or lease.get("tenant_name") or "",
                lease["status"],
                lease["end_date"],
                float(lease["security_deposit_rm"]),
                float(lease["utility_deposit_rm"]),
            ],
            num_formats={7: "#,##0.00", 8: "#,##0.00"},
            zebra=(offset % 2 == 1),
        )
    end_lease = 4 + len(leases)
    _write_sum_footer(
        ws3,
        end_lease + 1,
        "TOTAL DEPOSITS HELD (RM)",
        {7: (5, end_lease, "#,##0.00"), 8: (5, end_lease, "#,##0.00")},
        8,
    )

    # Sheet 4: Maintenance SLAs
    ws4 = wb.create_sheet("Maintenance SLAs")
    _setup_sheet_banner(
        ws4,
        "Maintenance SLAs",
        "Work Order Severity, SLA State & Estimated Cost",
        ["Ticket No", "Property", "Unit", "Title", "Severity", "SLA State", "Est Cost (RM)", "Status"],
        [18, 12, 14, 34, 14, 14, 16, 15],
    )
    for offset, wo in enumerate(work_orders):
        _write_safe_row(
            ws4,
            5 + offset,
            [
                wo["ticket_no"],
                wo.get("property_code") or "",
                wo.get("unit_code") or "Common Area",
                wo["title"],
                wo["severity"],
                wo.get("sla_state") or "on_track",
                float(wo["estimated_cost_rm"]),
                wo["status"],
            ],
            num_formats={7: "#,##0.00"},
            zebra=(offset % 2 == 1),
        )
    end_wo = 4 + len(work_orders)
    _write_sum_footer(ws4, end_wo + 1, "TOTAL ESTIMATED COST (RM)", {7: (5, end_wo, "#,##0.00")}, 8)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_board_pack_docx(lang: str = "en") -> tuple[bytes, str]:
    """Generate a Glenmarie-branded Executive Brief & Portfolio Pack in Word (.docx) 100% offline."""
    brief = generate_executive_brief(lang=lang)
    summary = brief["metrics"]
    arrears = finance_service.get_arrears_aging()
    work_orders = maintenance_service.list_work_orders()

    doc = DocxDocument()
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = RGBColor(0x18, 0x22, 0x30)

    kicker = doc.add_paragraph()
    kr = kicker.add_run("GLENMARIE PROPERTY GROUP | KEYRA V3 ENTERPRISE SUITE")
    kr.bold = True
    kr.font.size = Pt(9)
    kr.font.color.rgb = RGBColor(0xA6, 0x79, 0x28)

    title_p = doc.add_heading(brief["title"], level=0)
    for run in title_p.runs:
        run.font.color.rgb = RGBColor(0x0F, 0x1F, 0x3D)

    meta_p = doc.add_paragraph(
        f"Prepared on {date.today().isoformat()} | Language: {'Bahasa Melayu' if lang == 'ms' else 'English'} | Grounded in live SQLite ledgers"
    )
    meta_p.runs[0].italic = True
    meta_p.runs[0].font.size = Pt(9.5)

    doc.add_heading("1. Executive Summary" if lang != "ms" else "1. Ringkasan Eksekutif", level=1)
    for b in brief["bullets"]:
        p = doc.add_paragraph(style="List Bullet")
        p.add_run(security.sanitize_cell(b))

    doc.add_heading("2. Verified Portfolio KPIs" if lang != "ms" else "2. KPI Portfolio Disahkan", level=1)
    kpi_rows = [
        ("Portfolio Occupancy", f"{summary['occupancy_pct']:.1f}% ({summary['occupied_units']}/{summary['total_units']} units)"),
        ("Monthly Rent Roll", f"RM {summary['monthly_rent_roll_rm']:,.2f}"),
        ("Collection Rate", f"{summary.get('collection_rate_pct', 100.0):.1f}%"),
        ("Total Overdue Arrears", f"RM {summary.get('total_arrears_rm', 0.0):,.2f}"),
        ("Deposits Held", f"RM {summary['total_deposits_held_rm']:,.2f}"),
        ("Maintenance SLA Compliance", f"{summary.get('sla_compliance_pct', 100.0):.1f}% ({summary.get('open_work_orders', 0)} open)"),
        ("Pending HITL Approvals", str(summary.get("pending_approvals_count", 0))),
    ]
    tbl_kpi = doc.add_table(rows=1, cols=2)
    tbl_kpi.style = "Table Grid"
    hdr = tbl_kpi.rows[0].cells
    hdr[0].text = "Portfolio Metric"
    hdr[1].text = "Verified Value"
    for metric, val in kpi_rows:
        row = tbl_kpi.add_row().cells
        row[0].text = metric
        row[1].text = val

    overdue = arrears.get("overdue_invoices", [])[:15]
    doc.add_heading("3. Top Overdue Invoices" if lang != "ms" else "3. Invois Tertunggak Utama", level=1)
    if overdue:
        tbl_arr = doc.add_table(rows=1, cols=5)
        tbl_arr.style = "Table Grid"
        ah = tbl_arr.rows[0].cells
        ah[0].text = "Invoice"
        ah[1].text = "Unit"
        ah[2].text = "Tenant"
        ah[3].text = "Aging"
        ah[4].text = "Balance (RM)"
        for inv in overdue:
            r = tbl_arr.add_row().cells
            r[0].text = security.sanitize_cell(inv["invoice_no"])
            r[1].text = security.sanitize_cell(inv["unit_code"])
            r[2].text = security.sanitize_cell(inv.get("tenant_company") or inv.get("tenant_name") or "")[:36]
            r[3].text = f"{int(inv['days_overdue'])}d ({inv['bucket']})"
            r[4].text = f"{float(inv['balance_rm']):,.2f}"
    else:
        doc.add_paragraph("Zero overdue invoices recorded.")

    active_wos = [w for w in work_orders if w.get("status") not in ("closed", "cancelled")][:15]
    doc.add_heading("4. Active Maintenance & SLA Queue" if lang != "ms" else "4. Penyelenggaraan & SLA Aktif", level=1)
    if active_wos:
        tbl_wo = doc.add_table(rows=1, cols=5)
        tbl_wo.style = "Table Grid"
        wh = tbl_wo.rows[0].cells
        wh[0].text = "Ticket"
        wh[1].text = "Unit"
        wh[2].text = "Issue"
        wh[3].text = "Severity"
        wh[4].text = "Est Cost (RM)"
        for wo in active_wos:
            r = tbl_wo.add_row().cells
            r[0].text = security.sanitize_cell(wo["ticket_no"])
            r[1].text = security.sanitize_cell(wo.get("unit_code") or "Common")
            r[2].text = security.sanitize_cell(wo["title"])[:42]
            r[3].text = f"{wo['severity']} ({wo.get('sla_state', 'on_track')})"
            r[4].text = f"{float(wo['estimated_cost_rm']):,.2f}"
    else:
        doc.add_paragraph("No active maintenance tickets.")

    foot = doc.add_paragraph()
    foot_run = foot.add_run("Confidential - Glenmarie Property Group | Generated offline by KEYRA V3 Document Export Studio.")
    foot_run.font.size = Pt(8.5)
    foot_run.font.color.rgb = RGBColor(0x64, 0x6B, 0x7A)

    buf = io.BytesIO()
    doc.save(buf)
    filename = f"Glenmarie_Executive_Brief_{lang}_{date.today().isoformat()}.docx"
    return buf.getvalue(), filename


def generate_executive_brief(lang: str = "en") -> dict:
    s = portfolio_service.get_dashboard_summary()
    aging = s.get("arrears_aging", {})
    if lang == "ms":
        title = f"Ringkasan Eksekutif 30 Hari - {date.today().isoformat()}"
        bullets = [
            f"Kadar Penghunian Portfolio: {s['occupancy_pct']:.1f}% ({s['occupied_units']}/{s['total_units']} unit aktif; {s['vacant_units']} kosong).",
            f"Kadar Kutipan Sewa: {s.get('collection_rate_pct', 100.0):.1f}% (Terkumpul RM {s.get('total_collected_rm', 0.0):,.2f} daripada RM {s.get('total_billed_rm', 0.0):,.2f}).",
            f"Jumlah Tunggakan Semasa: RM {s.get('total_arrears_rm', 0.0):,.2f} (31-60h: RM {aging.get('days_31_60', 0.0):,.2f}; 61-90h: RM {aging.get('days_61_90', 0.0):,.2f}; 90+h: RM {aging.get('days_90_plus', 0.0):,.2f}).",
            f"Pematuhan SLA Penyelenggaraan: {s.get('sla_compliance_pct', 100.0):.1f}% ({s.get('open_work_orders', 0)} tiket terbuka, {s.get('emergency_open_count', 0)} kecemasan 4 jam).",
            f"Tindakan Menunggu Kelulusan (HITL): {s.get('pending_approvals_count', 0)} permohonan kewangan/operasi & {s['expiring_90d_count']} pajakan tamat dalam 90 hari.",
        ]
    else:
        title = f"30-Day Executive Pulse - {date.today().isoformat()}"
        bullets = [
            f"Portfolio Occupancy: {s['occupancy_pct']:.1f}% ({s['occupied_units']}/{s['total_units']} occupied; {s['vacant_units']} vacant) with RM {s['monthly_rent_roll_rm']:,.2f}/mo active rent roll.",
            f"Rent Collection Rate: {s.get('collection_rate_pct', 100.0):.1f}% (RM {s.get('total_collected_rm', 0.0):,.2f} collected vs RM {s.get('total_billed_rm', 0.0):,.2f} billed).",
            f"Total Arrears: RM {s.get('total_arrears_rm', 0.0):,.2f} (31-60d: RM {aging.get('days_31_60', 0.0):,.2f}; 61-90d: RM {aging.get('days_61_90', 0.0):,.2f}; 90+d: RM {aging.get('days_90_plus', 0.0):,.2f}).",
            f"Maintenance SLA Compliance: {s.get('sla_compliance_pct', 100.0):.1f}% ({s.get('open_work_orders', 0)} open tickets, {s.get('emergency_open_count', 0)} active 4h emergencies).",
            f"Pending HITL Approvals & Renewals: {s.get('pending_approvals_count', 0)} items awaiting sign-off; {s['expiring_90d_count']} leases expiring within 90 days.",
        ]
    return {"lang": lang, "title": title, "bullets": bullets, "metrics": s}
