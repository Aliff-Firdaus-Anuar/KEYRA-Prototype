"""Phase 9 tests: @glenmarieproperties.com auto-identity detection, Staff Profile, Alert Feed & SSE bus."""
from __future__ import annotations

import asyncio

from conftest import login_as
from services import event_bus


def test_directory_preview_auto_detect(client):
    res = client.get("/api/identity/directory-preview?username=pmo")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["detected"] is True
    prof = body["profile"]
    assert prof["email"] == "pmo@glenmarieproperties.com"
    assert prof["department"] == "pmo"
    assert prof["job_title"]
    assert "Wisma DRB-Hicom" in prof["office_location"]

    # Unknown or external domain must return detected=False without leaking data
    miss = client.get("/api/identity/directory-preview?username=unknown.person")
    assert miss.status_code == 200
    assert miss.json()["detected"] is False

    ext = client.get("/api/identity/directory-preview?username=attacker@gmail.com")
    assert ext.status_code == 200
    assert ext.json()["detected"] is False


def test_staff_profile_update_and_personal_activity_log(client):
    login_as(client, "leasing@glenmarieproperties.com")
    me = client.get("/api/identity/me")
    assert me.status_code == 200, me.text
    assert me.json()["profile"]["email"] == "leasing@glenmarieproperties.com"

    upd = client.patch(
        "/api/identity/me",
        json={
            "job_title": "Lead Commercial Leasing",
            "office_location": "Wisma DRB-Hicom - Level 3",
            "phone": "03-5569 1122",
        },
    )
    assert upd.status_code == 200
    assert upd.json()["profile"]["office_location"] == "Wisma DRB-Hicom - Level 3"

    # Office locations outside the Wisma DRB-Hicom Level 1-6 list are rejected
    bad_loc = client.patch(
        "/api/identity/me",
        json={
            "job_title": "Lead Commercial Leasing",
            "office_location": "Wisma DRB-Hicom - Level 9",
            "phone": "03-5569 1122",
        },
    )
    assert bad_loc.status_code == 422
    assert bad_loc.json()["code"] == "INVALID_OFFICE_LOCATION"

    me2 = client.get("/api/identity/me")
    assert any(ev["action"] == "profile_updated" for ev in me2.json()["activity"])


def test_proactive_alerts_include_tasks_and_meetings(client):
    login_as(client, "admin@glenmarieproperties.com")
    client.post(
        "/api/tasks",
        json={
            "title": "Overdue fire drill review #compliance !high @2024-01-01",
            "meeting_at": "2026-12-12T14:00",
        },
    )
    client.post(
        "/api/tasks",
        json={
            "title": "Q4 Finance Teams Sync #finance",
            "meeting_at": "2026-12-15T09:30",
            "meeting_link": "https://teams.microsoft.com/l/meetup-join/q4",
        },
    )
    feed = client.get("/api/alerts/feed")
    assert feed.status_code == 200
    kinds = {a["kind"] for a in feed.json()["alerts"]}
    assert "task_overdue" in kinds
    assert "meeting" in kinds


def test_sse_event_bus_roundtrip():
    async def _run():
        sub = event_bus.subscribe()
        _, q = sub
        try:
            sent = event_bus.publish("test_ping", {"ok": True})
            assert sent >= 1
            ev = await asyncio.wait_for(q.get(), timeout=1.0)
            assert ev["topic"] == "test_ping"
            assert ev["payload"]["ok"] is True
        finally:
            event_bus.unsubscribe(sub)

    asyncio.run(_run())


def test_task_delete_idor_blocked(client):
    login_as(client, "admin@glenmarieproperties.com")
    r = client.post("/api/tasks", json={"title": "Admin confidential task #management"})
    assert r.status_code == 201
    tid = r.json()["task"]["id"]

    # Another non-manager staff member cannot delete admin's task
    login_as(client, "desk@glenmarieproperties.com")
    denied = client.delete(f"/api/tasks/{tid}")
    assert denied.status_code == 403

    # Owner / admin can delete cleanly
    login_as(client, "admin@glenmarieproperties.com")
    ok = client.delete(f"/api/tasks/{tid}")
    assert ok.status_code == 200


def test_seeded_sop_docs_indexed_as_markdown(client):
    login_as(client, "admin@glenmarieproperties.com")
    docs = client.get("/api/documents").json()["documents"]
    by_name = {d["filename"]: d for d in docs}
    expected = (
        "Glenmarie_Tenancy_FAQ_SOP.md",
        "Glenmarie_Maintenance_SLA_SOP.md",
        "Glenmarie_Facility_Booking_Visitor_Security_SOP.md",
    )
    for name in expected:
        assert name in by_name, f"Missing seeded SOP {name}"
        md = client.get(f"/api/documents/{by_name[name]['id']}/markdown")
        assert md.status_code == 200
        assert len(md.json()["document"]["markdown"]) > 50
