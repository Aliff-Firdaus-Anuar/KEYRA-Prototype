"""Operations desk tests: renovation tariffs/violations, overlap-blocked bookings, parking/EV tariffs."""
from __future__ import annotations

from datetime import date, timedelta

from fastapi.testclient import TestClient

from conftest import login_as


def test_renovation_permit_server_tariffs_6_step_rbac_and_violation(client: TestClient):
    login_as(client, "desk@glenmarieproperties.com")
    units = client.get("/api/units").json()["units"]
    unit_id = units[0]["id"]

    # Even if attacker includes tampered deposit_rm / admin_fee_rm, server enforces RM3000 & RM200
    res = client.post(
        "/api/operations/permits",
        json={
            "unit_id": unit_id,
            "contractor_name": "Kilat Reno Sdn Bhd",
            "contractor_ic": "880101105511",
            "scope_summary": "Acoustic ceiling upgrade",
            "start_date": date.today().isoformat(),
            "end_date": (date.today() + timedelta(days=10)).isoformat(),
            "deposit_rm": 0,
            "admin_fee_rm": 0,
        },
    )
    assert res.status_code == 201
    permit = res.json()["permit"]
    assert permit["deposit_rm"] == 3000.0
    assert permit["admin_fee_rm"] == 200.0
    assert permit["step_status"] == "submitted"
    assert permit["contractor_ic_masked"] == "xxxxxx-xx-5511"

    # Front desk can advance docs_verified, but CANNOT approve fit-out
    v_res = client.patch(f"/api/operations/permits/{permit['id']}/step", json={"step_status": "docs_verified"})
    assert v_res.status_code == 200
    assert client.patch(f"/api/operations/permits/{permit['id']}/step", json={"step_status": "approved"}).status_code == 403

    # PMO approves & logs a violation (+RM500)
    login_as(client, "pmo@glenmarieproperties.com")
    app = client.patch(f"/api/operations/permits/{permit['id']}/step", json={"step_status": "approved"})
    assert app.status_code == 200
    viol = client.post(f"/api/operations/permits/{permit['id']}/violation", json={"reason": "Noisy hacking at 8pm"})
    assert viol.status_code == 200
    assert viol.json()["permit"]["violation_count"] == 1
    assert viol.json()["permit"]["penalty_rm"] == 500.0


def test_facility_booking_conflict_and_server_fee_math(client: TestClient):
    login_as(client, "desk@glenmarieproperties.com")
    facs = client.get("/api/operations/facilities").json()["facilities"]
    hall = next(f for f in facs if f["hourly_rate_rm"] == 250.0)

    day = (date.today() + timedelta(days=5)).isoformat()
    b1 = client.post(
        "/api/operations/bookings",
        json={
            "facility_id": hall["id"],
            "booked_by_name": "Kestrel Sdn Bhd",
            "start_at": f"{day}T09:00",
            "end_at": f"{day}T12:00",
            "visitor_pass_count": 20,
        },
    )
    assert b1.status_code == 201
    # 3 hours * RM250/hr = RM750.00 + RM500 deposit
    assert b1.json()["booking"]["fee_rm"] == 750.0
    assert b1.json()["booking"]["deposit_rm"] == 500.0

    # Overlapping window 11:00 -> 13:00 must return 409 Conflict
    overlap = client.post(
        "/api/operations/bookings",
        json={
            "facility_id": hall["id"],
            "booked_by_name": "Overlap Co",
            "start_at": f"{day}T11:00",
            "end_at": f"{day}T13:00",
        },
    )
    assert overlap.status_code == 409


def test_parking_tariffs_ev_and_lost_penalty(client: TestClient):
    # Leasing officer cannot issue passes (front_desk/pmo/admin only)
    login_as(client, "leasing@glenmarieproperties.com")
    assert client.post(
        "/api/operations/passes",
        json={"property_id": 1, "pass_type": "season_reserved", "holder_name": "Test"},
    ).status_code == 403

    login_as(client, "desk@glenmarieproperties.com")
    rfid = client.post(
        "/api/operations/passes",
        json={"property_id": 1, "pass_type": "rfid_tag", "holder_name": "Lim", "vehicle_plate": "ABC 1234", "card_uid": "RF-99"},
    )
    assert rfid.status_code == 201
    assert rfid.json()["pass"]["one_time_fee_rm"] == 60.0

    ev = client.post(
        "/api/operations/passes",
        json={"property_id": 1, "pass_type": "ev_log", "holder_name": "Lim", "kwh_used": 15.0},
    )
    assert ev.status_code == 201
    assert ev.json()["pass"]["one_time_fee_rm"] == 18.0  # 15 * RM1.20

    lost = client.post(f"/api/operations/passes/{rfid.json()['pass']['id']}/report-lost")
    assert lost.status_code == 200
    assert lost.json()["pass"]["status"] == "lost"
    assert lost.json()["pass"]["penalty_rm"] == 30.0
