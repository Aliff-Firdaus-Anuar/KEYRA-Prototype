"""Idempotent synthetic Glenmarie demo data seeder for local development & smoke testing."""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from db.connection import session
from db.schema import init_db
from repositories import leasing_repo, portfolio_repo, users_repo
from services import leasing_service, security
from services.rag import rag_service
import config

DEMO_PASSWORD = os.environ.get("KEYRA_DEMO_PASSWORD", "Glenmarie#2026")


def seed_phase2_if_empty() -> bool:
    with session() as con:
        if con.execute("SELECT COUNT(*) FROM vendors").fetchone()[0] > 0:
            return False
        props = con.execute("SELECT id, code FROM properties ORDER BY id ASC").fetchall()
        if not props:
            return False
        tower_id = props[0]["id"]
        prom_id = props[1]["id"] if len(props) > 1 else tower_id
        units = {r["unit_code"]: r["id"] for r in con.execute("SELECT id, unit_code FROM units").fetchall()}
        admin = con.execute("SELECT id FROM users WHERE role = 'super_admin' ORDER BY id ASC LIMIT 1").fetchone()
        maint = con.execute("SELECT id FROM users WHERE role = 'maintenance_tech' ORDER BY id ASC LIMIT 1").fetchone()
        pmo = con.execute("SELECT id FROM users WHERE role = 'pmo_manager' ORDER BY id ASC LIMIT 1").fetchone()
        actor_id = admin["id"] if admin else None
        maint_id = maint["id"] if maint else actor_id
        pmo_id = pmo["id"] if pmo else actor_id

    now = time.time()
    today = date.today()
    with session(write=True) as con:
        vendor_specs = [
            ("AquaFix 24/7 Plumbing", "plumbing", "Encik Faizal", "03-5500 1122", "dispatch@aquafix.example.com", 150.0, 96.5),
            ("VoltaCore Engineering", "electrical", "Mr. Suresh", "03-5500 3344", "ops@voltacore.example.com", 180.0, 94.0),
            ("Otis-MY Lift Service", "lift", "Kamarul Azhar", "03-5500 5566", "hotline@otismy.example.com", 350.0, 98.2),
            ("CoolBreeze HVAC Sdn Bhd", "aircond", "Jason Lim", "03-5500 7788", "service@coolbreeze.example.com", 120.0, 91.5),
            ("ShieldFire Systems", "fire_safety", "Hafizah Omar", "03-5500 9900", "alert@shieldfire.example.com", 200.0, 99.0),
        ]
        vendor_ids: list[int] = []
        for comp, trade, cp, hot, em, fee, score in vendor_specs:
            cur = con.execute(
                """
                INSERT INTO vendors(company_name, trade, contact_person, hotline_24h, email, callout_fee_rm, sla_score_pct, is_approved, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (comp, trade, cp, hot, em, fee, score, now),
            )
            vendor_ids.append(int(cur.lastrowid))

        pm_specs = [
            (tower_id, "Monthly Fire Alarm & Sprinkler Check", "fire_safety", vendor_ids[4], "monthly",
             ["Test smoke detectors on all floors", "Verify sprinkler pressure gauge", "Log fire panel test in PMO register"],
             (today + timedelta(days=5)).isoformat()),
            (tower_id, "Quarterly 500kVA Standby Generator Auto-Start Test", "electrical", vendor_ids[1], "quarterly",
             ["Verify 15s auto-start transfer switch", "Check diesel reserve & battery voltage", "Run 30-minute load test"],
             (today + timedelta(days=14)).isoformat()),
            (prom_id, "Monthly Passenger Lift Servicing", "lift", vendor_ids[2], "monthly",
             ["Inspect door interlocks & emergency intercom", "Test leveling accuracy", "Verify motor room temperature"],
             (today + timedelta(days=2)).isoformat()),
        ]
        for pid, title, cat, vid, freq, cl, due in pm_specs:
            con.execute(
                """
                INSERT INTO pm_schedules(property_id, title, category, vendor_id, frequency, checklist_json, next_due_at, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (pid, title, cat, vid, freq, json.dumps(cl), due, now),
            )

        wo_specs = [
            ("WO-2026-0001", tower_id, units.get("A-12-03"), vendor_ids[0], "plumbing", "emergency", "landlord",
             "Main riser water pipe leak at ceiling void", "Tenant reported active ceiling drip near pantry.",
             4, now + 3.2 * 3600, None, None, 420.0, 0, "in_progress", maint_id),
            ("WO-2026-0002", tower_id, units.get("A-08-01"), vendor_ids[3], "aircond", "urgent", "tenant",
             "FCU aircond warm air & thermostat fault", "Server room split unit blowing ambient air.",
             24, now + 18 * 3600, None, None, 280.0, 0, "open", maint_id),
            ("WO-2026-0003", tower_id, None, vendor_ids[2], "lift", "urgent", "common_area",
             "Passenger Lift 2 door sensor replacement", "Quoted RM1,450 for infrared safety curtain kit.",
             24, now + 20 * 3600, None, None, 1450.0, 1, "awaiting_approval", pmo_id),
            ("WO-2026-0004", prom_id, units.get("G-01"), vendor_ids[1], "electrical", "normal", "common_area",
             "Replace corridor LED downlights outside G-01", "3 downlights flickering near entrance.",
             72, now + 48 * 3600, now - 3600, now - 1200, 180.0, 0, "resolved", maint_id),
        ]
        for tno, pid, uid, vid, cat, sev, resp, title, desc, shrs, sdue, r_at, res_at, est, req_app, st, ass in wo_specs:
            cur = con.execute(
                """
                INSERT INTO work_orders(
                    ticket_no, property_id, unit_id, vendor_id, category, severity, responsibility,
                    title, description, sla_hours, sla_due_at, responded_at, resolved_at,
                    estimated_cost_rm, actual_cost_rm, requires_approval, status, assigned_to,
                    created_by, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0.0, ?, ?, ?, ?, ?, ?)
                """,
                (tno, pid, uid, vid, cat, sev, resp, title, desc, shrs, sdue, r_at, res_at, est, req_app, st, ass, actor_id, now, now),
            )
            con.execute(
                "INSERT INTO work_order_comments(work_order_id, author_id, author_name, kind, body, created_at) VALUES (?, ?, ?, 'comment', ?, ?)",
                (int(cur.lastrowid), actor_id, "System", f"Ticket {tno} logged ({sev} SLA: {shrs}h).", now),
            )

        # Renovation permits
        if "G-05" in units:
            con.execute(
                """
                INSERT INTO renovation_permits(
                    permit_no, unit_id, contractor_name, contractor_ic_masked, contractor_ic_enc,
                    scope_summary, hacking_hours, start_date, end_date, deposit_rm, admin_fee_rm,
                    penalty_rm, violation_count, step_status, notes, created_by, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 3000.0, 200.0, 0.0, 0, 'in_progress', ?, ?, ?, ?)
                """,
                (
                    "RENO-2026-001", units["G-05"], "Bina Karya Interior Sdn Bhd",
                    security.mask_nric("820512105511"), security.encrypt_pii("820512105511"),
                    "F&B kitchen exhaust ducting & partition fit-out", "09:00-17:00 Mon-Fri",
                    (today - timedelta(days=5)).isoformat(), (today + timedelta(days=25)).isoformat(),
                    "Deposit RM3,000 + Admin Fee RM200 verified", actor_id, now, now,
                ),
            )
        if "A-11-03" in units:
            con.execute(
                """
                INSERT INTO renovation_permits(
                    permit_no, unit_id, contractor_name, contractor_ic_masked, contractor_ic_enc,
                    scope_summary, hacking_hours, start_date, end_date, deposit_rm, admin_fee_rm,
                    penalty_rm, violation_count, step_status, notes, created_by, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 3000.0, 200.0, 0.0, 0, 'submitted', ?, ?, ?, ?)
                """,
                (
                    "RENO-2026-002", units["A-11-03"], "Moderna Office Fitout",
                    security.mask_nric("790808145123"), security.encrypt_pii("790808145123"),
                    "Glass meeting room partitioning & carpet", "09:00-17:00 Mon-Fri",
                    (today + timedelta(days=3)).isoformat(), (today + timedelta(days=17)).isoformat(),
                    "Awaiting PMO document verification", actor_id, now, now,
                ),
            )

        # Facilities & bookings
        fac_specs = [
            (tower_id, "Function Hall", "function_hall", 250.0, 500.0, 120),
            (tower_id, "Meeting Pod A", "meeting_pod", 80.0, 0.0, 12),
            (tower_id, "Loading Bay", "loading_bay", 50.0, 200.0, 4),
            (prom_id, "Gym / Pool Deck", "gym_pool", 0.0, 0.0, 40),
            (prom_id, "BBQ Pavilion", "bbq_pavilion", 120.0, 200.0, 30),
        ]
        fac_ids: list[int] = []
        for pid, name, ftype, rate, dep, cap in fac_specs:
            cur = con.execute(
                """
                INSERT INTO facilities(property_id, name, facility_type, hourly_rate_rm, deposit_rm, max_capacity, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (pid, name, ftype, rate, dep, cap, now),
            )
            fac_ids.append(int(cur.lastrowid))

        tomorrow = today + timedelta(days=1)
        b1_s = datetime.combine(tomorrow, datetime.strptime("10:00", "%H:%M").time()).isoformat(timespec="minutes")
        b1_e = datetime.combine(tomorrow, datetime.strptime("13:00", "%H:%M").time()).isoformat(timespec="minutes")
        b2_s = datetime.combine(tomorrow, datetime.strptime("14:00", "%H:%M").time()).isoformat(timespec="minutes")
        b2_e = datetime.combine(tomorrow, datetime.strptime("16:00", "%H:%M").time()).isoformat(timespec="minutes")
        con.execute(
            """
            INSERT INTO facility_bookings(booking_no, facility_id, unit_id, booked_by_name, start_at, end_at, visitor_pass_count, fee_rm, deposit_rm, status, notes, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 25, 750.0, 500.0, 'confirmed', 'Townhall briefing', ?, ?)
            """,
            ("BK-2026-0001", fac_ids[0], units.get("A-08-01"), "Kestrel Logistics", b1_s, b1_e, actor_id, now),
        )
        con.execute(
            """
            INSERT INTO facility_bookings(booking_no, facility_id, unit_id, booked_by_name, start_at, end_at, visitor_pass_count, fee_rm, deposit_rm, status, notes, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 4, 160.0, 0.0, 'confirmed', 'Client signing', ?, ?)
            """,
            ("BK-2026-0002", fac_ids[1], units.get("A-10-01"), "Apex Fintech Asia", b2_s, b2_e, actor_id, now),
        )

        # Parking & Access passes
        pass_specs = [
            (tower_id, units.get("A-08-01"), "season_reserved", "Ahmad Razif", "WXY 8812", "PASS-R001", 220.0, 0.0, 0.0),
            (tower_id, units.get("A-10-01"), "season_floating", "Apex Staff Pool", "VBA 4410", "PASS-F014", 120.0, 0.0, 0.0),
            (prom_id, units.get("G-01"), "rfid_tag", "Jason Khoo", "JKL 9021", "RFID-7712", 0.0, 60.0, 0.0),
            (tower_id, units.get("A-08-01"), "ev_log", "Ahmad Razif (EV Bay 2)", "WXY 8812", "EV-11KW-02", 0.0, 30.0, 25.0),
        ]
        for pid, uid, ptype, hname, plate, uid_str, mfee, ofee, kwh in pass_specs:
            con.execute(
                """
                INSERT INTO parking_access_passes(
                    property_id, unit_id, pass_type, holder_name, vehicle_plate, card_uid,
                    monthly_fee_rm, one_time_fee_rm, kwh_used, status, issued_at, penalty_rm, notes, created_by
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, 0.0, '', ?)
                """,
                (pid, uid, ptype, hname, plate, uid_str, mfee, ofee, kwh, now, actor_id),
            )
    return True


def seed_phase3_if_empty() -> bool:
    with session() as con:
        if con.execute("SELECT COUNT(*) FROM approval_rules").fetchone()[0] > 0:
            return False
        leases = con.execute(
            """
            SELECT l.id, l.lease_no, l.unit_id, l.monthly_rent_rm, l.service_charge_rm,
                   l.security_deposit_rm, l.utility_deposit_rm, l.status, u.property_id
            FROM leases l JOIN units u ON u.id = l.unit_id
            ORDER BY l.id ASC
            """
        ).fetchall()
        if not leases:
            return False
        admin = con.execute("SELECT id FROM users WHERE role = 'super_admin' ORDER BY id ASC LIMIT 1").fetchone()
        fin = con.execute("SELECT id FROM users WHERE role = 'finance_officer' ORDER BY id ASC LIMIT 1").fetchone()
        pmo = con.execute("SELECT id FROM users WHERE role = 'pmo_manager' ORDER BY id ASC LIMIT 1").fetchone()
        wo = con.execute("SELECT id, ticket_no FROM work_orders WHERE status = 'awaiting_approval' ORDER BY id ASC LIMIT 1").fetchone()
        admin_id = admin["id"] if admin else None
        fin_id = fin["id"] if fin else admin_id
        pmo_id = pmo["id"] if pmo else admin_id

    now = time.time()
    today = date.today()
    with session(write=True) as con:
        rules = [
            ("vendor_spend_over_500", "vendor_spend", 500.0, "pmo_manager", 0, "Vendor quotes > RM500 require PMO approval (> RM2,000 requires Super Admin step-up)."),
            ("deposit_refund_any", "deposit_refund", 0.0, "finance_officer", 1, "Any security/utility/renovation deposit refund requires Finance/Admin step-up confirmation."),
            ("deposit_deduction_any", "deposit_deduction", 0.0, "finance_officer", 1, "Any deposit deduction requires Finance/Admin step-up confirmation."),
            ("fee_waiver_any", "fee_waiver", 0.0, "finance_officer", 1, "Any fee or late-interest waiver requires Finance/Admin step-up confirmation."),
            ("lease_termination_any", "lease_termination", 0.0, "pmo_manager", 0, "Early lease termination requires PMO Manager or Super Admin approval."),
            ("sublet_request_any", "sublet_request", 0.0, "pmo_manager", 0, "Subletting requests require written PMO Manager or Super Admin approval."),
        ]
        con.executemany(
            """
            INSERT OR IGNORE INTO approval_rules(rule_key, action_type, threshold_rm, required_role, requires_stepup_auth, is_active, description)
            VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            rules,
        )

        # 6 invoices across Paid, Partial, 31-60d, 61-90d, 90+d buckets
        l0, l1, l2, l3 = leases[0], leases[min(1, len(leases) - 1)], leases[min(2, len(leases) - 1)], leases[min(3, len(leases) - 1)]
        inv_specs = [
            ("INV-2026-0001", l0["property_id"], l0["unit_id"], l0["id"], "rent", today.strftime("%Y-%m"),
             (today - timedelta(days=5)).isoformat(), float(l0["monthly_rent_rm"]), 0.0, 0.0, float(l0["monthly_rent_rm"]), float(l0["monthly_rent_rm"]), "paid", "Monthly rent settled"),
            ("INV-2026-0002", l2["property_id"], l2["unit_id"], l2["id"], "rent", today.strftime("%Y-%m"),
             (today - timedelta(days=12)).isoformat(), float(l2["monthly_rent_rm"]), 0.0, 0.0, float(l2["monthly_rent_rm"]), 5000.0, "partial", "Part payment received via FPX"),
            ("INV-2026-0003", l1["property_id"], l1["unit_id"], l1["id"], "rent", (today - timedelta(days=35)).strftime("%Y-%m"),
             (today - timedelta(days=35)).isoformat(), float(l1["monthly_rent_rm"]), 83.25, 0.0, round(float(l1["monthly_rent_rm"]) + 83.25, 2), 0.0, "unpaid", "35 days overdue"),
            ("INV-2026-0004", l3["property_id"], l3["unit_id"], l3["id"], "service_charge", (today - timedelta(days=72)).strftime("%Y-%m"),
             (today - timedelta(days=72)).isoformat(), float(l3["service_charge_rm"] or 825.0), 185.0, 0.0, round(float(l3["service_charge_rm"] or 825.0) + 185.0, 2), 0.0, "unpaid", "61-90d arrears bucket"),
            ("INV-2026-0005", l2["property_id"], l2["unit_id"], l2["id"], "utility", (today - timedelta(days=105)).strftime("%Y-%m"),
             (today - timedelta(days=105)).isoformat(), 1240.0, 62.0, 0.0, 1302.0, 0.0, "unpaid", "90+ days overdue utility billing"),
            ("INV-2026-0006", l0["property_id"], l0["unit_id"], l0["id"], "service_charge", today.strftime("%Y-%m"),
             (today + timedelta(days=10)).isoformat(), float(l0["service_charge_rm"] or 1080.0), 0.0, 0.0, float(l0["service_charge_rm"] or 1080.0), 0.0, "unpaid", "Current billing cycle"),
        ]
        inv_ids: list[int] = []
        for ino, pid, uid, lid, ctype, bp, due, sub, lat, waiv, tot, paid, st, notes in inv_specs:
            cur = con.execute(
                """
                INSERT INTO invoices(
                    invoice_no, property_id, unit_id, lease_id, charge_type, billing_period,
                    due_date, subtotal_rm, late_interest_rm, waived_rm, total_rm, paid_rm,
                    status, notes, created_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (ino, pid, uid, lid, ctype, bp, due, sub, lat, waiv, tot, paid, st, notes, fin_id, now),
            )
            inv_ids.append(int(cur.lastrowid))

        con.execute(
            """
            INSERT INTO payments(receipt_no, invoice_id, amount_rm, method, reference_no, idempotency_key, paid_at, recorded_by, created_at)
            VALUES ('RCP-2026-0001', ?, ?, 'bank_transfer', 'MBB-994120', 'seed-pmt-1', ?, ?, ?)
            """,
            (inv_ids[0], float(l0["monthly_rent_rm"]), (today - timedelta(days=6)).isoformat(), fin_id, now),
        )
        con.execute(
            """
            INSERT INTO payments(receipt_no, invoice_id, amount_rm, method, reference_no, idempotency_key, paid_at, recorded_by, created_at)
            VALUES ('RCP-2026-0002', ?, 5000.0, 'fpx', 'FPX-771002', 'seed-pmt-2', ?, ?, ?)
            """,
            (inv_ids[1], (today - timedelta(days=2)).isoformat(), fin_id, now),
        )

        # 3 pending HITL approval requests
        if wo:
            con.execute(
                """
                INSERT INTO approval_requests(
                    rule_key, action_type, resource_type, resource_id, title, payload_json,
                    amount_rm, requested_by, requested_by_ai, status, created_at
                ) VALUES ('vendor_spend_over_500', 'vendor_spend', 'work_order', ?, ?, '{"note":"Lift safety sensor quote"}', 1450.0, ?, 0, 'pending', ?)
                """,
                (wo["id"], f"Approve Vendor Quote {wo['ticket_no']} (RM 1,450.00)", pmo_id, now),
            )
        refund_amt = round(float(l1["security_deposit_rm"]) + float(l1["utility_deposit_rm"]), 2)
        con.execute(
            """
            INSERT INTO approval_requests(
                rule_key, action_type, resource_type, resource_id, title, payload_json,
                amount_rm, requested_by, requested_by_ai, status, created_at
            ) VALUES ('deposit_refund_any', 'deposit_refund', 'lease', ?, ?, ?, ?, ?, 1, 'pending', ?)
            """,
            (
                l1["id"],
                f"Deposit Refund Release {l1['lease_no']}",
                json.dumps({"deposit_type": "security", "description": "Approved move-out deposit refund"}),
                float(l1["security_deposit_rm"]) if refund_amt > 0 else 1000.0,
                fin_id,
                now,
            ),
        )
        con.execute(
            """
            INSERT INTO approval_requests(
                rule_key, action_type, resource_type, resource_id, title, payload_json,
                amount_rm, requested_by, requested_by_ai, status, created_at
            ) VALUES ('fee_waiver_any', 'fee_waiver', 'invoice', ?, ?, '{"reason":"Goodwill waiver on late interest"}', 185.0, ?, 0, 'pending', ?)
            """,
            (inv_ids[3], "Waive Late Interest INV-2026-0004 (RM 185.00)", pmo_id, now),
        )
    return True


def seed_phase4_if_empty() -> bool:
    with session() as con:
        if con.execute("SELECT COUNT(*) FROM documents").fetchone()[0] > 0:
            return False
        admin = con.execute("SELECT id, email, role, department FROM users WHERE role = 'super_admin' ORDER BY id ASC LIMIT 1").fetchone()
        actor = dict(admin) if admin else {"id": None, "email": "system", "role": "super_admin", "department": "management"}

    docs = [
        (
            "Glenmarie_Tenancy_FAQ_SOP.md",
            "general",
            "leasing",
            """# Glenmarie Properties — Tenancy FAQ & Lease SOP

Security Deposit & Utility Deposit
Standard tenancy requires 2 months rental as security deposit and 0.5 month rental as utility deposit upon lease execution.

Termination Notice & 30-Day Deposit Refund
1. Tenants must submit 2 months (60 days) written termination notice prior to intended move-out date.
2. Joint move-out inspection is conducted before key handover.
3. Security and utility deposits are refunded within 30 days after move-out, following inspection and deduction of any damage or unpaid arrears.

Renewal & Subletting
Submit lease renewal requests at least 3 months (90 days) before expiry. No subletting is permitted without prior written approval from Glenmarie Properties PMO.""",
        ),
        (
            "Glenmarie_Maintenance_SLA_SOP.md",
            "general",
            "maintenance",
            """# Glenmarie Properties — Maintenance & SLA SOP

Response Tiers & Hotline
1. Emergency (4 hours SLA): Water pipe leaks, power trips, lift entrapment, or fire alarms. Call 24-hour emergency hotline 03-5500 0001.
2. Urgent (24 hours SLA): No water supply or air-conditioning (HVAC) faults.
3. Normal (3 working days SLA): Corridor lighting or minor repairs (excludes weekends).

Landlord vs Tenant Responsibility
Common areas, main building risers, lifts, and structural walls are Glenmarie Properties (Landlord) responsibility. Tenant-caused internal damage and split-unit servicing inside leased premises are the Tenant's responsibility.""",
        ),
        (
            "Glenmarie_Renovation_FitOut_Guidelines.md",
            "general",
            "pmo",
            """# Glenmarie Properties — Renovation & Fit-Out Guidelines

Deposits, Fees & Permitted Working Hours
Renovation requires a RM 3,000.00 refundable renovation deposit and a RM 200.00 non-refundable admin fee, refunded within 21 working days after final joint inspection. Permitted hacking hours are 09:00-17:00 Monday to Friday and Saturday 09:00-13:00 (noisy hacking/drilling restricted to Mon-Fri 10:00-16:00 with 48h prior written permit; no Sundays/Public Holidays). Unpermitted structural hacking or debris violations incur an immediate Stop-Work Order and a RM 500.00 penalty per incident.

6-Step Fit-Out Approval Procedure
1. Submitted: Submit completed Renovation Application Form and layout plans 14 days before work.
2. Docs Verified: Front desk/PMO verifies contractor worker register and public liability insurance.
3. Deposit Paid: RM 3,000.00 refundable deposit and RM 200.00 admin fee cleared.
4. Approved: PMO Manager issues signed renovation permit displayed on the unit door.
5. In Progress: Dispose debris daily via service lift in canvas bags; never block or paint fire sprinklers.
6. Completed: Final joint inspection cleared within 21 working days for deposit refund.""",
        ),
        (
            "Glenmarie_Emergency_And_Fire_Evacuation_Guide.md",
            "general",
            "maintenance",
            """# Glenmarie Properties — Emergency & Fire Evacuation Guide (Panduan Kecemasan)

Fire Assembly Points (Tempat Berkumpul Kecemasan)
Evacuate immediately via the nearest pressurized fire staircase on continuous fire alarm siren. Do not use lifts during a fire alarm. Assembly Point A (Tower A Occupants): North Open Lawn next to Main Flagpole. Assembly Point B (Tower B & Retail Occupants): Visitor Open Carpark Zone C.

Lift Entrapment Procedure (SOP Terperangkap Dalam Lif)
1. Press and hold the yellow Emergency Intercom Button for 3 seconds to contact 24-hour Security Control.
2. State lift number (e.g. PL-2) and passenger count; never force lift doors open.
3. Security contacts Apex Vertical Engineering (03-0000 1101) — certified technician arrives within 30 minutes.
4. Guard updates trapped passengers every 5 minutes from the landing floor.
5. Isolate the lift until signed safety certification is issued.

Standby Generator & Water Reserve
If TNB grid fails, the 500kVA standby diesel generator starts automatically within 15 seconds. Rooftop domestic water tanks hold 48 hours of reserve water storage; PMO issues bilingual notice 72 hours before Air Selangor maintenance.""",
        ),
        (
            "Glenmarie_Facility_Booking_Visitor_Security_SOP.md",
            "general",
            "front_desk",
            """# Glenmarie Properties — Facility Booking & Visitor Security SOP

Visitor & Contractor Access Control
1. Pre-register visitor vehicle numbers through the PMO desk or tenant portal.
2. Present identification at Main Guardhouse to verify host unit before entering lift lobbies.
3. Wear colour-coded Visitor Pass visibly at chest level; overnight visitor parking requires a Temporary Overnight Pass before 23:00.
4. Host tenant escorts commercial contractors from the loading bay and returns the pass on exit.

Facility Booking Rules & Tariffs
Tenants in good standing must book common facilities at least 5 working days in advance; cancellation within 48 hours forfeits 50% of the booking fee. Multipurpose Function Hall: RM 250.00 per 4-hour block (RM 500.00 deposit, 80 pax, 08:00-22:00). Executive Meeting Pod A: RM 40.00/hour (RM 100.00 deposit, 12 pax). Loading Bay Hoist: Free max 2 hours (RM 200.00 deposit, 09:00-17:00). Sky Gymnasium & Pool: Included in service charge (35 pax, 06:30-22:00). BBQ Pavilion: RM 120.00/session (RM 200.00 deposit, 25 pax).""",
        ),
        (
            "Glenmarie_Vendor_Directory_And_PM_Schedule.md",
            "general",
            "maintenance",
            """# Glenmarie Properties — Approved Vendor Panel & Preventive Maintenance Schedule

Emergency Vendor Panel & Callout Rates
1. Lift & Escalator: Apex Vertical Engineering (Ir. Razak, 03-0000 1101) — 30 minutes entrapment / 2 hours SLA, RM 180 callout.
2. Chiller & HVAC: CoolAir Mechanical Sdn Bhd (Mr. Tan, 03-0000 1102) — 4 hours SLA, RM 150 callout.
3. Plumbing & Cold Water: HydroFix Services (En. Syafiq, 03-0000 1103) — 2 hours burst pipe SLA, RM 120 callout.
4. Fire Alarm & Sprinkler: SafeGuard Fire Systems (Ms. Kavitha, 03-0000 1104) — 2 hours SLA, RM 200 inspection.
5. Pest Control & Fogging: EcoShield Pest Management (En. Hakim, 03-0000 1105) — 48 hours SLA, RM 350 monthly contract.
6. Autogate & Barrier LPR: GateMaster Access (Mr. Lim, 03-0000 1106) — 3 hours SLA, RM 160 callout.

Preventive Maintenance Schedule
Main Fire Alarm Panel (Tower A Lobby): Monthly BOMBA link & battery check. Passenger Lifts PL-1 to PL-4: Monthly ARD battery & door sensor check. Roof Domestic Water Tank: Quarterly ball valve & chlorine test. Standby Genset 500kVA (GenSet Room G-02): Weekly 15-minute test & >75% diesel level. Perimeter Fogging: Monthly after 18:30 with 24h tenant notice.""",
        ),
        (
            "Glenmarie_Parking_Facility_Policy.md",
            "general",
            "front_desk",
            """# Glenmarie Properties — Parking, Access Cards & Facility Policy

Season Parking & Access Card Tariffs
Season parking rates are RM 220.00/month (Reserved), RM 120.00/month (Floating), and RM 80.00/month (Motorcycle). RFID tags cost RM 60.00 one-time and access cards cost RM 50.00. EV 11kW charging bays are billed at RM 1.20/kWh. Lost access card or ticket replacement incurs a RM 30.00 penalty.

Facility Booking Rates
Function Hall: RM 250.00/hour (RM 500.00 deposit). Meeting Pod A: RM 80.00/hour. Loading Bay: RM 50.00/hour (RM 200.00 deposit). BBQ Pavilion: RM 120.00/hour (RM 200.00 deposit).""",
        ),
        (
            "Glenmarie_Board_Fee_Waiver_Directive_CONFIDENTIAL.md",
            "admin_confidential",
            "management",
            """# CONFIDENTIAL — Board Directive on Executive Fee Waivers & Reserves

Waiver Authority & Cash Reserve Target
Any goodwill fee or late-interest waiver exceeding RM 5,000.00 requires Managing Director board-minute approval. Management must maintain an internal cash reserve buffer equal to 15% of gross monthly rent roll.""",
        ),
    ]
    for fname, tier, dept, body in docs:
        rag_service.ingest_text_document(
            filename=fname,
            text=body,
            access_tier=tier,
            department=dept,
            doc_type="sop",
            actor=actor,
        )
    return True


