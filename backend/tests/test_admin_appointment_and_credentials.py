"""Tests for primary admin Aliff provisioning, Step-Up Appoint Another Admin, and password rotation."""
from __future__ import annotations

from conftest import login_as


def test_aliff_primary_admin_and_appoint_another_admin(client):
    # 1. Aliff logs in with Admin@12345 as active super_admin
    aliff = login_as(client, "aliff.firdaus@glenmarieproperties.com", "Admin@12345")
    assert aliff["role"] == "super_admin"
    assert aliff["department"] == "management"
    assert aliff["status"] == "active"

    # 2. Appoint-admin without step-up is rejected (403 STEPUP_REQUIRED)
    no_step = client.post(
        "/api/admin/appoint-admin",
        json={"email": "farah.admin@glenmarieproperties.com", "name": "Farah Admin"},
    )
    assert no_step.status_code == 403, no_step.text
    assert no_step.json()["detail"]["code"] == "STEPUP_REQUIRED"

    # 3. Verify step-up with Admin@12345, then appoint new Super Admin (default Admin@12345)
    reauth = client.post("/api/auth/reauth", json={"password": "Admin@12345"})
    assert reauth.status_code == 200, reauth.text

    created = client.post(
        "/api/admin/appoint-admin",
        json={"email": "farah.admin", "name": "Farah Admin"},
    )
    assert created.status_code == 201, created.text
    cb = created.json()
    assert cb["created"] is True
    assert cb["user"]["email"] == "farah.admin@glenmarieproperties.com"
    assert cb["user"]["role"] == "super_admin"

    # 4. Promote existing PMO user to Super Admin with Admin@12345 password
    promoted = client.post(
        "/api/admin/appoint-admin",
        json={"email": "pmo@glenmarieproperties.com", "reset_password_if_exists": True},
    )
    assert promoted.status_code == 201, promoted.text
    assert promoted.json()["created"] is False
    assert promoted.json()["user"]["role"] == "super_admin"

    # Newly created Farah can log in with Admin@12345 AND see RAG sources
    farah = login_as(client, "farah.admin@glenmarieproperties.com", "Admin@12345")
    assert farah["role"] == "super_admin"
    rag_res = client.post(
        "/api/copilot/chat",
        json={"question": "What is the termination notice period and deposit refund timeline?"},
    )
    assert rag_res.status_code == 200, rag_res.text
    rbody = rag_res.json()
    assert rbody["sources_visible"] is True
    assert len(rbody["sources"]) >= 1

    # Promoted PMO can log in with Admin@12345
    pmo_admin = login_as(client, "pmo@glenmarieproperties.com", "Admin@12345")
    assert pmo_admin["role"] == "super_admin"


def test_appoint_admin_rbac_and_password_change(client):
    # Non-admin denied
    login_as(client, "desk@glenmarieproperties.com")
    denied = client.post(
        "/api/admin/appoint-admin",
        json={"email": "hacker.admin@glenmarieproperties.com", "name": "Blocked"},
    )
    assert denied.status_code == 403

    # Self-service password rotation validates current password
    bad_rot = client.post(
        "/api/auth/change-password",
        json={"current_password": "WrongPassword", "new_password": "NewPassword!99"},
    )
    assert bad_rot.status_code == 401

    ok_rot = client.post(
        "/api/auth/change-password",
        json={"current_password": "Glenmarie#2026", "new_password": "NewPassword!99"},
    )
    assert ok_rot.status_code == 200, ok_rot.text
    relogged = login_as(client, "desk@glenmarieproperties.com", "NewPassword!99")
    assert relogged["email"] == "desk@glenmarieproperties.com"
