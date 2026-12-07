"""Zero-dependency Glenmarie-branded A4 PDF 1.4 Document Studio (Invoices, Settlement Letters, Board Packs)."""
from __future__ import annotations

from datetime import date

from services import finance_service, leasing_service, portfolio_service, security
from services.errors import AppError

_A4_W = 595.0
_A4_H = 842.0


def _ascii_safe(text: str) -> str:
    """Transliterate non-ASCII punctuation so built-in Helvetica WinAnsiEncoding never drops glyphs."""
    repl = (
        ("\u2014", "--"),
        ("\u2013", "-"),
        ("\u00b7", "|"),
        ("\u00b0", " deg"),
        ("\u2018", "'"),
        ("\u2019", "'"),
        ("\u201c", '"'),
        ("\u201d", '"'),
    )
    out = str(text or "")
    for src, dst in repl:
        out = out.replace(src, dst)
    return out.encode("ascii", "replace").decode("ascii")


def _pdf_escape(text: str) -> str:
    s = _ascii_safe(text)
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


class _SimplePdfBuilder:
    """Minimal A4 PDF 1.4 vector builder using standard Helvetica / Helvetica-Bold."""

    def __init__(self, *, doc_title: str, doc_subtitle: str, footer_note: str) -> None:
        self.doc_title = doc_title
        self.doc_subtitle = doc_subtitle
        self.footer_note = footer_note
        self._ops: list[str] = []
        self._draw_chrome()

    def _draw_chrome(self) -> None:
        # Obsidian header band (#12151d) + Champagne Brass accent bar (#d4a24c)
        self._ops.append("0.071 0.082 0.114 rg 0 752 595 90 re f")
        self._ops.append("0.831 0.635 0.298 rg 0 749 595 3 re f")
        self.text(38, 804, "GLENMARIE PROPERTY GROUP", size=9, bold=True, color=(0.831, 0.635, 0.298))
        self.text(38, 780, self.doc_title, size=18, bold=True, color=(0.953, 0.945, 0.925))
        self.text(38, 763, self.doc_subtitle, size=9, bold=False, color=(0.72, 0.74, 0.79))
        # Footer hairline
        self.rect(38, 48, 519, 0.6, fill=(0.84, 0.82, 0.78))
        self.text(38, 34, self.footer_note, size=7.5, color=(0.45, 0.47, 0.52))
        self.text(468, 34, f"Generated {date.today().isoformat()}", size=7.5, color=(0.45, 0.47, 0.52))

    def rect(self, x: float, y: float, w: float, h: float, *, fill: tuple[float, float, float]) -> None:
        r, g, b = fill
        self._ops.append(f"{r:.3f} {g:.3f} {b:.3f} rg {x:.1f} {y:.1f} {w:.1f} {h:.1f} re f")

    def text(
        self,
        x: float,
        y: float,
        value: str,
        *,
        size: float = 10,
        bold: bool = False,
        color: tuple[float, float, float] = (0.094, 0.102, 0.125),
    ) -> None:
        font = "F2" if bold else "F1"
        r, g, b = color
        esc = _pdf_escape(value)
        self._ops.append(f"BT /{font} {size:.1f} Tf {r:.3f} {g:.3f} {b:.3f} rg {x:.1f} {y:.1f} Td ({esc}) Tj ET")

    def section_heading(self, y: float, title: str) -> float:
        self.text(38, y, title.upper(), size=8.5, bold=True, color=(0.651, 0.475, 0.157))
        self.rect(38, y - 5, 519, 0.8, fill=(0.86, 0.84, 0.79))
        return y - 20

    def kv_row(self, y: float, pairs: list[tuple[str, str]]) -> float:
        col_w = 519.0 / max(len(pairs), 1)
        for idx, (lbl, val) in enumerate(pairs):
            px = 38 + idx * col_w
            self.text(px, y, lbl.upper(), size=7.5, bold=True, color=(0.44, 0.46, 0.52))
            self.text(px, y - 13, val[:44], size=10, bold=False, color=(0.094, 0.102, 0.125))
        return y - 32

    def table(self, y: float, headers: list[tuple[str, float]], rows: list[list[str]]) -> float:
        self.rect(38, y - 6, 519, 20, fill=(0.94, 0.93, 0.90))
        x = 44.0
        for label, w in headers:
            self.text(x, y, label.upper(), size=7.8, bold=True, color=(0.25, 0.27, 0.32))
            x += w
        cur_y = y - 22
        for r_idx, row in enumerate(rows):
            if cur_y < 76:
                break
            if r_idx % 2 == 1:
                self.rect(38, cur_y - 5, 519, 18, fill=(0.98, 0.975, 0.965))
            x = 44.0
            for (label, w), cell in zip(headers, row):
                max_chars = max(8, int(w / 5.4))
                self.text(x, cur_y, str(cell)[:max_chars], size=9, color=(0.11, 0.12, 0.15))
                x += w
            cur_y -= 18
        return cur_y - 8

    def highlight_box(self, y: float, label: str, value: str, sub: str = "") -> float:
        self.rect(38, y - 34, 519, 44, fill=(0.961, 0.953, 0.933))
        self.rect(38, y - 34, 4, 44, fill=(0.831, 0.635, 0.298))
        self.text(52, y - 6, label.upper(), size=8, bold=True, color=(0.44, 0.46, 0.52))
        self.text(52, y - 24, value, size=14, bold=True, color=(0.094, 0.102, 0.125))
        if sub:
            self.text(280, y - 22, sub[:48], size=8.5, color=(0.35, 0.37, 0.42))
        return y - 50

    def build(self) -> bytes:
        stream_bytes = "\n".join(self._ops).encode("ascii", "replace")
        objects: list[bytes] = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {int(_A4_W)} {int(_A4_H)}] "
                f"/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>"
            ).encode("ascii"),
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii") + stream_bytes + b"\nendstream",
        ]

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets: list[int] = [0]
        for idx, obj in enumerate(objects, 1):
            offsets.append(len(out))
            out.extend(f"{idx} 0 obj\n".encode("ascii"))
            out.extend(obj)
            out.extend(b"\nendobj\n")

        xref_pos = len(out)
        out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
        out.extend(b"0000000000 65535 f \n")
        for off in offsets[1:]:
            out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
        out.extend(
            (
                f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
                f"startxref\n{xref_pos}\n%%EOF\n"
            ).encode("ascii")
        )
        return bytes(out)


