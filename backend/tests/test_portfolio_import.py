"""Portfolio CRUD, Unit 360°, Rent-Roll CSV/XLSX import & formula injection tests."""
from __future__ import annotations

import io

from fastapi.testclient import TestClient
from openpyxl import Workbook

from conftest import login_as


def test_unit_360_and_masked_owner(client: TestClient):
    login_as(client, "leasing@glenmarieproperties.com")
    units = client.get("/api/units").json()["units"]
    assert len(units) >= 10
    first_id = units[0]["id"]

    u360 = client.get(f"/api/units/{first_id}/360")
    assert u360.status_code == 200
    body = u360.json()
    assert body["unit"]["id"] == first_id
    assert body["owner"] is not None
    # Verify encrypted columns never leak
    assert "id_number_enc" not in body["owner"]
    assert "bank_account_enc" not in body["owner"]
    assert body["deposit_summary_rm"]["total_held_rm"] > 0


def test_xlsx_rent_roll_import_dry_run_commit_and_formula_sanitization(client: TestClient):
    # Rent-roll ingestion is an upload path and is restricted to the Super Admin.
    login_as(client, "pmo@glenmarieproperties.com")
    denied = client.post(
        "/api/properties/import",
        files={"file": ("rentroll.csv", b"property_code,unit_code\nGPG-X,X-01-01\n", "text/csv")},
        data={"dry_run": "true"},
    )
    assert denied.status_code == 403

    login_as(client, "admin@glenmarieproperties.com")

    # 1. CSV import tests literal formula-injection sanitization
    csv_payload = (
        "property_code,property_name,unit_code,floor,sqft,base_rent_rm,service_charge_rm,owner_name,owner_email\n"
        "GPG-CSV-1,\"=HYPERLINK(\"\"http://evil.test\"\",\"\"Click\"\")\",C-01-01,1,1100,3500,450,\"=CMD|'/C calc'!A0\",csv.owner@example.com\n"
    ).encode("utf-8")

    dry_csv = client.post(
        "/api/properties/import",
        files={"file": ("rentroll.csv", csv_payload, "text/csv")},
        data={"dry_run": "true"},
    )
    assert dry_csv.status_code == 200
    assert dry_csv.json()["preview"][0]["property_name"].startswith("'=")
    assert dry_csv.json()["preview"][0]["owner_name"].startswith("'=")

    # 2. XLSX import tests workbook dry-run & atomic commit
    wb = Workbook()
    ws = wb.active
    ws.append([
        "property_code", "property_name", "unit_code", "floor",
        "sqft", "base_rent_rm", "service_charge_rm", "owner_name", "owner_email",
    ])
    ws.append([
        "GPG-NEW-1", "Glenmarie Innovation Hub", "N-01-01", "1",
        1200, 4200.50, 500, "Syarikat Maju Sdn Bhd", "owner.new@example.com",
    ])
    buf = io.BytesIO()
    wb.save(buf)
    xlsx_bytes = buf.getvalue()

    dry = client.post(
        "/api/properties/import",
        files={"file": ("rentroll.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"dry_run": "true"},
    )
    assert dry.status_code == 200
    dry_data = dry.json()
    assert dry_data["committed"] is False
    assert dry_data["valid_count"] == 1
    assert dry_data["preview"][0]["property_name"] == "Glenmarie Innovation Hub"

    commit = client.post(
        "/api/properties/import",
        files={"file": ("rentroll.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"dry_run": "false"},
    )
    assert commit.status_code == 200
    c_data = commit.json()
    assert c_data["committed"] is True
    assert c_data["created_properties"] == 1
    assert c_data["created_units"] == 1
    assert c_data["created_owners"] == 1

    # 3. Verify negative rent in CSV is rejected at validation step
    bad_csv = b"property_code,unit_code,base_rent_rm\nGPG-TOWER-A,A-99-01,-500\n"
    bad = client.post(
        "/api/properties/import",
        files={"file": ("bad.csv", bad_csv, "text/csv")},
        data={"dry_run": "false"},
    )
    assert bad.status_code == 200
    assert bad.json()["committed"] is False
    assert bad.json()["error_count"] == 1
