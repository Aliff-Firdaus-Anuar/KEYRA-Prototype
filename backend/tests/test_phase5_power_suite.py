"""Phase 5 High-ROI Suite tests: Branded PDFs, Proactive Alerts, Tenant QR Portal, Visitor Check-In & Voice."""
from __future__ import annotations

import io
from datetime import date

from pypdf import PdfReader

from conftest import login_as


def test_branded_pdfs_generation_and_rbac(client):
    login_as(client, "finance@glenmarieproperties.com")

    # 1. Board Pack PDF
    r_bp = client.get("/api/reports/board-pack.pdf")
    assert r_bp.status_code == 200
    assert r_bp.headers["content-type"].startswith("application/pdf")
    assert r_bp.content.startswith(b"%PDF-1.4")
    assert b"%%EOF" in r_bp.content[-32:]
    bp_text = PdfReader(io.BytesIO(r_bp.content)).pages[0].extract_text()
    assert "GLENMARIE PROPERTY GROUP" in bp_text
    assert "EXECUTIVE BOARD PACK SUMMARY" in bp_text

    # 2. Invoice / Receipt PDF
    invs = client.get("/api/finance/invoices").json()["invoices"]
    assert len(invs) >= 1
    paid_inv = next((i for i in invs if i["status"] == "paid"), invs[0])
    r_inv = client.get(f"/api/reports/invoices/{paid_inv['id']}/pdf")
    assert r_inv.status_code == 200
    inv_text = PdfReader(io.BytesIO(r_inv.content)).pages[0].extract_text()
    assert paid_inv["invoice_no"] in inv_text

    # 3. Move-Out Settlement PDF in EN and BM
    leases = client.get("/api/leases").json()["leases"]
    lid = leases[0]["id"]
    for lang, marker in (("en", "DEPOSIT SETTLEMENT STATEMENT"), ("ms", "PENYATA PULANGAN DEPOSIT")):
        r_set = client.get(f"/api/reports/leases/{lid}/settlement.pdf?lang={lang}")
        assert r_set.status_code == 200
        set_text = PdfReader(io.BytesIO(r_set.content)).pages[0].extract_text()
        assert marker in set_text

    # 4. Maintenance Tech blocked from financial PDFs (RBAC)
    login_as(client, "maint@glenmarieproperties.com")
    assert client.get("/api/reports/board-pack.pdf").status_code == 403
    assert client.get(f"/api/reports/invoices/{paid_inv['id']}/pdf").status_code == 403


def test_proactive_alerts_feed_scoping_and_whatsapp_templates(client):
    # Finance / PMO sees arrears, leases & approvals with EN/BM WhatsApp links
    login_as(client, "pmo@glenmarieproperties.com")
    feed = client.get("/api/alerts/feed").json()
    assert feed["counts"]["total"] >= 1
    assert any(a["kind"] in ("arrears", "sla", "approval", "lease_expiry") for a in feed["alerts"])
    arrears_alerts = [a for a in feed["alerts"] if a["kind"] == "arrears"]
    if arrears_alerts:
        assert arrears_alerts[0]["wa_url_en"].startswith("https://wa.me/?text=")
        assert "Kepada " in arrears_alerts[0]["wa_message_ms"]

    # Maintenance tech never receives financial arrears or lease expiry alerts
    login_as(client, "maint@glenmarieproperties.com")
    tech_feed = client.get("/api/alerts/feed").json()
    assert all(a["kind"] not in ("arrears", "lease_expiry", "deposit_refund") for a in tech_feed["alerts"])


def test_public_tenant_qr_portal_defect_and_visitor_checkin(client):
    # Clear cookies so public portal routes run completely unauthenticated (no CSRF/session)
    client.cookies.clear()
    client.headers.pop("X-CSRF-Token", None)

    # 1. Invalid photo magic bytes rejected cleanly with 422
    bad = client.post(
        "/api/public/report-defect",
        data={"unit_code": "A-08-02", "category": "plumbing", "urgency": "emergency", "title": "Leaking pipe"},
        files={"photo": ("evil.png", b"NOT_PNG_BYTES", "image/png")},
    )
    assert bad.status_code == 422

    # 2. Valid defect + valid PNG creates ticket without leaking tenant/owner PII
    png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00"
    ok_def = client.post(
        "/api/public/report-defect",
        data={
            "unit_code": "A-08-02",
            "category": "plumbing",
            "urgency": "emergency",
            "title": "Water leak under pantry sink",
            "reporter_name": "Puan Aisyah",
            "reporter_phone": "012-5550199",
        },
        files={"photo": ("sink.png", png_bytes, "image/png")},
    )
    assert ok_def.status_code == 201, ok_def.text
    d_body = ok_def.json()
    assert d_body["reference_no"].startswith("WO-")
    assert d_body["sla_hours"] == 4
    assert "owner" not in d_body and "id_number" not in str(d_body)

    # 3. Public visitor pre-registration
    vis_resp = client.post(
        "/api/public/visitor-prereg",
        json={
            "unit_code": "A-08-02",
            "visitor_name": "En. Hafiz Contractor",
            "vehicle_plate": "VBC 9988",
            "visit_date": date.today().isoformat(),
            "purpose": "contractor",
        },
    )
    assert vis_resp.status_code == 201, vis_resp.text
    v_body = vis_resp.json()
    assert v_body["reference_no"].startswith("VIS-")

    # 4. Staff Front Desk sees visitor pre-reg and checks them in
    login_as(client, "desk@glenmarieproperties.com")
    vis_list = client.get("/api/operations/visitors").json()["visitors"]
    rec = next(v for v in vis_list if v["reference_no"] == v_body["reference_no"])
    assert rec["status"] == "expected"

    upd = client.patch(f"/api/operations/visitors/{rec['id']}/status", json={"status": "checked_in"})
    assert upd.status_code == 200
    assert upd.json()["visitor"]["status"] == "checked_in"

    # Finance officer cannot access visitor check-in endpoint
    login_as(client, "finance@glenmarieproperties.com")
    assert client.get("/api/operations/visitors").status_code == 403


def test_voice_transcribe_endpoint_offline_safe(client, monkeypatch):
    monkeypatch.setenv("KEYRA_DISABLE_WHISPER", "1")
    login_as(client, "maint@glenmarieproperties.com")
    denied = client.post("/api/copilot/voice-transcribe", files={"file": ("note.webm", b"RIFF0000WAVEfmt", "audio/webm")})
    assert denied.status_code == 403

    login_as(client, "admin@glenmarieproperties.com")
    empty = client.post("/api/copilot/voice-transcribe", files={"file": ("empty.webm", b"", "audio/webm")})
    assert empty.status_code == 422

    ok = client.post("/api/copilot/voice-transcribe", files={"file": ("note.webm", b"RIFF0000WAVEfmt", "audio/webm")})
    assert ok.status_code == 200, ok.text
    assert ok.json()["engine"] == "disabled"