def render_invoice_pdf(invoice_id: int) -> tuple[bytes, str]:
    detail = finance_service.get_invoice_detail(invoice_id)
    inv = detail["invoice"]
    payments = detail["payments"]

    is_paid = inv["status"] == "paid"
    title = "OFFICIAL PAYMENT RECEIPT" if is_paid else "TAX INVOICE & STATEMENT"
    builder = _SimplePdfBuilder(
        doc_title=title,
        doc_subtitle=f"Ref: {inv['invoice_no']}  |  Unit: {inv['property_code']} - {inv['unit_code']}",
        footer_note="Glenmarie Property Group (On-Premise Finance Ledger) | Confidential Document",
    )

    y = 716.0
    y = builder.section_heading(y, "Account & Billing Details")
    tenant_disp = security.sanitize_cell(inv.get("tenant_company") or inv.get("tenant_name") or "Tenant")
    y = builder.kv_row(
        y,
        [
            ("Invoice No", inv["invoice_no"]),
            ("Billed To", tenant_disp),
            ("Billing Period", inv["billing_period"]),
        ],
    )
    y = builder.kv_row(
        y,
        [
            ("Property / Unit", f"{inv['property_code']} - {inv['unit_code']}"),
            ("Due Date", inv["due_date"]),
            ("Status", inv["status"].upper()),
        ],
    )

    y -= 6
    y = builder.section_heading(y, "Charge Breakdown (RM)")
    charge_rows = [
        [inv["charge_type"].replace("_", " ").title(), inv.get("notes") or "Scheduled charge", f"RM {float(inv['subtotal_rm']):,.2f}"],
    ]
    if float(inv.get("late_interest_rm") or 0.0) > 0:
        charge_rows.append(["Late Payment Interest", "1.5% monthly overdue interest", f"RM {float(inv['late_interest_rm']):,.2f}"])
    if float(inv.get("waived_rm") or 0.0) > 0:
        charge_rows.append(["Approved Fee Waiver", "HITL Finance waiver credit", f"-RM {float(inv['waived_rm']):,.2f}"])
    charge_rows.append(["Less: Payments Received", f"{len(payments)} receipt(s) recorded", f"-RM {float(inv['paid_rm']):,.2f}"])

    y = builder.table(
        y,
        [("Item", 170), ("Description", 230), ("Amount (RM)", 110)],
        charge_rows,
    )

    bal = float(inv["balance_rm"])
    y = builder.highlight_box(
        y,
        "Balance Due" if bal > 0 else "Settlement Status",
        f"RM {bal:,.2f}" if bal > 0 else "PAID IN FULL",
        f"Invoice Total: RM {float(inv['total_rm']):,.2f} | Paid: RM {float(inv['paid_rm']):,.2f}",
    )

    if payments:
        y = builder.section_heading(y, "Recorded Receipts")
        pay_rows = [
            [p["receipt_no"], p["paid_at"][:10], p["method"].replace("_", " ").upper(), f"RM {float(p['amount_rm']):,.2f}"]
            for p in payments[:8]
        ]
        builder.table(y, [("Receipt No", 140), ("Date", 100), ("Method", 160), ("Amount", 110)], pay_rows)

    return builder.build(), f"{inv['invoice_no']}_{'Receipt' if is_paid else 'Invoice'}.pdf"


