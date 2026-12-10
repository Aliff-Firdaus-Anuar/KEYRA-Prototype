"""Power BI-style multi-dimensional cross-filtering BI dataset over live SQLite ledgers."""
from __future__ import annotations

from collections import defaultdict

from services import finance_service, leasing_service, maintenance_service, portfolio_service

ARREARS_BUCKET_ORDER = ("1-30d", "31-60d", "61-90d", "90+d")


def _compute_kpis(units: list[dict], leases: list[dict], overdue: list[dict], wos: list[dict]) -> dict:
    total_units = len(units)
    occupied_units = sum(1 for u in units if u.get("occupancy_status") in ("occupied", "expiring_90d"))
    occupancy_pct = round((occupied_units / total_units) * 100.0, 1) if total_units else 0.0
    rent_roll = round(sum(float(u.get("active_rent_rm") or 0.0) for u in units), 2)
    occ_sqft = sum(float(u.get("sqft") or 0.0) for u in units if float(u.get("active_rent_rm") or 0.0) > 0)
    avg_psf = round(rent_roll / occ_sqft, 2) if occ_sqft > 0 else 0.0
    total_arrears = round(sum(float(inv.get("balance_rm") or 0.0) for inv in overdue), 2)
    deposits = round(
        sum(float(l.get("security_deposit_rm") or 0.0) + float(l.get("utility_deposit_rm") or 0.0) for l in leases),
        2,
    )
    open_wos = [w for w in wos if w.get("status") not in ("resolved", "closed")]
    sla_ok = sum(1 for w in wos if w.get("sla_state") in ("on_track", "met"))
    sla_pct = round((sla_ok / len(wos)) * 100.0, 1) if wos else 100.0
    return {
        "total_units": total_units,
        "occupied_units": occupied_units,
        "occupancy_pct": occupancy_pct,
        "monthly_rent_roll_rm": rent_roll,
        "avg_rent_per_sqft_rm": avg_psf,
        "total_arrears_rm": total_arrears,
        "total_deposits_rm": deposits,
        "open_work_orders": len(open_wos),
        "sla_compliance_pct": sla_pct,
    }


def _aggregate_by_property(
    properties: list[dict],
    all_units: list[dict],
    overdue: list[dict],
    work_orders: list[dict],
    *,
    status_filter: str | None,
    sev_filter: str | None,
) -> list[dict]:
    by_prop = {
        p["code"]: {
            "property_code": p["code"],
            "property_name": p["name"],
            "total_units": 0,
            "occupied_units": 0,
            "occupancy_pct": 0.0,
            "monthly_rent_roll_rm": 0.0,
            "arrears_rm": 0.0,
            "open_tickets": 0,
        }
        for p in properties
    }
    for u in all_units:
        if status_filter and str(u.get("occupancy_status", "")).lower() != status_filter:
            continue
        entry = by_prop.get(u.get("property_code") or "")
        if not entry:
            continue
        entry["total_units"] += 1
        if u.get("occupancy_status") in ("occupied", "expiring_90d"):
            entry["occupied_units"] += 1
        entry["monthly_rent_roll_rm"] = round(entry["monthly_rent_roll_rm"] + float(u.get("active_rent_rm") or 0.0), 2)
    for inv in overdue:
        entry = by_prop.get(inv.get("property_code") or "")
        if entry:
            entry["arrears_rm"] = round(entry["arrears_rm"] + float(inv.get("balance_rm") or 0.0), 2)
    for wo in work_orders:
        if sev_filter and str(wo.get("severity", "")).lower() != sev_filter:
            continue
        entry = by_prop.get(wo.get("property_code") or "")
        if entry and wo.get("status") not in ("resolved", "closed"):
            entry["open_tickets"] += 1
    for entry in by_prop.values():
        t = entry["total_units"]
        entry["occupancy_pct"] = round((entry["occupied_units"] / t) * 100.0, 1) if t else 0.0
    return list(by_prop.values())


def _aggregate_arrears_buckets(filtered_overdue: list[dict]) -> list[dict]:
    buckets = {b: {"bucket": b, "amount_rm": 0.0, "count": 0} for b in ARREARS_BUCKET_ORDER}
    for inv in filtered_overdue:
        b = inv.get("bucket") or "1-30d"
        if b in buckets:
            buckets[b]["amount_rm"] = round(buckets[b]["amount_rm"] + float(inv.get("balance_rm") or 0.0), 2)
            buckets[b]["count"] += 1
    return list(buckets.values())


