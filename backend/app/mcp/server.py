"""Least-privilege local Model Context Protocol (MCP) server for KEYRA V3 PropOS."""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from mcp.server.fastmcp import FastMCP  # noqa: E402

import config  # noqa: E402
from db.schema import init_db  # noqa: E402
from agents import tools  # noqa: E402
from services import leasing_service, maintenance_service, training_service  # noqa: E402
from services.rag import rag_service  # noqa: E402

mcp = FastMCP(
    "KEYRA V3 PropOS",
    instructions=(
        "Query Glenmarie Property Group's bilingual EN/BM SOP knowledge base, inspect masked Unit 360 summaries, "
        "check 90-day lease alerts, and review open maintenance SLAs. Never fabricate RM figures."
    ),
)

_bootstrapped = False


def _ensure_ready() -> None:
    global _bootstrapped
    if not _bootstrapped:
        config.ensure_storage()
        init_db()
        _bootstrapped = True


def _mcp_actor() -> dict:
    role = os.environ.get("KEYRA_MCP_ROLE", "front_desk").strip().lower()
    if role not in ("super_admin", "pmo_manager", "leasing_officer", "maintenance_tech", "finance_officer", "front_desk"):
        role = "front_desk"
    dept = "management" if role == "super_admin" else role.split("_")[0]
    return {"id": None, "email": f"mcp-{role}@local", "name": "KEYRA MCP Client", "role": role, "department": dept}


@mcp.tool()
def keyra_search_sops(question: str) -> dict:
    """Search Glenmarie SOPs in English or Bahasa Melayu within caller's RBAC tier."""
    _ensure_ready()
    return rag_service.search(question, _mcp_actor())


@mcp.tool()
def keyra_get_unit_360(unit_code: str) -> dict:
    """Fetch masked Unit 360 summary including active lease, deposits held, arrears, and open work orders."""
    _ensure_ready()
    card = tools.tool_get_unit_360(unit_code=unit_code)
    return card or {"error": f"Unit '{unit_code}' not found."}


@mcp.tool()
def keyra_list_lease_alerts() -> dict:
    """Return 90-day expiring leases, pending onboarding handovers, and 30-day deposit refunds due."""
    _ensure_ready()
    return leasing_service.get_lifecycle_alerts()


@mcp.tool()
def keyra_list_open_work_orders() -> list[dict]:
    """List open maintenance work orders with live SLA state."""
    _ensure_ready()
    return [
        w for w in maintenance_service.list_work_orders()
        if w["status"] not in ("resolved", "closed")
    ]


@mcp.tool()
def keyra_get_portfolio_kpis() -> dict:
    """Return live portfolio KPI metrics, rent roll, arrears, and property occupancy breakdown."""
    _ensure_ready()
    return tools.tool_portfolio_kpi_snapshot()


@mcp.tool()
def keyra_get_security_pulse() -> dict:
    """Return 24-hour security telemetry, backup snapshots, and RAG inventory (Super Admin / PMO only)."""
    _ensure_ready()
    pulse = tools.tool_security_ops_pulse(_mcp_actor())
    return pulse or {"error": "Forbidden: Super Admin or PMO Manager role required for security ops telemetry."}


@mcp.tool()
def keyra_get_rag_training_status() -> dict:
    """Return Offline Advanced RAG v4 status, local Ollama models, and curated training pair metrics."""
    _ensure_ready()
    return training_service.get_rag_status()


if __name__ == "__main__":
    mcp.run()