def render_deposit_settlement_pdf(lease_id: int, lang: str = "en") -> tuple[bytes, str]:
    detail = leasing_service.get_lease_detail(lease_id)
    lease = detail["lease"]
    bal = detail["deposit_balance"]
    is_ms = lang == "ms"

    invs = finance_service.list_invoices(unit_id=int(lease["unit_id"]))
    open_invs = [i for i in invs if i["status"] in ("unpaid", "partial") and float(i["balance_rm"]) > 0]
    arrears_rm = round(sum(float(i["balance_rm"]) for i in open_invs), 2)
    total_held = float(bal["total_held_rm"])
    net_refund = round(max(0.0, total_held - arrears_rm), 2)

    refund_due = detail["notices"][0]["refund_due_date"] if detail["notices"] else "Within 30 days of move-out"
    tenant_disp = security.sanitize_cell(lease.get("tenant_company") or lease.get("tenant_name") or "Tenant")

    builder = _SimplePdfBuilder(
        doc_title="PENYATA PULANGAN DEPOSIT" if is_ms else "DEPOSIT SETTLEMENT STATEMENT",
        doc_subtitle=f"Lease: {lease['lease_no']}  |  Unit: {lease['property_code']} - {lease['unit_code']}",
        footer_note="Glenmarie Property Group (Escrow & Leasing) | Subject to Joint Move-Out Inspection",
    )

    y = 716.0
    y = builder.section_heading(y, "Maklumat Penyewaan" if is_ms else "Tenancy & Escrow Profile")
    y = builder.kv_row(
        y,
        [
            ("Penyewa" if is_ms else "Tenant", tenant_disp),
            ("No Pajakan" if is_ms else "Lease No", lease["lease_no"]),
            ("Tarikh Tamat" if is_ms else "Lease End", lease["end_date"]),
        ],
    )
    y = builder.kv_row(
        y,
        [
            ("Unit", f"{lease['property_code']} - {lease['unit_code']}"),
            ("Status", lease["status"].replace("_", " ").upper()),
            ("Tarikh Akhir Pulangan" if is_ms else "30-Day Refund SLA", refund_due),
        ],
    )

    y -= 6
    y = builder.section_heading(y, "Pengiraan Deposit & Tolakan Tunggakan" if is_ms else "Deposit Escrow & Arrears Reconciliation")
    rows = [
        ["Security Deposit (2.0x)" if not is_ms else "Deposit Keselamatan (2.0x)", f"RM {float(bal['security']):,.2f}"],
        ["Utility Deposit (0.5x)" if not is_ms else "Deposit Utiliti (0.5x)", f"RM {float(bal['utility']):,.2f}"],
        ["Renovation Deposit" if not is_ms else "Deposit Ubah Suai", f"RM {float(bal['renovation']):,.2f}"],
        ["Total Deposits Held" if not is_ms else "Jumlah Deposit Dipegang", f"RM {total_held:,.2f}"],
        ["Less: Unpaid / Partial Invoices" if not is_ms else "Tolak: Invois Belum Jelas", f"-RM {arrears_rm:,.2f}"],
    ]
    y = builder.table(y, [("Escrow Component" if not is_ms else "Komponen Akaun", 370), ("Amount (RM)", 140)], rows)

    y = builder.highlight_box(
        y,
        "Anggaran Pulangan Bersih (Menunggu Kelulusan Kewangan)" if is_ms else "Estimated Net Refund (Pending Finance HITL Approval)",
        f"RM {net_refund:,.2f}",
        f"{len(open_invs)} open invoice(s) deducted",
    )

    if open_invs:
        y = builder.section_heading(y, "Invois Tunggakan Ditolak" if is_ms else "Outstanding Invoices Offset")
        inv_rows = [[i["invoice_no"], i["charge_type"], i["due_date"], f"RM {float(i['balance_rm']):,.2f}"] for i in open_invs[:8]]
        builder.table(y, [("Invoice No", 140), ("Type", 130), ("Due Date", 110), ("Balance", 130)], inv_rows)

    return builder.build(), f"{lease['lease_no']}_Settlement_{lang.upper()}.pdf"