def _aggregate_occupancy_mix(all_units: list[dict], *, prop_filter: str | None) -> list[dict]:
    occ_map: dict[str, dict] = defaultdict(lambda: {"status": "", "count": 0, "monthly_rent_rm": 0.0})
    for u in all_units:
        if prop_filter and str(u.get("property_code", "")).upper() != prop_filter:
            continue
        st = str(u.get("occupancy_status") or "vacant")
        occ_map[st]["status"] = st
        occ_map[st]["count"] += 1
        occ_map[st]["monthly_rent_rm"] = round(occ_map[st]["monthly_rent_rm"] + float(u.get("active_rent_rm") or 0.0), 2)
    return sorted(occ_map.values(), key=lambda x: x["count"], reverse=True)


def _aggregate_maintenance_by_trade(filtered_wos: list[dict]) -> list[dict]:
    trade_map: dict[str, dict] = defaultdict(lambda: {"trade": "", "count": 0, "est_cost_rm": 0.0, "emergency_count": 0})
    for w in filtered_wos:
        tr = str(w.get("trade") or "general")
        trade_map[tr]["trade"] = tr
        trade_map[tr]["count"] += 1
        trade_map[tr]["est_cost_rm"] = round(trade_map[tr]["est_cost_rm"] + float(w.get("estimated_cost_rm") or 0.0), 2)
        if w.get("severity") == "emergency":
            trade_map[tr]["emergency_count"] += 1
    return sorted(trade_map.values(), key=lambda x: x["est_cost_rm"], reverse=True)


def get_bi_dataset(
    *,
    property_code: str | None = None,
    occupancy_status: str | None = None,
    severity: str | None = None,
) -> dict:
    prop_filter = (property_code or "").strip().upper() or None
    status_filter = (occupancy_status or "").strip().lower() or None
    sev_filter = (severity or "").strip().lower() or None

    properties = portfolio_service.list_properties()
    # BI runs over live ledgers: a property whose last unit was deleted (unit_count = 0)
    # must vanish from slicers/charts, even though the empty property shell stays in the registry.
    properties = [p for p in properties if int(p.get("unit_count") or 0) > 0]
    all_units = portfolio_service.list_units()
    all_leases = leasing_service.list_leases()
    overdue = finance_service.get_arrears_aging().get("overdue_invoices", [])
    work_orders = maintenance_service.list_work_orders()

    units = [
        u for u in all_units
        if (not prop_filter or str(u.get("property_code", "")).upper() == prop_filter)
        and (not status_filter or str(u.get("occupancy_status", "")).lower() == status_filter)
    ]
    unit_ids = {u["id"] for u in units}
    leases = [l for l in all_leases if l.get("status") == "active" and l.get("unit_id") in unit_ids]
    f_overdue = [inv for inv in overdue if (not prop_filter or str(inv.get("property_code", "")).upper() == prop_filter) and inv.get("unit_id") in unit_ids]
    f_wos = [w for w in work_orders if (not prop_filter or str(w.get("property_code", "")).upper() == prop_filter) and (not sev_filter or str(w.get("severity", "")).lower() == sev_filter) and (not status_filter or w.get("unit_id") in unit_ids)]
    drilldown = sorted(units, key=lambda u: float(u.get("active_rent_rm") or u.get("base_rent_rm") or 0.0), reverse=True)[:60]

    return {
        "filters": {"property_code": prop_filter, "occupancy_status": status_filter, "severity": sev_filter},
        "kpis": _compute_kpis(units, leases, f_overdue, f_wos),
        "by_property": _aggregate_by_property(properties, all_units, overdue, work_orders, status_filter=status_filter, sev_filter=sev_filter),
        "arrears_buckets": _aggregate_arrears_buckets(f_overdue),
        "occupancy_mix": _aggregate_occupancy_mix(all_units, prop_filter=prop_filter),
        "maintenance_by_trade": _aggregate_maintenance_by_trade(f_wos),
        "unit_drilldown": [
            {
                "id": u["id"],
                "property_code": u["property_code"],
                "unit_code": u["unit_code"],
                "floor": u["floor"],
                "category": u["category"],
                "sqft": float(u["sqft"]),
                "occupancy_status": u["occupancy_status"],
                "monthly_rent_rm": float(u.get("active_rent_rm") or 0.0),
                "base_rent_rm": float(u.get("base_rent_rm") or 0.0),
                "tenant_name": u.get("tenant_company") or u.get("tenant_name") or "Vacant",
            }
            for u in drilldown
        ],
        "slicers": {
            "properties": [{"code": p["code"], "name": p["name"]} for p in properties],
            "occupancy_statuses": list(portfolio_service.UNIT_STATUSES),
            "severities": list(maintenance_service.SEVERITIES),
        },
    }
