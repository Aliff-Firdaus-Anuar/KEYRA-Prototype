"""Authentication, lockout, CSRF, mass-assignment, session revocation, step-up & SQLi tests."""
from __future__ import annotations

from fastapi.testclient import TestClient

from conftest import login_as


def test_login_and_me_flow(client: TestClient):
    res = client.get("/api/auth/me")
    assert res.status_code == 401

    user = login_as(client, "admin@glenmarieproperties.com")
    assert user["role"] == "super_admin"

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "admin@glenmarieproperties.com"


def test_signup_domain_and_mass_assignment_blocked(client: TestClient):
    bad_domain = client.post(
        "/api/auth/signup",
        json={"email": "outsider@gmail.com", "name": "Outsider", "password": "Password123!"},
    )
    assert bad_domain.status_code == 403

    # Even if an attacker sends role/status fields, Pydantic ignores them and forces pending/front_desk.
    ok = client.post(
        "/api/auth/signup",
        json={
            "email": "attacker@glenmarieproperties.com",
            "name": "Attacker",
            "password": "Password123!",
            "role": "super_admin",
            "status": "active",
        },
    )
    assert ok.status_code == 201
    created = ok.json()["user"]
    assert created["role"] == "front_desk"
    assert created["status"] == "pending"


def test_login_lockout_after_five_failures(client: TestClient):
    for _ in range(4):
        r = client.post(
            "/api/auth/login",
            json={"email": "pmo@glenmarieproperties.com", "password": "wrong"},
        )
        assert r.status_code == 401

    r5 = client.post(
        "/api/auth/login",
        json={"email": "pmo@glenmarieproperties.com", "password": "wrong"},
    )
    assert r5.status_code == 429

    # Even the right password is blocked during lockout.
    r_valid = client.post(
        "/api/auth/login",
        json={"email": "pmo@glenmarieproperties.com", "password": "Glenmarie#2026"},
    )
    assert r_valid.status_code == 429


def test_csrf_required_on_mutations(client: TestClient):
    login_as(client, "admin@glenmarieproperties.com")
    saved_csrf = client.headers.pop("X-CSRF-Token")
    res = client.post(
        "/api/properties",
        json={"code": "GPG-CSRF", "name": "CSRF Test", "property_type": "commercial"},
    )
    assert res.status_code == 403

    client.headers["X-CSRF-Token"] = saved_csrf
    ok = client.post(
        "/api/properties",
        json={"code": "GPG-CSRF", "name": "CSRF Test", "property_type": "commercial"},
    )
    assert ok.status_code == 201


def test_stepup_required_and_disable_revokes_session(client: TestClient):
    # Separate client session for desk user
    with TestClient(client.app) as desk_client:
        desk = login_as(desk_client, "desk@glenmarieproperties.com")
        assert desk_client.get("/api/auth/me").status_code == 200

        login_as(client, "admin@glenmarieproperties.com")
        # Updating status without step-up must fail with STEPUP_REQUIRED
        no_step = client.patch(f"/api/admin/users/{desk['id']}/status", json={"status": "disabled"})
        assert no_step.status_code == 403
        assert no_step.json()["detail"]["code"] == "STEPUP_REQUIRED"

        # Step-up reauth
        reauth = client.post("/api/auth/reauth", json={"password": "Glenmarie#2026"})
        assert reauth.status_code == 200

        disabled = client.patch(f"/api/admin/users/{desk['id']}/status", json={"status": "disabled"})
        assert disabled.status_code == 200
        assert disabled.json()["user"]["status"] == "disabled"

        # Desk's existing cookie session is immediately invalidated
        assert desk_client.get("/api/auth/me").status_code == 401


def test_sqli_payload_in_search_is_harmless(client: TestClient):
    login_as(client, "admin@glenmarieproperties.com")
    res = client.get("/api/units", params={"search": "' OR '1'='1'; DROP TABLE users;--"})
    assert res.status_code == 200
    assert res.json()["units"] == []
    # Confirm users table still intact
    assert len(client.get("/api/admin/users").json()["users"]) >= 6
