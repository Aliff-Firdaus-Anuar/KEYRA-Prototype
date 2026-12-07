"""Phase 6 tests: File-to-Markdown Vault, Branded Excel/Word Studio, Hourly GFS Backups & System Ops."""
from __future__ import annotations

import io
import os
import zipfile

from docx import Document as DocxDocument
from openpyxl import Workbook, load_workbook

from conftest import login_as
from services import backup_service
from services.rag import readers


def test_extract_markdown_csv_xlsx_docx():
    csv_md = readers.extract_markdown("arrears.csv", b"Unit,Amount\nG-01,4500\n")
    assert "# arrears.csv" in csv_md
    assert "| Unit | Amount |" in csv_md
    assert "| G-01 | 4500 |" in csv_md

    wb = Workbook()
    ws = wb.active
    ws.title = "Rent"
    ws.append(["Unit", "RentRM"])
    ws.append(["1-02", 5200])
    x_buf = io.BytesIO()
    wb.save(x_buf)
    xlsx_md = readers.extract_markdown("rent.xlsx", x_buf.getvalue())
    assert "## Sheet: Rent" in xlsx_md
    assert "| 1-02 | 5200 |" in xlsx_md

    doc = DocxDocument()
    doc.add_heading("Glenmarie Policy", level=1)
    doc.add_paragraph("Standard bay booking procedure.")
    d_buf = io.BytesIO()
    doc.save(d_buf)
    docx_md = readers.extract_markdown("policy.docx", d_buf.getvalue())
    assert "# policy.docx" in docx_md
    assert "## Glenmarie Policy" in docx_md
    assert "Standard bay booking procedure." in docx_md


def test_vault_partition_filter_markdown_download_and_rbac(client):
    login_as(client, "admin@glenmarieproperties.com")

    # Upload Finance departmental CSV
    res_fin = client.post(
        "/api/documents",
        files={"file": ("finance_ledger.csv", b"Unit,Balance\nG-02,1200\n", "text/csv")},
        data={"department": "finance", "access_tier": "department", "doc_type": "finance"},
    )
    assert res_fin.status_code == 201, res_fin.text
    fin_doc = res_fin.json()["document"]
    assert fin_doc["department"] == "finance"

    # Upload Admin Confidential note (step-up required)
    reauth = client.post("/api/auth/reauth", json={"password": "Glenmarie#2026"})
    assert reauth.status_code == 200
    res_conf = client.post(
        "/api/documents",
        files={"file": ("secret_board.txt", b"Confidential board valuation note.", "text/plain")},
        data={"department": "management", "access_tier": "admin_confidential", "doc_type": "policy"},
    )
    assert res_conf.status_code == 201, res_conf.text
    conf_id = res_conf.json()["document"]["id"]

    # Partition query filtering
    res_list = client.get("/api/documents?department=finance&q=finance_ledger")
    assert res_list.status_code == 200
    assert any(d["id"] == fin_doc["id"] for d in res_list.json()["documents"])

    # Markdown preview + Original download
    res_md = client.get(f"/api/documents/{fin_doc['id']}/markdown")
    assert res_md.status_code == 200
    assert "| G-02 | 1200 |" in res_md.json()["document"]["markdown"]

    res_dl = client.get(f"/api/documents/{fin_doc['id']}/download")
    assert res_dl.status_code == 200
    assert res_dl.headers.get("cache-control") == "no-store"
    assert b"G-02,1200" in res_dl.content

    # Non-admin staff must be blocked from admin_confidential preview & download
    login_as(client, "maint@glenmarieproperties.com")
    assert client.get(f"/api/documents/{conf_id}/markdown").status_code == 403
    assert client.get(f"/api/documents/{conf_id}/download").status_code == 403


def test_branded_excel_and_word_exports(client):
    login_as(client, "admin@glenmarieproperties.com")

    rx = client.get("/api/reports/board-pack.xlsx")
    assert rx.status_code == 200
    assert rx.headers.get("cache-control") == "no-store"
    wb = load_workbook(io.BytesIO(rx.content), data_only=False)
    assert "Executive Overview" in wb.sheetnames
    assert "GLENMARIE PROPERTY GROUP" in str(wb["Executive Overview"]["A1"].value)
    assert wb["Executive Overview"]["A1"].data_type == "s"
    arr_ws = wb["Arrears Aging"]
    assert arr_ws.freeze_panes == "A5"
    last_row_formula = str(arr_ws.cell(row=arr_ws.max_row, column=8).value)
    assert last_row_formula == "0" or last_row_formula.startswith("=SUM(")

    rd_en = client.get("/api/reports/board-pack.docx?lang=en")
    assert rd_en.status_code == 200
    assert rd_en.headers.get("cache-control") == "no-store"
    with zipfile.ZipFile(io.BytesIO(rd_en.content)) as zf:
        assert "word/document.xml" in zf.namelist()
        xml_txt = zf.read("word/document.xml").decode("utf-8", errors="ignore")
        assert "GLENMARIE PROPERTY GROUP" in xml_txt

    rd_ms = client.get("/api/reports/board-pack.docx?lang=ms")
    assert rd_ms.status_code == 200


def test_backup_gfs_and_system_ops_audit(client):
    login_as(client, "admin@glenmarieproperties.com")

    st = client.get("/api/admin/backups/status")
    assert st.status_code == 200
    assert st.json()["status"]["interval_seconds"] == 3600

    # Exercise GFS retention helper with empty/existing dir cleanly
    ret = backup_service.apply_gfs_retention(keep_hourly=24, keep_daily=7, keep_weekly=4)
    assert "kept" in ret and "removed" in ret

    ov = client.get("/api/system-ops/overview")
    assert ov.status_code == 200
    data = ov.json()
    slugs = {s["slug"] for s in data["skills"]}
    for expected_skill in ("chief-of-staff", "dept-finance", "dept-hr", "dept-sales", "dept-it", "dept-project", "sast-sca-supply-chain-auditor"):
        assert expected_skill in slugs
    assert "threat_level" in data["security_24h"]

    au = client.post("/api/system-ops/run-audit")
    assert au.status_code == 200
    assert au.json()["overall"] in ("pass", "warn")

    # Front Desk cannot inspect or trigger admin system-ops audit
    login_as(client, "desk@glenmarieproperties.com")
    assert client.get("/api/system-ops/overview").status_code == 403
    assert client.post("/api/system-ops/run-audit").status_code == 403
