"""Phase 8 tests: AI War Room, PDPA-Redacted Telegram Feed, Safe Training Studio & Task Hub .ics."""
from __future__ import annotations

import json

from conftest import login_as
from services import telegram_service


def test_telegram_pdpa_redaction():
    sample = "Overdue alert for IC 900101-14-5566 acct 51234567890123 with Bearer secret123"
    redacted = telegram_service.redact_pdpa(sample)
    assert "900101-14-5566" not in redacted
    assert "51234567890123" not in redacted
    assert "secret123" not in redacted
    assert "[IC-REDACTED]" in redacted
    assert "[ACCT-REDACTED]" in redacted
    assert "[SECRET-REDACTED]" in redacted


def test_war_room_deliberation_hitl_and_telegram(client):
    # Front desk must be blocked from War Room
    login_as(client, "desk@glenmarieproperties.com")
    assert client.get("/api/war-room/missions").status_code == 403
    assert client.post("/api/war-room/missions", json={"title": "Test", "prompt": "Should fail"}).status_code == 403

    # Admin convenes all 6 specialists
    login_as(client, "admin@glenmarieproperties.com")
    res = client.post(
        "/api/war-room/missions",
        json={
            "title": "Security & Ledger Audit",
            "prompt": "Verify hourly backups, 24h intrusion counters, and deposit ledger integrity.",
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["mission"]["status"] == "awaiting_approval"
    assert len(body["messages"]) == 6
    roles = {m["agent_role"] for m in body["messages"]}
    assert roles == {
        "solution_architect",
        "senior_developer",
        "ai_engineer",
        "qa_tester",
        "debugger",
        "cybersecurity_auditor",
    }

    mid = body["mission"]["id"]
    dec = client.post(f"/api/war-room/missions/{mid}/decide", json={"decision": "approved", "note": "Cleared for Q4"})
    assert dec.status_code == 200
    assert dec.json()["mission"]["status"] == "approved"

    # Telegram feed logged both mission creation and approval safely
    tg = client.get("/api/war-room/telegram")
    assert tg.status_code == 200
    assert len(tg.json()["dispatches"]) >= 2


def test_safe_training_studio_and_lora_export(client):
    # Staff submits curated Q&A correction
    login_as(client, "desk@glenmarieproperties.com")
    sub = client.post(
        "/api/training/pairs",
        json={
            "question": "Where do contractors collect loading bay passes?",
            "approved_answer": "Register at Level G Security Guardhouse with RM 500 refundable deposit per SOP 1.4.",
            "department": "pmo",
        },
    )
    assert sub.status_code == 201, sub.text
    pid = sub.json()["pair"]["id"]
    assert client.post(f"/api/training/pairs/{pid}/review", json={"decision": "approved"}).status_code == 403

    # Admin approves -> auto-indexes into RAG memory + exports clean LoRA JSONL
    login_as(client, "admin@glenmarieproperties.com")
    rev = client.post(f"/api/training/pairs/{pid}/review", json={"decision": "approved"})
    assert rev.status_code == 200, rev.text
    assert rev.json()["pair"]["status"] == "approved"
    assert rev.json()["indexed_document"]["doc_type"] == "training_qa"

    ex = client.get("/api/training/export.jsonl")
    assert ex.status_code == 200
    assert ex.headers.get("cache-control") == "no-store"
    lines = [ln for ln in ex.text.splitlines() if ln.strip()]
    assert len(lines) >= 1
    parsed = json.loads(lines[-1])
    assert len(parsed["messages"]) == 3


def test_task_hub_shortcuts_overdue_and_ics_invite(client):
    login_as(client, "admin@glenmarieproperties.com")

    # Shortcut parsing task + overdue past task
    r1 = client.post(
        "/api/tasks",
        json={
            "title": "Inspect HVAC chillers #maintenance !high @tomorrow unit:A-08-01",
            "meeting_at": "2026-12-10T10:30",
            "meeting_link": "https://teams.microsoft.com/l/meetup-join/glenmarie",
        },
    )
    assert r1.status_code == 201, r1.text
    t1 = r1.json()["task"]
    assert t1["title"] == "Inspect HVAC chillers"
    assert t1["category"] == "maintenance"
    assert t1["priority"] == "high"
    assert t1["unit_code"] == "A-08-01"
    assert t1["has_meeting"] is True

    r_over = client.post("/api/tasks", json={"title": "Follow up overdue rent #finance !high @2024-01-01"})
    assert r_over.status_code == 201
    assert r_over.json()["task"]["is_overdue"] is True

    lst = client.get("/api/tasks")
    assert lst.status_code == 200
    assert lst.json()["summary"]["overdue_count"] >= 1
    assert lst.json()["summary"]["upcoming_meetings_count"] >= 1

    # Stage transition + ICS calendar invite download
    up = client.patch(f"/api/tasks/{t1['id']}", json={"status": "in_progress"})
    assert up.status_code == 200
    assert up.json()["task"]["status"] == "in_progress"

    ics = client.get(f"/api/tasks/{t1['id']}/invite.ics")
    assert ics.status_code == 200
    assert "BEGIN:VCALENDAR" in ics.text
    assert "Inspect HVAC chillers" in ics.text
    assert "teams.microsoft.com" in ics.text
