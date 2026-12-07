"""Tests for Agentic MCP/Copilot tools, traces, follow-ups, slash commands, and 24h Live Telemetry."""
from __future__ import annotations

import asyncio

from conftest import login_as
from services import event_bus


def test_agentic_tools_trace_followups_and_capabilities(client):
    login_as(client, "desk@glenmarieproperties.com")
    caps_staff = client.get("/api/copilot/capabilities")
    assert caps_staff.status_code == 200, caps_staff.text
    cs = caps_staff.json()
    assert cs["documents_total"] >= 4
    tool_names = {t["name"] for t in cs["mcp_tools"]}
    assert "keyra_search_sops" in tool_names
    assert "keyra_get_portfolio_kpis" in tool_names
    assert "keyra_get_security_pulse" not in tool_names  # Admin/PMO-only guard

    # Front Desk must never receive SecurityPulseCard even if asking /security
    sec_denied = client.post("/api/copilot/chat", json={"question": "/security"})
    assert sec_denied.status_code == 200
    assert not any(c["type"] == "SecurityPulseCard" for c in sec_denied.json()["cards"])

    login_as(client, "admin@glenmarieproperties.com")
    caps_admin = client.get("/api/copilot/capabilities").json()
    assert "keyra_get_security_pulse" in {t["name"] for t in caps_admin["mcp_tools"]}

    # /kpi slash command -> PortfolioKpiCard + agent_steps + follow_ups
    kpi_res = client.post("/api/copilot/chat", json={"question": "/kpi"})
    assert kpi_res.status_code == 200, kpi_res.text
    kb = kpi_res.json()
    assert any(c["type"] == "PortfolioKpiCard" for c in kb["cards"])
    assert len(kb["agent_steps"]) >= 3
    assert len(kb["follow_ups"]) >= 2

    # /expiring -> LeaseRadarCard
    exp_res = client.post("/api/copilot/chat", json={"question": "/expiring"})
    assert exp_res.status_code == 200
    assert any(c["type"] == "LeaseRadarCard" for c in exp_res.json()["cards"])

    # /task -> TaskDraftCard (HITL, does not auto-mutate tasks table)
    task_res = client.post(
        "/api/copilot/chat",
        json={"question": "/task Inspect chiller pump #maintenance !high @tomorrow unit:A-08-02"},
    )
    assert task_res.status_code == 200
    drafts = [c for c in task_res.json()["cards"] if c["type"] == "TaskDraftCard"]
    assert drafts and drafts[0]["priority"] == "high" and drafts[0]["category"] == "maintenance"

    # /security -> SecurityPulseCard for Admin
    sec_ok = client.post("/api/copilot/chat", json={"question": "/security"})
    assert sec_ok.status_code == 200
    assert any(c["type"] == "SecurityPulseCard" for c in sec_ok.json()["cards"])

    # mode="sop_only" must skip SQL cards even when naming Unit A-08-02
    sop_only = client.post(
        "/api/copilot/chat",
        json={"question": "Unit A-08-02 termination notice SOP rules", "mode": "sop_only"},
    )
    assert sop_only.status_code == 200
    assert sop_only.json()["cards"] == []


def test_system_ops_24h_timeseries_and_realtime_sse(client):
    login_as(client, "admin@glenmarieproperties.com")

    async def _run_sse_check() -> dict:
        sub = event_bus.subscribe()
        _, q = sub
        try:
            res = client.post("/api/copilot/chat", json={"question": "/kpi"})
            assert res.status_code == 200
            ev = await asyncio.wait_for(q.get(), timeout=1.0)
            return ev
        finally:
            event_bus.unsubscribe(sub)

    ev = asyncio.run(_run_sse_check())
    assert ev["topic"] == "copilot_query"

    ov = client.get("/api/system-ops/overview")
    assert ov.status_code == 200, ov.text
    tel = ov.json()["telemetry_24h"]
    assert len(tel["hourly"]) == 24
    assert sum(h["total_events"] for h in tel["hourly"]) >= 1
    assert sum(h["ai_queries"] for h in tel["hourly"]) >= 1
    assert len(tel["action_breakdown_24h"]) >= 1
    assert len(tel["ai_intent_breakdown_24h"]) >= 1
