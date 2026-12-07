"""Tenancy lifecycle: deposit rules, 409 double-lease, 6-step checklist, 60d notice -> 30d refund, PDPA."""
from __future__ import annotations

from datetime import date, timedelta

from fastapi.testclient import TestClient

from conftest import login_as


def test_create_lease_auto_deposits_checklists_and_conflict(client: TestClient):
    login_as(client, "leasing@glenmarieproperties.com")

    vacant = [u for u in client.get("/api/units", params={"occupancy_status": "vacant"}).json()["units"]]
    assert len(vacant) >= 1
    unit_id = vacant[0]["id"]

    t_res = client.post(
        "/api/tenants",
        json={
            "full_name": "Zainal Abidin",
            "company_name": "Zainal Studio Sdn Bhd",
            "tenant_type": "individual",
            "id_number": "850101105544",
            "email": "zainal@example.com",
            "phone": "012-999 8877",
        },
    )
    assert t_res.status_code == 201
    tenant = t_res.json()["tenant"]
    assert tenant["id_number_masked"] == "xxxxxx-xx-5544"
    assert "id_number_enc" not in tenant

    start = date.today().isoformat()
    end = (date.today() + timedelta(days=365)).isoformat()
    lease_res = client.post(
        "/api/leases",
        json={
            "unit_id": unit_id,
            "tenant_id": tenant["id"],
            "start_date": start,
            "end_date": end,
            "monthly_rent_rm": 4000.0,
            "service_charge_rm": 600.0,
        },
    )
    assert lease_res.status_code == 201
    detail = lease_res.json()
    assert detail["lease"]["security_deposit_rm"] == 8000.0
    assert detail["lease"]["utility_deposit_rm"] == 2000.0
    assert detail["deposit_balance"]["total_held_rm"] == 10000.0
    assert len(detail["checklists"]) == 6

    # Attempting to lease the same unit again must return 409 Conflict
    dup = client.post(
        "/api/leases",
        json={
            "unit_id": unit_id,
            "tenant_id": tenant["id"],
            "start_date": start,
            "end_date": end,
            "monthly_rent_rm": 4000.0,
        },
    )
    assert dup.status_code == 409

    # Toggle first onboarding checklist step
    step_id = detail["checklists"][0]["id"]
    toggled = client.patch(
        f"/api/leases/{detail['lease']['id']}/checklists/{step_id}",
        json={"is_done": True, "notes": "Keys handed over"},
    )
    assert toggled.status_code == 200
    assert toggled.json()["step"]["is_done"] == 1

    # Record 60-day termination notice and check 30-day refund SLA calculation
    eff = date.today() + timedelta(days=60)
    notice = client.post(
        f"/api/leases/{detail['lease']['id']}/notices",
        json={
            "notice_type": "termination_60d",
            "notice_date": start,
            "effective_date": eff.isoformat(),
            "notes": "Tenant relocating",
        },
    )
    assert notice.status_code == 201
    n_body = notice.json()["notice"]
    assert n_body["refund_due_date"] == (eff + timedelta(days=30)).isoformat()

    # Check audited PII reveal returns full NRIC and writes audit_log
    reveal = client.post(
        "/api/pii/reveal",
        json={"resource_type": "tenant", "resource_id": tenant["id"], "field": "id_number", "reason": "Prepare tenancy stamping"},
    )
    assert reveal.status_code == 200
    assert reveal.json()["value"] == "850101105544"

    login_as(client, "admin@glenmarieproperties.com")
    audit_actions = [e["action"] for e in client.get("/api/admin/audit").json()["events"]]
    assert "pii_revealed" in audit_actions
