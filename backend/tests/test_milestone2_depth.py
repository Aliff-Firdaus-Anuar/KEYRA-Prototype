"""Milestone 2 verification tests: Live War Room diagnostics, Task Hub calendar math, and Entra OAuth2 + PKCE."""
from __future__ import annotations

import asyncio
from datetime import date, timedelta
from urllib.parse import parse_qs, urlparse

import httpx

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


class _FakeResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    def json(self) -> dict:
        return self._payload


def test_microsoft_sso_status_pkce_and_mocked_callback(client, monkeypatch):
    # Unconfigured baseline: never expose secret, login returns 503
    st0 = client.get("/api/auth/microsoft/status")
    assert st0.status_code == 200
    assert st0.json()["configured"] is False
    assert "client_secret" not in st0.json()
    assert client.get("/api/auth/microsoft/login", follow_redirects=False).status_code == 503

    monkeypatch.setenv("KEYRA_AZURE_TENANT_ID", "11111111-2222-3333-4444-555555555555")
    monkeypatch.setenv("KEYRA_AZURE_CLIENT_ID", "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")
    monkeypatch.setenv("KEYRA_AZURE_CLIENT_SECRET", "super-secret-do-not-leak")
    monkeypatch.setenv("KEYRA_AZURE_REDIRECT_URI", "http://testserver/api/auth/microsoft/callback")

    st1 = client.get("/api/auth/microsoft/status")
    assert st1.status_code == 200
    assert st1.json()["configured"] is True
    assert "super-secret-do-not-leak" not in st1.text

    login_redirect = client.get("/api/auth/microsoft/login?next=/profile", follow_redirects=False)
    assert login_redirect.status_code == 302
    loc = login_redirect.headers["location"]
    parsed = urlparse(loc)
    qs = parse_qs(parsed.query)
    assert parsed.netloc == "login.microsoftonline.com"
    assert qs["code_challenge_method"] == ["S256"]
    assert qs["domain_hint"] == ["glenmarieproperties.com"]
    state = qs["state"][0]

    # Invalid state must fail
    bad_cb = client.get("/api/auth/microsoft/callback?code=abc&state=bogus", follow_redirects=False)
    assert bad_cb.status_code == 400

    # Mock Entra token + Graph profile + inbox + calendar
    monkeypatch.setattr(
        httpx,
        "post",
        lambda url, data=None, timeout=10.0: _FakeResponse(
            200,
            {"access_token": "mock-graph-token-xyz", "expires_in": 3600},
        ),
    )

    def _fake_get(url: str, headers=None, timeout=10.0):
        if "/v1.0/me?" in url:
            return _FakeResponse(
                200,
                {
                    "displayName": "PMO Manager",
                    "mail": "pmo@glenmarieproperties.com",
                    "jobTitle": "Senior PMO Manager (Synced)",
                    "officeLocation": "Glenmarie HQ Level 8 Suite B",
                    "businessPhones": ["03-5569 8800"],
                },
            )
        if "mailFolders/inbox" in url:
            return _FakeResponse(200, {"unreadItemCount": 7, "totalItemCount": 42})
        return _FakeResponse(
            200,
            {
                "value": [
                    {
                        "subject": "Glenmarie Board Pack Review",
                        "start": {"dateTime": "2026-12-10T10:00:00"},
                        "location": {"displayName": "Microsoft Teams"},
                        "isOnlineMeeting": True,
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx, "get", _fake_get)

    cb = client.get(f"/api/auth/microsoft/callback?code=valid-code-1&state={state}", follow_redirects=False)
    assert cb.status_code == 302, cb.text
    assert cb.headers["location"] == "/profile"
    assert client.cookies.get("keyra_v3_session")
    assert client.cookies.get("keyra_v3_csrf")

    # Reusing single-use state must be rejected
    replay = client.get(f"/api/auth/microsoft/callback?code=valid-code-1&state={state}", follow_redirects=False)
    assert replay.status_code == 400

    # Outlook summary uses live Graph token in RAM without leaking/storing email bodies
    outlook = client.get("/api/identity/outlook-summary")
    assert outlook.status_code == 200, outlook.text
    odata = outlook.json()
    assert odata["mode"] == "graph_live"
    assert odata["unread_count"] == 7
    assert odata["calendar_events"][0]["subject"] == "Glenmarie Board Pack Review"

    # External @gmail.com user must be blocked cleanly even via Graph
    login2 = client.get("/api/auth/microsoft/login", follow_redirects=False)
    state2 = parse_qs(urlparse(login2.headers["location"]).query)["state"][0]
    monkeypatch.setattr(
        httpx,
        "get",
        lambda url, headers=None, timeout=10.0: _FakeResponse(
            200,
            {"displayName": "External", "mail": "outsider@gmail.com"},
        ),
    )
    ext_cb = client.get(f"/api/auth/microsoft/callback?code=ext-1&state={state2}", follow_redirects=False)
    assert ext_cb.status_code == 403