def seed_sample_data_vault_if_missing() -> bool:
    """Ingest canonical Glenmarie dummy SOPs (.docx, .xlsx, .pdf, .md) into Markdown Vault idempotently."""
    sample_dir = Path(__file__).resolve().parents[3] / "sample_data"
    if not sample_dir.is_dir():
        return False
    specs = (
        ("Glenmarie_Facility_Booking_And_Security_SOP_DUMMY.docx", "pmo", "general", "sample_template"),
        ("Glenmarie_Contractor_And_Vendor_Directory_DUMMY.xlsx", "maintenance", "general", "sample_template"),
        ("Glenmarie_Renovation_FitOut_Guidelines_DUMMY.pdf", "project", "general", "sample_template"),
        ("Glenmarie_Emergency_And_Fire_Evacuation_Guide_DUMMY.md", "general", "general", "sample_template"),
    )
    with session() as con:
        existing = {r["filename"] for r in con.execute("SELECT filename FROM documents WHERE status = 'indexed'").fetchall()}
        admin = con.execute("SELECT id, email, role, department FROM users WHERE role = 'super_admin' ORDER BY id ASC LIMIT 1").fetchone()
    actor = dict(admin) if admin else {"id": None, "email": "system@glenmarieproperties.com", "role": "super_admin", "department": "management"}

    added = False
    for fname, dept, tier, dtype in specs:
        fpath = sample_dir / fname
        if fname in existing or not fpath.is_file():
            continue
        rag_service.ingest_document_bytes(
            filename=fname,
            content=fpath.read_bytes(),
            access_tier=tier,
            department=dept,
            property_id=None,
            doc_type=dtype,
            actor=actor,
        )
        added = True
    return added


