"""6-role RBAC negative matrix & anti-IDOR checks across Phase 1 resources."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from conftest import login_as


@pytest.mark.parametrize(
    ("email", "can_edit_portfolio", "can_view_admin_users", "can_reveal_pii"),
    [
        ("admin@glenmarieproperties.com", True, True, True),
        ("pmo@glenmarieproperties.com", True, True, True),
        ("leasing@glenmarieproperties.com", True, False, True),
        ("maint@glenmarieproperties.com", False, False, False),
        ("finance@glenmarieproperties.com", False, False, True),
        ("desk@glenmarieproperties.com", False, False, False),
    ],
)
def test_six_role_rbac_matrix(
    client: TestClient,
    email: str,
    can_edit_portfolio: bool,
    can_view_admin_users: bool,
    can_reveal_pii: bool,
):
    login_as(client, email)

    # All active roles can read portfolio & units
    assert client.get("/api/properties").status_code == 200
    assert client.get("/api/units").status_code == 200
    assert client.get("/api/dashboard/summary").status_code == 200

    # Portfolio mutations
    prop_res = client.post(
        "/api/properties",
        json={"code": f"T-{email.split('@')[0].upper()}", "name": "Test Prop", "property_type": "commercial"},
    )
    assert prop_res.status_code == (201 if can_edit_portfolio else 403)

    # Admin user listing
    users_res = client.get("/api/admin/users")
    assert users_res.status_code == (200 if can_view_admin_users else 403)

    # Audit log strictly super_admin only
    audit_res = client.get("/api/admin/audit")
    assert audit_res.status_code == (200 if email.startswith("admin@") else 403)

    # PDPA PII reveal
    pii_res = client.post(
        "/api/pii/reveal",
        json={"resource_type": "tenant", "resource_id": 1, "field": "id_number", "reason": "Verify tenancy ID"},
    )
    assert pii_res.status_code == (200 if can_reveal_pii else 403)


def test_deposit_write_restricted_to_finance_and_admin(client: TestClient):
    login_as(client, "leasing@glenmarieproperties.com")
    res = client.post(
        "/api/leases/1/deposits",
        json={"deposit_type": "security", "entry_type": "received", "amount_rm": 500, "description": "Extra"},
    )
    assert res.status_code == 403

    # Front desk cannot view deposit ledger? Wait: front_desk is in _DEPOSIT_READERS per DATABASE.md,
    # whereas maintenance_tech has '-' on deposit ledger.
    login_as(client, "maint@glenmarieproperties.com")
    assert client.get("/api/leases/1/deposits").status_code == 403

    # Finance officer can write deduction only after step-up reauth
    login_as(client, "finance@glenmarieproperties.com")
    no_step = client.post(
        "/api/leases/1/deposits",
        json={"deposit_type": "security", "entry_type": "deduction", "amount_rm": 250, "description": "Repair"},
    )
    assert no_step.status_code == 403
    assert no_step.json()["detail"]["code"] == "STEPUP_REQUIRED"

    assert client.post("/api/auth/reauth", json={"password": "Glenmarie#2026"}).status_code == 200
    ok = client.post(
        "/api/leases/1/deposits",
        json={"deposit_type": "security", "entry_type": "deduction", "amount_rm": 250, "description": "Repair"},
    )
    assert ok.status_code == 201
    assert ok.json()["deposit_balance"]["security"] == 14150.0
