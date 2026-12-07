"""Maintenance SLA math, >RM500 approval gate, tech anti-IDOR, and PM scheduler tests."""
from __future__ import annotations

from datetime import datetime

from fastapi.testclient import TestClient

from conftest import login_as
from services import maintenance_service


def test_sla_calculation_skips_weekends_for_normal():
    # Friday 2026-12-04 10:00 -> +3 working days = Wednesday 2026-12-09 10:00
    fri = datetime(2026, 12, 4, 10, 0).timestamp()
    hrs_n, due_n = maintenance_service.compute_sla_due(fri, "normal")
    assert hrs_n == 72
    assert datetime.fromtimestamp(due_n) == datetime(2026, 12, 9, 10, 0)

    hrs_e, due_e = maintenance_service.compute_sla_due(fri, "emergency")
    assert hrs_e == 4
    assert due_e == fri + 4 * 3600

    hrs_u, due_u = maintenance_service.compute_sla_due(fri, "urgent")
    assert hrs_u == 24
    assert due_u == fri + 24 * 3600


def test_work_order_over_500_approval_gate_and_tech_idor(client: TestClient):
    maint = login_as(client, "maint@glenmarieproperties.com")

    # Tech creates ticket > RM500 -> forced awaiting_approval
    wo_res = client.post(
        "/api/work-orders",
        json={
            "property_id": 1,
            "category": "electrical",
            "severity": "urgent",
            "responsibility": "common_area",
            "title": "Main switchboard breaker replacement",
            "estimated_cost_rm": 1250.0,
        },
    )
    assert wo_res.status_code == 201
    wo = wo_res.json()["work_order"]
    assert wo["requires_approval"] == 1
    assert wo["status"] == "awaiting_approval"

    # Tech cannot approve or bypass awaiting_approval
    assert client.post(f"/api/work-orders/{wo['id']}/approve", json={"note": "self"}).status_code == 403
    assert client.patch(f"/api/work-orders/{wo['id']}", json={"status": "in_progress"}).status_code == 403

    # PMO creates a ticket assigned specifically to PMO (or another user) -> maint cannot edit it
    login_as(client, "pmo@glenmarieproperties.com")
    other_res = client.post(
        "/api/work-orders",
        json={
            "property_id": 1,
            "assigned_to": 1,  # admin user
            "category": "plumbing",
            "severity": "normal",
            "title": "Admin assigned check",
            "estimated_cost_rm": 100.0,
        },
    )
    assert other_res.status_code == 201
    other_id = other_res.json()["work_order"]["id"]

    # PMO approves the >RM500 ticket -> moves to in_progress
    app_res = client.post(f"/api/work-orders/{wo['id']}/approve", json={"note": "Approved quote"})
    assert app_res.status_code == 200
    assert app_res.json()["work_order"]["status"] == "in_progress"
    assert app_res.json()["work_order"]["requires_approval"] == 0

    # Maint cannot touch ticket assigned to someone else (IDOR blocked)
    login_as(client, "maint@glenmarieproperties.com")
    assert client.patch(f"/api/work-orders/{other_id}", json={"status": "resolved"}).status_code == 403
    assert maint["role"] == "maintenance_tech"


def test_pm_schedule_spawn_and_cycle_advance(client: TestClient):
    login_as(client, "maint@glenmarieproperties.com")
    pms = client.get("/api/pm-schedules").json()["pm_schedules"]
    assert len(pms) >= 3
    pm = pms[0]
    orig_due = pm["next_due_at"]

    spawn = client.post(f"/api/pm-schedules/{pm['id']}/spawn")
    assert spawn.status_code == 201
    assert spawn.json()["work_order"]["title"].startswith("[PM]")

    comp = client.post(f"/api/pm-schedules/{pm['id']}/complete")
    assert comp.status_code == 200
    assert comp.json()["pm_schedule"]["next_due_at"] > orig_due