def seed_if_empty() -> bool:
    init_db()
    with session() as con:
        count = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if count > 0:
            p2 = seed_phase2_if_empty()
            p3 = seed_phase3_if_empty()
            p4 = seed_phase4_if_empty()
            sd = seed_sample_data_vault_if_missing()
            return p2 or p3 or p4 or sd

    pw_hash = security.hash_password(DEMO_PASSWORD)
    today = date.today()

    with session(write=True) as con:
        # 1. Six active role accounts + 1 pending access request
        admin_id = users_repo.create_user(
            con,
            email="admin@glenmarieproperties.com",
            name="Aliff Firdaus (Director)",
            password_hash=pw_hash,
            role="super_admin",
            department="management",
            status="active",
            job_title="Managing Director",
        )
        users_repo.create_user(
            con,
            email="pmo@glenmarieproperties.com",
            name="Nurul Huda (PMO)",
            password_hash=pw_hash,
            role="pmo_manager",
            department="pmo",
            status="active",
            job_title="Property Management Manager",
            approved_by=admin_id,
        )
        leasing_id = users_repo.create_user(
            con,
            email="leasing@glenmarieproperties.com",
            name="Daniel Tan (Leasing)",
            password_hash=pw_hash,
            role="leasing_officer",
            department="leasing",
            status="active",
            job_title="Senior Leasing Executive",
            approved_by=admin_id,
        )
        users_repo.create_user(
            con,
            email="maint@glenmarieproperties.com",
            name="Hafizuddin (Tech)",
            password_hash=pw_hash,
            role="maintenance_tech",
            department="maintenance",
            status="active",
            job_title="Facilities Technician",
            approved_by=admin_id,
        )
        users_repo.create_user(
            con,
            email="finance@glenmarieproperties.com",
            name="Siti Aishah (Finance)",
            password_hash=pw_hash,
            role="finance_officer",
            department="finance",
            status="active",
            job_title="Property Accountant",
            approved_by=admin_id,
        )
        users_repo.create_user(
            con,
            email="desk@glenmarieproperties.com",
            name="Mei Ling (Front Desk)",
            password_hash=pw_hash,
            role="front_desk",
            department="front_desk",
            status="active",
            job_title="Concierge & Operations",
            approved_by=admin_id,
        )
        users_repo.create_user(
            con,
            email="newstaff@glenmarieproperties.com",
            name="Amirul Hakim (New Joiner)",
            password_hash=pw_hash,
            role="front_desk",
            department="front_desk",
            status="pending",
            job_title="Junior Executive",
        )

        # 2. Two Glenmarie properties
        tower_id = portfolio_repo.create_property(
            con,
            code="GPG-TOWER-A",
            name="Glenmarie Corporate Tower",
            property_type="commercial",
            address="No. 8, Jalan Kerjaya, Seksyen U1",
            city="Shah Alam",
            total_floors=14,
            management_fee_rate=0.45,
        )
        prom_id = portfolio_repo.create_property(
            con,
            code="GPG-PROM-1",
            name="Glenmarie Promenade Retail",
            property_type="retail",
            address="No. 12, Persiaran Kerjaya, Seksyen U1",
            city="Shah Alam",
            total_floors=3,
            management_fee_rate=0.55,
        )

        # 3. Four synthetic owners (masked + encrypted PII)
        owners = [
            portfolio_repo.create_owner(
                con,
                full_name="Glenmarie Holdings Sdn Bhd",
                entity_type="corporate",
                id_number_masked=security.mask_id("201501012345", "corporate"),
                id_number_enc=security.encrypt_pii("201501012345"),
                email="assets@glenmarieproperties.com",
                phone="03-5569 1000",
                bank_name="Maybank",
                bank_account_masked=security.mask_bank("512345678901"),
                bank_account_enc=security.encrypt_pii("512345678901"),
            ),
            portfolio_repo.create_owner(
                con,
                full_name="Dato' Azman Shah",
                entity_type="individual",
                id_number_masked=security.mask_id("720415105431", "individual"),
                id_number_enc=security.encrypt_pii("720415105431"),
                email="azman.owner@example.com",
                phone="012-300 4411",
                bank_name="CIMB Bank",
                bank_account_masked=security.mask_bank("8001234567"),
                bank_account_enc=security.encrypt_pii("8001234567"),
            ),
            portfolio_repo.create_owner(
                con,
                full_name="Lim Wei Chong",
                entity_type="individual",
                id_number_masked=security.mask_id("810920145129", "individual"),
                id_number_enc=security.encrypt_pii("810920145129"),
                email="wc.lim@example.com",
                phone="016-221 9980",
                bank_name="Public Bank",
                bank_account_masked=security.mask_bank("3190088123"),
                bank_account_enc=security.encrypt_pii("3190088123"),
            ),
        ]

        # 4. Ten units across both properties
        unit_specs = [
            (tower_id, owners[0], "A-08-01", "8", "North", "office", 2400, 7200, 1080, "occupied"),
            (tower_id, owners[0], "A-08-02", "8", "South", "office", 1850, 5550, 832.5, "expiring_90d"),
            (tower_id, owners[1], "A-10-01", "10", "North", "office", 3200, 9600, 1440, "occupied"),
            (tower_id, owners[1], "A-11-03", "11", "East", "office", 1600, 4800, 720, "vacant"),
            (tower_id, owners[2], "A-12-03", "12", "West", "office", 2100, 6300, 945, "maintenance"),
            (prom_id, owners[0], "G-01", "G", "Main", "retail", 1500, 6800, 825, "occupied"),
            (prom_id, owners[0], "G-02", "G", "Main", "retail", 1200, 5400, 660, "expiring_90d"),
            (prom_id, owners[2], "G-05", "G", "Courtyard", "fnb", 1800, 8100, 990, "renovation"),
            (prom_id, owners[0], "L1-04", "1", "Atrium", "retail", 950, 3800, 522.5, "occupied"),
            (prom_id, owners[1], "L1-09", "1", "East", "office", 1100, 4200, 605, "vacant"),
        ]
        unit_ids = [
            portfolio_repo.create_unit(
                con,
                property_id=p,
                owner_id=o,
                unit_code=code,
                floor=fl,
                zone=zn,
                category=cat,
                sqft=sqft,
                base_rent_rm=rent,
                service_charge_rm=sc,
                occupancy_status=st,
                notes="",
            )
            for p, o, code, fl, zn, cat, sqft, rent, sc, st in unit_specs
        ]

        # 5. Seven tenants
        tenant_specs = [
            ("Ahmad Razif", "Kestrel Logistics Sdn Bhd", "corporate", "201801009911", "ops@kestrel.example.com", "03-5511 2200"),
            ("Farah Nadia", "Nadia & Partners Legal", "corporate", "202001004422", "farah@nadiapartners.example.com", "012-774 3310"),
            ("Apex Fintech Asia Sdn Bhd", "Apex Fintech Asia Sdn Bhd", "corporate", "201901007733", "admin@apexfintech.example.com", "03-7788 1199"),
            ("Jason Khoo", "Kopi & Craft Roasters", "individual", "880312105517", "jason@kopicraft.example.com", "017-445 6601"),
            ("Syarikat Farmasi Harmoni", "Farmasi Harmoni Sdn Bhd", "corporate", "201601003388", "hq@harmoni.example.com", "03-5520 8899"),
            ("Priya Nair", "Zenith Physio Studio", "individual", "900718145218", "priya@zenithphysio.example.com", "019-332 7704"),
        ]
        tenant_ids = [
            leasing_repo.create_tenant(
                con,
                full_name=fn,
                company_name=comp,
                tenant_type=tt,
                id_number_masked=security.mask_id(raw_id, tt),
                id_number_enc=security.encrypt_pii(raw_id),
                email=em,
                phone=ph,
                emergency_contact="PMO Emergency Desk",
                pdpa_consent_at=1700000000.0,
            )
            for fn, comp, tt, raw_id, em, ph in tenant_specs
        ]

        # 6. Six leases (mix of healthy, expiring <=90d, notice_given with 30d refund countdown)
        lease_specs = [
            ("LSE-TA-A0801", unit_ids[0], tenant_ids[0], today - timedelta(days=200), today + timedelta(days=530), 7200.0, 1080.0, "active", 6),
            ("LSE-TA-A0802", unit_ids[1], tenant_ids[1], today - timedelta(days=680), today + timedelta(days=48), 5550.0, 832.5, "notice_given", 6),
            ("LSE-TA-A1001", unit_ids[2], tenant_ids[2], today - timedelta(days=20), today + timedelta(days=710), 9600.0, 1440.0, "active", 3),
            ("LSE-PR-G01", unit_ids[5], tenant_ids[3], today - timedelta(days=300), today + timedelta(days=430), 6800.0, 825.0, "active", 6),
            ("LSE-PR-G02", unit_ids[6], tenant_ids[4], today - timedelta(days=660), today + timedelta(days=70), 5400.0, 660.0, "active", 6),
            ("LSE-PR-L104", unit_ids[8], tenant_ids[5], today - timedelta(days=10), today + timedelta(days=355), 3800.0, 522.5, "active", 2),
        ]
        for lno, uid, tid, s_dt, e_dt, rent, sc, st, done_n in lease_specs:
            sec = round(rent * 2.0, 2)
            util = round(rent * 0.5, 2)
            lid = leasing_repo.create_lease(
                con,
                lease_no=lno,
                unit_id=uid,
                tenant_id=tid,
                start_date=s_dt.isoformat(),
                end_date=e_dt.isoformat(),
                monthly_rent_rm=rent,
                service_charge_rm=sc,
                security_deposit_rm=sec,
                utility_deposit_rm=util,
                billing_day=1,
                sublet_allowed=0,
                status=st,
                created_by=leasing_id,
            )
            leasing_repo.seed_lease_checklists(con, lid, leasing_service.ONBOARDING_STEPS)
            steps = leasing_repo.list_lease_checklists(con, lid)
            for step in steps[:done_n]:
                leasing_repo.update_checklist_step(
                    con, lease_id=lid, step_id=step["id"], is_done=1, completed_by=leasing_id, notes="Verified"
                )
            leasing_repo.insert_deposit_entry(
                con,
                lease_id=lid,
                unit_id=uid,
                deposit_type="security",
                entry_type="received",
                amount_rm=sec,
                description="Initial 2-month security deposit",
                recorded_by=admin_id,
            )
            leasing_repo.insert_deposit_entry(
                con,
                lease_id=lid,
                unit_id=uid,
                deposit_type="utility",
                entry_type="received",
                amount_rm=util,
                description="Initial 0.5-month utility deposit",
                recorded_by=admin_id,
            )
            if st == "notice_given":
                leasing_repo.insert_notice(
                    con,
                    lease_id=lid,
                    notice_type="termination_60d",
                    notice_date=(today - timedelta(days=12)).isoformat(),
                    effective_date=(today + timedelta(days=48)).isoformat(),
                    move_out_inspection_at=(today + timedelta(days=47)).isoformat(),
                    refund_due_date=(today + timedelta(days=78)).isoformat(),
                    notes="60-day written notice received from tenant",
                    created_by=leasing_id,
                )

    seed_phase2_if_empty()
    seed_phase3_if_empty()
    seed_phase4_if_empty()
    seed_sample_data_vault_if_missing()
    ensure_primary_admin()
    ensure_test_user()
    return True


