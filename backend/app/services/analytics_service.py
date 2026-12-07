"""Power BI-style multi-dimensional cross-filtering BI dataset over live SQLite ledgers."""
from __future__ import annotations

from collections import defaultdict

from services import finance_service, leasing_service, maintenance_service, portfolio_service

ARREARS_BUCKET_ORDER = ("1-30d", "31-60d", "61-90d", "90+d")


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
    all_units = portfolio_service.list_units()
    all_leases = leasing_service.list_leases()
    arrears_data = finance_service.get_arrears_aging()
    overdue = arrears_data.get("overdue_invoices", [])
    work_orders = maintenance_service.list_work_orders()

    units = [
        u for u in all_units
        if (not prop_filter or str(u.get("property_code", "")).upper() == prop_filter)
        and (not status_filter or str(u.get("occupancy_status", "")).lower() == status_filter)
    ]
    unit_ids = {u["id"] for u in units}

    filtered_leases = [
        l for l in all_leases
        if l.get("status") == "active"
        and (not prop_filter or str(l.get("property_code", "")).upper() == prop_filter)
        and (not status_filter or l.get("unit_id") in unit_ids)
    ]

    filtered_overdue = [
        inv for inv in overdue
        if (not prop_filter or str(inv.get("property_code", "")).upper() == prop_filter)
        and (not status_filter or inv.get("unit_id") in unit_ids)
    ]

    filtered_wos = [
        wo for wo in work_orders
        if (not prop_filter or str(wo.get("property_code", "")).upper() == prop_filter)
        and (not sev_filter or str(wo.get("severity", "")).lower() == sev_filter)
        and (not status_filter or wo.get("unit_id") in unit_ids)
    ]

    total_units = len(units)
    occupied_units = sum(1 for u in units if u.get("occupancy_status") in ("occupied", "expiring_90d"))
    occupancy_pct = round((occupied_units / total_units) * 100.0, 1) if total_units else 0.0
    monthly_rent_roll_rm = round(sum(float(u.get("active_rent_rm") or 0.0) for u in units), 2)
    occupied_sqft = sum(float(u.get("sqft") or 0.0) for u in units if float(u.get("active_rent_rm") or 0.0) > 0)
    avg_rent_per_sqft = round(monthly_rent_roll_rm / occupied_sqft, 2) if occupied_sqft > 0 else 0.0
    total_arrears_rm = round(sum(float(inv.get("balance_rm") or 0.0) for inv in filtered_overdue), 2)
    total_deposits_rm = round(
        sum(float(l.get("security_deposit_rm") or 0.0) + float(l.get("utility_deposit_rm") or 0.0) for l in filtered_leases),
        2,
    )
    open_wos = [w for w in filtered_wos if w.get("status") not in ("resolved", "closed")]
    sla_ok = sum(1 for w in filtered_wos if w.get("sla_state") in ("on_track", "met"))
    sla_pct = round((sla_ok / len(filtered_wos)) * 100.0, 1) if filtered_wos else 100.0

    # Property rollup (always show all properties for clickable Power BI bar cross-filtering, respecting status/severity filters)
    by_prop_map: dict[str, dict] = {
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
        pc = u.get("property_code") or ""
        if pc not in by_prop_map:
            continue
        entry = by_prop_map[pc]
        entry["total_units"] += 1
        if u.get("occupancy_status") in ("occupied", "expiring_90d"):
            entry["occupied_units"] += 1
        entry["monthly_rent_roll_rm"] = round(entry["monthly_rent_roll_rm"] + float(u.get("active_rent_rm") or 0.0), 2)
    for inv in overdue:
        pc = inv.get("property_code") or ""
        if pc in by_prop_map:
            by_prop_map[pc]["arrears_rm"] = round(by_prop_map[pc]["arrears_rm"] + float(inv.get("balance_rm") or 0.0), 2)
    for wo in work_orders:
        if sev_filter and str(wo.get("severity", "")).lower() != sev_filter:
            continue
        pc = wo.get("property_code") or ""
        if pc in by_prop_map and wo.get("status") not in ("resolved", "closed"):
            by_prop_map[pc]["open_tickets"] += 1
    by_property = []
    for entry in by_prop_map.values():
        t = entry["total_units"]
        entry["occupancy_pct"] = round((entry["occupied_units"] / t) * 100.0, 1) if t else 0.0
        by_property.append(entry)

    # Arrears buckets
    bucket_totals: dict[str, dict] = {b: {"bucket": b, "amount_rm": 0.0, "count": 0} for b in ARREARS_BUCKET_ORDER}
    for inv in filtered_overdue:
        b = inv.get("bucket") or "1-30d"
        if b in bucket_totals:
            bucket_totals[b]["amount_rm"] = round(bucket_totals[b]["amount_rm"] + float(inv.get("balance_rm") or 0.0), 2)
            bucket_totals[b]["count"] += 1

    # Occupancy mix
    occ_map: dict[str, dict] = defaultdict(lambda: {"status": "", "count": 0, "monthly_rent_rm": 0.0})
    for u in all_units:
        if prop_filter and str(u.get("property_code", "")).upper() != prop_filter:
            continue
        st = str(u.get("occupancy_status") or "vacant")
        occ_map[st]["status"] = st
        occ_map[st]["count"] += 1
        occ_map[st]["monthly_rent_rm"] = round(occ_map[st]["monthly_rent_rm"] + float(u.get("active_rent_rm") or 0.0), 2)

    # Maintenance by trade
    trade_map: dict[str, dict] = defaultdict(lambda: {"trade": "", "count": 0, "est_cost_rm": 0.0, "emergency_count": 0})
    for w in filtered_wos:
        tr = str(w.get("trade") or "general")
        trade_map[tr]["trade"] = tr
        trade_map[tr]["count"] += 1
        trade_map[tr]["est_cost_rm"] = round(trade_map[tr]["est_cost_rm"] + float(w.get("estimated_cost_rm") or 0.0), 2)
        if w.get("severity") == "emergency":
            trade_map[tr]["emergency_count"] += 1

    unit_drilldown = sorted(units, key=lambda u: float(u.get("active_rent_rm") or u.get("base_rent_rm") or 0.0), reverse=True)[:60]

    return {
        "filters": {
            "property_code": prop_filter,
            "occupancy_status": status_filter,
            "severity": sev_filter,
        },
        "kpis": {
            "total_units": total_units,
            "occupied_units": occupied_units,
            "occupancy_pct": occupancy_pct,
            "monthly_rent_roll_rm": monthly_rent_roll_rm,
            "avg_rent_per_sqft_rm": avg_rent_per_sqft,
            "total_arrears_rm": total_arrears_rm,
            "total_deposits_rm": total_deposits_rm,
            "open_work_orders": len(open_wos),
            "sla_compliance_pct": sla_pct,
        },
        "by_property": by_property,
        "arrears_buckets": list(bucket_totals.values()),
        "occupancy_mix": sorted(occ_map.values(), key=lambda x: x["count"], reverse=True),
        "maintenance_by_trade": sorted(trade_map.values(), key=lambda x: x["est_cost_rm"], reverse=True),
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
            for u in unit_drilldown
        ],
        "slicers": {
            "properties": [{"code": p["code"], "name": p["name"]} for p in properties],
            "occupancy_statuses": list(portfolio_service.UNIT_STATUSES),
            "severities": list(maintenance_service.SEVERITIES),
        },
    }