def render_board_pack_pdf() -> tuple[bytes, str]:
    s = portfolio_service.get_dashboard_summary()
    arrears = finance_service.get_arrears_aging()
    aging = s.get("arrears_aging", {})

    builder = _SimplePdfBuilder(
        doc_title="EXECUTIVE BOARD PACK SUMMARY",
        doc_subtitle=f"Glenmarie Portfolio Snapshot  |  As of {date.today().isoformat()}",
        footer_note="Confidential Management Report | Generated by KEYRA V3 PropOS (RM 0 Cloud AI)",
    )

    y = 716.0
    y = builder.section_heading(y, "Portfolio Financial & Operational KPIs")
    y = builder.kv_row(
        y,
        [
            ("Portfolio Occupancy", f"{s['occupancy_pct']:.1f}% ({s['occupied_units']}/{s['total_units']})"),
            ("Monthly Rent Roll", f"RM {float(s['monthly_rent_roll_rm']):,.2f}"),
            ("Collection Rate", f"{float(s.get('collection_rate_pct', 100.0)):.1f}%"),
        ],
    )
    y = builder.kv_row(
        y,
        [
            ("Deposits Held (Escrow)", f"RM {float(s['total_deposits_held_rm']):,.2f}"),
            ("Maintenance SLA Health", f"{float(s.get('sla_compliance_pct', 100.0)):.1f}% ({s.get('open_work_orders', 0)} open)"),
            ("Pending HITL Approvals", f"{s.get('pending_approvals_count', 0)} awaiting review"),
        ],
    )

    y -= 4
    y = builder.highlight_box(
        y,
        "Total Outstanding Arrears",
        f"RM {float(s.get('total_arrears_rm', 0.0)):,.2f}",
        f"1-30d: RM {aging.get('days_1_30', 0):,.2f} | 31-60d: RM {aging.get('days_31_60', 0):,.2f} | 61-90+d: RM {(aging.get('days_61_90', 0) + aging.get('days_90_plus', 0)):,.2f}",
    )

    y = builder.section_heading(y, "Top Overdue Invoices Requiring Action")
    overdue = arrears.get("overdue_invoices", [])[:12]
    if overdue:
        rows = [
            [
                inv["invoice_no"],
                f"{inv['property_code']}-{inv['unit_code']}",
                security.sanitize_cell(inv.get("tenant_company") or inv.get("tenant_name") or ""),
                f"{inv['days_overdue']}d ({inv['bucket']})",
                f"RM {float(inv['balance_rm']):,.2f}",
            ]
            for inv in overdue
        ]
        builder.table(
            y,
            [("Invoice", 105), ("Unit", 80), ("Tenant", 160), ("Overdue", 85), ("Balance", 85)],
            rows,
        )
    else:
        builder.text(38, y - 6, "All portfolio invoices are current with zero overdue balances.", size=10)

    return builder.build(), f"Glenmarie_Board_Pack_{date.today().isoformat()}.pdf"