def ensure_primary_admin() -> dict:
    """Idempotently ensure aliff.firdaus@glenmarieproperties.com exists as active super_admin with Admin@12345."""
    email = "aliff.firdaus@glenmarieproperties.com"
    pw = config.get_admin_default_password()
    with session(write=True) as con:
        existing = users_repo.get_by_email_with_hash(con, email)
        if not existing:
            uid = users_repo.create_user(
                con,
                email=email,
                name="Aliff Firdaus",
                password_hash=security.hash_password(pw),
                role="super_admin",
                department="management",
                status="active",
                job_title="Managing Director & Chief Administrator",
            )
            return {"email": email, "created": True, "user_id": uid}
        if existing["role"] != "super_admin" or existing["department"] != "management":
            users_repo.update_user_role_dept(con, user_id=existing["id"], role="super_admin", department="management")
        if existing["status"] != "active":
            users_repo.update_user_status(con, user_id=existing["id"], status="active")
        if not security.verify_password(pw, existing["password_hash"]):
            users_repo.update_user_password(con, user_id=existing["id"], password_hash=security.hash_password(pw))
        users_repo.clear_failed_attempts(con, existing["id"])
        return {"email": email, "created": False, "user_id": existing["id"]}


def ensure_test_user() -> dict:
    """Idempotently ensure test@glenmarieproperties.com exists as active front_desk user with Test@12345."""
    email = "test@glenmarieproperties.com"
    pw = config.get_test_user_password()
    with session(write=True) as con:
        existing = users_repo.get_by_email_with_hash(con, email)
        if not existing:
            uid = users_repo.create_user(
                con,
                email=email,
                name="Test Staff",
                password_hash=security.hash_password(pw),
                role="front_desk",
                department="front_desk",
                status="active",
                job_title="Operations Test User",
            )
            return {"email": email, "created": True, "user_id": uid}
        if existing["role"] != "front_desk" or existing["department"] != "front_desk":
            users_repo.update_user_role_dept(con, user_id=existing["id"], role="front_desk", department="front_desk")
        if existing["status"] != "active":
            users_repo.update_user_status(con, user_id=existing["id"], status="active")
        if not security.verify_password(pw, existing["password_hash"]):
            users_repo.update_user_password(con, user_id=existing["id"], password_hash=security.hash_password(pw))
        users_repo.clear_failed_attempts(con, existing["id"])
        return {"email": email, "created": False, "user_id": existing["id"]}


if __name__ == "__main__":
    created = seed_if_empty()
    if created:
        print("Seeded Glenmarie KEYRA V3 demo database.")
        print("Demo accounts (@glenmarieproperties.com): admin@, pmo@, leasing@, maint@, finance@, desk@")
    else:
        print("Database already initialized; skipped seeding.")
