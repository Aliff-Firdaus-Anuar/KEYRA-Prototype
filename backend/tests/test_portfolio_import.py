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
    # Rent-roll ingestion is an upload path and is restricted to the Admin.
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
        "GPG-NEW-1", "PAC Innovation Hub", "N-01-01", "1",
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
    assert dry_data["preview"][0]["property_name"] == "PAC Innovation Hub"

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


def test_shipped_rent_roll_templates_parse_with_zero_errors():
    """The templates we hand to Finance must always match the live header aliases."""
    from pathlib import Path

    from services import portfolio_service

    template_dir = Path(__file__).resolve().parents[2] / "docs" / "templates"
    actor = {"id": 1, "email": "template.check@example.com"}

    # The blank template must expose every canonical header the importer understands.
    header = (template_dir / "rent_roll_template.csv").read_text(encoding="utf-8").strip()
    mapped = set(portfolio_service._map_header(header.split(",")).values())
    assert mapped == set(portfolio_service._HEADER_ALIASES), mapped

    for name in ("rent_roll_example.csv", "rent_roll_template.xlsx"):
        path = template_dir / name
        assert path.is_file(), f"missing template {name}"
        result = portfolio_service.import_rent_roll(path.read_bytes(), name, actor, dry_run=True)
        assert result["error_count"] == 0, (name, result["errors"])
        assert result["valid_count"] >= 1, name


def test_admin_can_add_and_delete_property_and_unit(client: TestClient):
    from datetime import date, timedelta

    # PMO can add property/units but CANNOT delete them (Admin only)
    login_as(client, "pmo@glenmarieproperties.com")
    prop_res = client.post("/api/properties", json={"code": "TEST-DEL", "name": "Delete Me Tower"})
    assert prop_res.status_code == 201, prop_res.text
    prop = prop_res.json()["property"]
    unit_res = client.post("/api/units", json={"property_id": prop["id"], "unit_code": "DEL-01", "sqft": 1000, "base_rent_rm": 3000})
    assert unit_res.status_code == 201, unit_res.text
    unit = unit_res.json()["unit"]

    denied = client.delete(f"/api/units/{unit['id']}")
    assert denied.status_code == 403

    # Admin: delete without step-up is rejected
    login_as(client, "aliff.firdaus@glenmarieproperties.com", "Admin@12345")
    no_step = client.delete(f"/api/units/{unit['id']}")
    assert no_step.status_code == 403, no_step.text
    assert no_step.json()["detail"]["code"] == "STEPUP_REQUIRED"
    assert client.post("/api/auth/reauth", json={"password": "Admin@12345"}).status_code == 200

    # Unit with a lease cannot be deleted (409 guard)
    tenant = client.post(
        "/api/tenants",
        json={"full_name": "Del Test Tenant", "tenant_type": "individual", "email": "del@example.com"},
    ).json()["tenant"]
    start = date.today().isoformat()
    end = (date.today() + timedelta(days=365)).isoformat()
    lease_res = client.post(
        "/api/leases",
        json={"unit_id": unit["id"], "tenant_id": tenant["id"], "start_date": start, "end_date": end, "monthly_rent_rm": 3000.0},
    )
    assert lease_res.status_code == 201, lease_res.text
    blocked_unit = client.delete(f"/api/units/{unit['id']}")
    assert blocked_unit.status_code == 409, blocked_unit.text
    blocked_prop = client.delete(f"/api/properties/{prop['id']}")
    assert blocked_prop.status_code == 409, blocked_prop.text

    # Second empty property/unit pair deletes cleanly (Admin + step-up)
    prop2 = client.post("/api/properties", json={"code": "TEST-DEL2", "name": "Delete Me Two"}).json()["property"]
    unit2 = client.post("/api/units", json={"property_id": prop2["id"], "unit_code": "DEL-02"}).json()["unit"]
    del_unit = client.delete(f"/api/units/{unit2['id']}")
    assert del_unit.status_code == 200, del_unit.text
    del_prop = client.delete(f"/api/properties/{prop2['id']}")
    assert del_prop.status_code == 200, del_prop.text
    codes = [p["code"] for p in client.get("/api/properties").json()["properties"]]
    assert "TEST-DEL2" not in codes
    gone = client.delete(f"/api/properties/{prop2['id']}")
    assert gone.status_code == 404


def test_deleted_property_and_unit_vanish_from_bi_slicers(client: TestClient):
    """Regression: delete property (units still attached) -> gone from registry AND BI slicers/drilldown."""
    login_as(client, "pmo@glenmarieproperties.com")
    prop = client.post("/api/properties", json={"code": "GG", "name": "gg tower"}).json()["property"]
    unit = client.post(
        "/api/units",
        json={"property_id": prop["id"], "unit_code": "gg", "sqft": 500, "base_rent_rm": 1000},
    ).json()["unit"]

    login_as(client, "aliff.firdaus@glenmarieproperties.com", "Admin@12345")
    assert client.post("/api/auth/reauth", json={"password": "Admin@12345"}).status_code == 200

    # Sanity: GG:gg visible everywhere before delete
    bi_before = client.get("/api/analytics/bi-dataset").json()
    assert "GG" in [p["code"] for p in bi_before["slicers"]["properties"]]

    # One-shot property delete (service removes attached units itself)
    res = client.delete(f"/api/properties/{prop['id']}")
    assert res.status_code == 200, res.text
    assert res.json()["deleted"]["units_deleted"] >= 1

    codes = [p["code"] for p in client.get("/api/properties").json()["properties"]]
    assert "GG" not in codes
    assert client.get(f"/api/units/{unit['id']}").status_code == 404

    bi = client.get("/api/analytics/bi-dataset").json()
    assert "GG" not in [p["code"] for p in bi["slicers"]["properties"]]
    assert "GG" not in [p["property_code"] for p in bi["by_property"]]
    assert all(
        not (row["property_code"] == "GG" and row["unit_code"] == "gg")
        for row in bi["unit_drilldown"]
    )

    # Deleting only the last unit leaves an empty property shell in the registry,
    # but it must still disappear from BI slicers/charts (no live units = no BI presence).
    prop2 = client.post("/api/properties", json={"code": "GG2", "name": "shell tower"}).json()["property"]
    unit2 = client.post(
        "/api/units",
        json={"property_id": prop2["id"], "unit_code": "gg2", "sqft": 500, "base_rent_rm": 1000},
    ).json()["unit"]
    assert client.delete(f"/api/units/{unit2['id']}").status_code == 200
    assert "GG2" in [p["code"] for p in client.get("/api/properties").json()["properties"]]
    bi2 = client.get("/api/analytics/bi-dataset").json()
    assert "GG2" not in [p["code"] for p in bi2["slicers"]["properties"]]
    assert "GG2" not in [p["property_code"] for p in bi2["by_property"]]
