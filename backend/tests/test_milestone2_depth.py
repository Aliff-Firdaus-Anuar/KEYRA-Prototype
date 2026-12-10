"""Milestone 2 verification tests: Live War Room diagnostics, Task Hub calendar math, and local-only auth (no Microsoft/Outlook sync)."""
from __future__ import annotations

import asyncio
from datetime import date, timedelta

from conftest import login_as
from services import event_bus


def test_war_room_live_diagnostics_and_rbac(client):
    login_as(client, "leasing@glenmarieproperties.com")
    denied = client.get("/api/war-room/diagnostics")
    assert denied.status_code == 403

    login_as(client, "admin@glenmarieproperties.com")
    res = client.get("/api/war-room/diagnostics")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["overall"] in ("pass", "warn"), body
    probes = {p["specialist_role"]: p for p in body["probes"]}
    assert set(probes.keys()) == {
        "solution_architect",
        "senior_developer",
        "ai_engineer",
        "qa_tester",
        "debugger",
        "cybersecurity_auditor",
    }
    assert probes["solution_architect"]["status"] == "pass"
    assert probes["solution_architect"]["metrics"]["layer_leaks"] == 0
    assert probes["senior_developer"]["metrics"]["bare_excepts"] == 0
    assert probes["senior_developer"]["metrics"]["xss_sinks"] == 0
    assert probes["cybersecurity_auditor"]["status"] == "pass"
    assert probes["cybersecurity_auditor"]["metrics"]["unprotected_routes"] == 0

    mission_resp = client.post(
        "/api/war-room/missions",
        json={
            "title": "Milestone 2 Security & Layer Audit",
            "prompt": "Verify zero layer leaks, route auth coverage, and Vault grounding.",
        },
    )
    assert mission_resp.status_code == 201, mission_resp.text
    detail = mission_resp.json()
    assert len(detail["messages"]) == 6
    assert "layer violations" in detail["messages"][0]["content"]


def test_task_hub_calendar_days_and_due_date_reschedule(client):
    login_as(client, "pmo@glenmarieproperties.com")
    tomorrow_iso = (date.today() + timedelta(days=1)).isoformat()

    created = client.post(
        "/api/tasks",
        json={"title": f"Inspect chiller plant #maintenance !high @{tomorrow_iso} unit:A-02-01"},
    )
    assert created.status_code == 201, created.text
    task = created.json()["task"]
    assert task["days_remaining"] == 1
    assert task["is_overdue"] is False

    bad_patch = client.patch(f"/api/tasks/{task['id']}", json={"due_date": "not-a-date"})
    assert bad_patch.status_code == 422

    async def _exercise_sse_and_patch() -> list[dict]:
        sub = event_bus.subscribe()
        _, q = sub
        try:
            next_week = (date.today() + timedelta(days=7)).isoformat()
            res = client.patch(f"/api/tasks/{task['id']}", json={"due_date": next_week, "status": "review"})
            assert res.status_code == 200, res.text
            assert res.json()["task"]["days_remaining"] == 7
            ev1 = await asyncio.wait_for(q.get(), timeout=1.0)
            del_res = client.delete(f"/api/tasks/{task['id']}")
            assert del_res.status_code == 200
            ev2 = await asyncio.wait_for(q.get(), timeout=1.0)
            return [ev1, ev2]
        finally:
            event_bus.unsubscribe(sub)

    events = asyncio.run(_exercise_sse_and_patch())
    assert [ev["topic"] for ev in events] == ["task_updated", "task_deleted"]


def test_microsoft_sso_and_outlook_sync_removed(client):
    # Entra SSO + Graph sync endpoints are gone entirely (local password auth only)
    assert client.get("/api/auth/microsoft/status").status_code == 404
    assert client.get("/api/auth/microsoft/login", follow_redirects=False).status_code == 404
    assert client.get("/api/auth/microsoft/callback", follow_redirects=False).status_code == 404

    login_as(client, "admin@glenmarieproperties.com")
    assert client.get("/api/identity/outlook-summary").status_code == 404

    # Local directory preview still works without any Microsoft config payload
    preview = client.get("/api/identity/directory-preview?username=admin")
    assert preview.status_code == 200, preview.text
    assert "m365" not in preview.json()

    me = client.get("/api/identity/me")
    assert me.status_code == 200, me.text
    assert "m365" not in me.json()

    tasks = client.get("/api/tasks")
    assert tasks.status_code == 200, tasks.text
    assert "m365" not in tasks.json()["summary"]


