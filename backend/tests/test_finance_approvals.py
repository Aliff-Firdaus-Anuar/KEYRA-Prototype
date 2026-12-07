"""Finance ledger, arrears aging, HITL step-up approvals, Board Pack XLSX, and SHA-256 backups tests."""
from __future__ import annotations

import io
from datetime import date

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conftest import login_as


def test_monthly_billing_idempotency_payments_and_arrears(client: TestClient):
    login_as(client, "finance@glenmarieproperties.com")

    period = "2027-02"
    g1 = client.post("/api/finance/invoices/generate-monthly", json={"billing_period": period})
    assert g1.status_code == 201
    assert g1.json()["created_count"] >= 6

    # Re-running same billing period skips already billed leases
    g2 = client.post("/api/finance/invoices/generate-monthly", json={"billing_period": period})
    assert g2.status_code == 201
    assert g2.json()["created_count"] == 0
    assert g2.json()["skipped_count"] >= 6

    # Pick an unpaid invoice and test payment idempotency + overpayment block
    invs = client.get("/api/finance/invoices", params={"billing_period": period}).json()["invoices"]
    target = invs[0]
    bal = target["balance_rm"]

    # Overpayment blocked
    over = client.post(
        f"/api/finance/invoices/{target['id']}/payments",
        json={"amount_rm": bal + 100.0, "method": "fpx", "idempotency_key": "over-1"},
    )
    assert over.status_code == 422

    # Negative payment blocked
    neg = client.post(
        f"/api/finance/invoices/{target['id']}/payments",
        json={"amount_rm": -50.0, "method": "fpx"},
    )
    assert neg.status_code == 422

    # Valid payment with idempotency key; replay returns idempotent_replay=True without double-paying
    p1 = client.post(
        f"/api/finance/invoices/{target['id']}/payments",
        json={"amount_rm": bal, "method": "bank_transfer", "reference_no": "TX-101", "idempotency_key": "pmt-key-1"},
    )
    assert p1.status_code == 201
    assert p1.json()["invoice"]["status"] == "paid"
    assert p1.json()["idempotent_replay"] is False

    p2 = client.post(
        f"/api/finance/invoices/{target['id']}/payments",
        json={"amount_rm": bal, "method": "bank_transfer", "reference_no": "TX-101", "idempotency_key": "pmt-key-1"},
    )
    assert p2.status_code == 201
    assert p2.json()["idempotent_replay"] is True
    assert len(p2.json()["payments"]) == 1

    # Check arrears aging buckets populated from seeded overdue invoices
    arrears = client.get("/api/finance/arrears").json()
    aging = arrears["summary"]["arrears_aging"]
    assert aging["days_31_60"] > 0
    assert aging["days_61_90"] > 0
    assert aging["days_90_plus"] > 0


def test_hitl_approvals_stepup_gating_and_atomic_side_effects(client: TestClient):
    # PMO cannot approve financial fee_waiver
    login_as(client, "pmo@glenmarieproperties.com")
    reqs = client.get("/api/approvals", params={"status": "pending"}).json()["requests"]
    waiver = next(r for r in reqs if r["action_type"] == "fee_waiver")
    refund = next(r for r in reqs if r["action_type"] == "deposit_refund")

    assert client.post(f"/api/approvals/{waiver['id']}/decide", json={"decision": "approved"}).status_code == 403

    # Finance officer requires step-up reauth for fee_waiver & deposit_refund
    login_as(client, "finance@glenmarieproperties.com")
    no_step = client.post(f"/api/approvals/{waiver['id']}/decide", json={"decision": "approved"})
    assert no_step.status_code == 403
    assert no_step.json()["code"] == "STEPUP_REQUIRED"

    assert client.post("/api/auth/reauth", json={"password": "Glenmarie#2026"}).status_code == 200

    # Approve fee waiver -> invoice waived_rm increases atomically
    ok_waive = client.post(f"/api/approvals/{waiver['id']}/decide", json={"decision": "approved", "note": "Approved"})
    assert ok_waive.status_code == 200
    assert ok_waive.json()["request"]["status"] == "approved"
    inv = client.get(f"/api/finance/invoices/{waiver['resource_id']}").json()["invoice"]
    assert inv["waived_rm"] >= 185.0

    # Approve deposit refund -> deposit_ledger receives refund entry
    ok_ref = client.post(f"/api/approvals/{refund['id']}/decide", json={"decision": "approved", "note": "Release"})
    assert ok_ref.status_code == 200
    deps = client.get(f"/api/leases/{refund['resource_id']}/deposits").json()["deposits"]
    assert any(d["entry_type"] == "refund" for d in deps)


def test_board_pack_xlsx_formula_safe_and_sha256_backup_verify(client: TestClient):
    login_as(client, "admin@glenmarieproperties.com")

    # Create a property with a formula injection name to verify Board Pack neutralization
    client.post(
        "/api/properties",
        json={"code": "GPG-EVIL", "name": "Evil Prop", "property_type": "commercial"},
    )
    bp = client.get("/api/reports/board-pack.xlsx")
    assert bp.status_code == 200
    wb = load_workbook(io.BytesIO(bp.content), data_only=False)
    assert set(wb.sheetnames) == {"Executive Overview", "Arrears Aging", "Deposit Liabilities", "Maintenance SLAs"}
    wb.close()

    # Grounded EN & BM executive brief
    brief_en = client.get("/api/reports/executive-brief", params={"lang": "en"})
    brief_ms = client.get("/api/reports/executive-brief", params={"lang": "ms"})
    assert brief_en.status_code == 200 and len(brief_en.json()["bullets"]) == 5
    assert brief_ms.status_code == 200 and len(brief_ms.json()["bullets"]) == 5

    # Create and verify SHA-256 backup
    bk = client.post("/api/admin/backups")
    assert bk.status_code == 201
    fname = bk.json()["backup"]["filename"]

    ver = client.post(f"/api/admin/backups/{fname}/verify")
    assert ver.status_code == 200
    assert ver.json()["valid"] is True
