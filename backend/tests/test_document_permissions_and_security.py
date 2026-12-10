"""Tests for strong password policy, Admin@/Test@ accounts, Admin-only RAG sources & Private document grants."""
from __future__ import annotations

from conftest import login_as


def test_strong_password_policy_on_signup_change_and_appoint(client):
    # Reject weak passwords without special character, without number, or <8 chars
    for weak in ("short1!", "NoSpecial123", "NoDigits!@#", "12345678!", "test12345"):
        res = client.post(
            "/api/auth/signup",
            json={"email": "new.staff@glenmarieproperties.com", "name": "New Staff", "password": weak},
        )
        assert res.status_code == 422, f"Expected 422 for weak password {weak}: {res.text}"

    # Strong password passes signup
    ok = client.post(
        "/api/auth/signup",
        json={"email": "new.staff@glenmarieproperties.com", "name": "New Staff", "password": "NewStaff@2026"},
    )
    assert ok.status_code == 201, ok.text

    # Logged-in Test@12345 user cannot rotate password to a weak one
    test_user = login_as(client, "test@glenmarieproperties.com", "Test@12345")
    assert test_user["role"] == "front_desk"
    weak_rot = client.post(
        "/api/auth/change-password",
        json={"current_password": "Test@12345", "new_password": "test12345"},
    )
    assert weak_rot.status_code == 422, weak_rot.text


def test_rag_source_visibility_matrix_admin_vs_test_user(client):
    # 1. Non-admin test@ gets grounded SOP answer + Verified badge metadata, ZERO source filenames
    login_as(client, "test@glenmarieproperties.com", "Test@12345")
    q = "What is the termination notice period and deposit refund timeline?"
    r_test = client.post("/api/copilot/chat", json={"question": q})
    assert r_test.status_code == 200, r_test.text
    b_test = r_test.json()
    assert b_test["abstained"] is False
    assert b_test["grounded_policy"] is True
    assert b_test["sources_visible"] is False
    assert b_test["sources"] == []
    assert "60 days" in b_test["content"]
    assert "Glenmarie_Tenancy_FAQ_SOP.md" not in b_test["content"]

    # Saved conversation detail also keeps sources hidden for non-admin
    conv = client.get(f"/api/copilot/conversations/{b_test['conversation_id']}")
    assert conv.status_code == 200
    assistant_msgs = [m for m in conv.json()["messages"] if m["role"] == "assistant"]
    assert assistant_msgs and assistant_msgs[0]["sources"] == []
    assert assistant_msgs[0]["grounded_policy"] is True
    assert assistant_msgs[0]["sources_visible"] is False

    # 2. Primary Super Admin aliff.firdaus@ sees full RAG source filenames
    aliff = login_as(client, "aliff.firdaus@glenmarieproperties.com", "Admin@12345")
    assert aliff["role"] == "super_admin"
    r_admin = client.post("/api/copilot/chat", json={"question": q})
    assert r_admin.status_code == 200, r_admin.text
    b_admin = r_admin.json()
    assert b_admin["grounded_policy"] is True
    assert b_admin["sources_visible"] is True
    assert any(s["filename"] == "Glenmarie_Tenancy_FAQ_SOP.md" for s in b_admin["sources"])

    # 3. Newly appointed Super Admin ALSO sees full RAG source filenames
    assert client.post("/api/auth/reauth", json={"password": "Admin@12345"}).status_code == 200
    appointed = client.post(
        "/api/admin/appoint-admin",
        json={"email": "hafiz.admin", "name": "Hafiz Admin"},
    )
    assert appointed.status_code == 201, appointed.text

    login_as(client, "hafiz.admin@glenmarieproperties.com", "Admin@12345")
    r_new_admin = client.post("/api/copilot/chat", json={"question": q})
    assert r_new_admin.status_code == 200
    assert r_new_admin.json()["sources_visible"] is True
    assert any(s["filename"] == "Glenmarie_Tenancy_FAQ_SOP.md" for s in r_new_admin.json()["sources"])


def test_private_document_request_approval_and_revoke_lifecycle(client):
    # 1. Aliff uploads a Private (admin_confidential) document with Step-Up auth
    login_as(client, "aliff.firdaus@glenmarieproperties.com", "Admin@12345")
    assert client.post("/api/auth/reauth", json={"password": "Admin@12345"}).status_code == 200

    secret_bytes = b"Glenmarie Quantum Chiller Override Code: GM-PRIV-8842 is RM 12,500.00 reserve."
    up = client.post(
        "/api/documents",
        data={"access_tier": "admin_confidential", "department": "management", "doc_type": "policy"},
        files={"file": ("Glenmarie_Private_Chiller_Override.md", secret_bytes, "text/markdown")},
    )
    assert up.status_code == 201, up.text
    doc_id = up.json()["document"]["id"]

    # 2. Normal user test@ is blocked from Vault view, download, and RAG before approval
    login_as(client, "test@glenmarieproperties.com", "Test@12345")
    assert all(d["id"] != doc_id for d in client.get("/api/documents").json()["documents"])
    assert client.get(f"/api/documents/{doc_id}/markdown").status_code == 403
    assert client.get(f"/api/documents/{doc_id}/download").status_code == 403

    rag_before = client.post(
        "/api/copilot/chat",
        json={"question": "What is the Quantum Chiller Override Code GM-PRIV-8842?"},
    )
    assert rag_before.status_code == 200
    assert "GM-PRIV-8842" not in rag_before.json()["content"]

    # 3. Private catalog shows doc as locked -> test@ submits Request Access
    cat1 = client.get("/api/documents/private-catalog").json()["documents"]
    entry1 = next(d for d in cat1 if d["id"] == doc_id)
    assert entry1["access_status"] == "locked"

    req = client.post(
        f"/api/documents/{doc_id}/request-access",
        json={"reason": "Need chiller override procedure for weekend standby duty"},
    )
    assert req.status_code == 201, req.text
    req_id = req.json()["request"]["id"]
    assert req.json()["request"]["action_type"] == "confidential_share"

    # Duplicate pending request is rejected cleanly
    dup = client.post(f"/api/documents/{doc_id}/request-access", json={"reason": "Duplicate"})
    assert dup.status_code == 409

    cat2 = client.get("/api/documents/private-catalog").json()["documents"]
    assert next(d for d in cat2 if d["id"] == doc_id)["access_status"] == "pending"

    # 4. Non-admin cannot approve confidential_share; Aliff approves it
    assert client.post(f"/api/approvals/{req_id}/decide", json={"decision": "approved"}).status_code == 403

    login_as(client, "aliff.firdaus@glenmarieproperties.com", "Admin@12345")
    dec = client.post(
        f"/api/approvals/{req_id}/decide",
        json={"decision": "approved", "note": "Approved for standby shift"},
    )
    assert dec.status_code == 200, dec.text
    assert dec.json()["request"]["status"] == "approved"

    grants = client.get("/api/documents/grants", params={"document_id": doc_id}).json()["grants"]
    assert len(grants) == 1
    grant_id = grants[0]["id"]
    assert grants[0]["user_email"] == "test@glenmarieproperties.com"

    # 5. test@ can now view markdown, download, AND query it in RAG (still without seeing filenames!)
    # Opening a Private file still needs a fresh password confirmation (step-up), even with a grant.
    login_as(client, "test@glenmarieproperties.com", "Test@12345")
    assert any(d["id"] == doc_id for d in client.get("/api/documents").json()["documents"])
    md_blocked = client.get(f"/api/documents/{doc_id}/markdown")
    assert md_blocked.status_code == 403
    assert md_blocked.json()["code"] == "STEPUP_REQUIRED"
    assert client.post("/api/auth/reauth", json={"password": "Test@12345"}).status_code == 200
    md = client.get(f"/api/documents/{doc_id}/markdown")
    assert md.status_code == 200
    assert "GM-PRIV-8842" in md.json()["document"]["markdown"]
    assert client.get(f"/api/documents/{doc_id}/download").status_code == 200

    rag_after = client.post(
        "/api/copilot/chat",
        json={"question": "What is the Quantum Chiller Override Code GM-PRIV-8842?"},
    )
    assert rag_after.status_code == 200
    ra_body = rag_after.json()
    assert "GM-PRIV-8842" in ra_body["content"]
    assert ra_body["grounded_policy"] is True
    assert ra_body["sources"] == []
    assert "Glenmarie_Private_Chiller_Override.md" not in ra_body["content"]

    # 6. Admin revokes grant -> test@ loses access immediately
    login_as(client, "aliff.firdaus@glenmarieproperties.com", "Admin@12345")
    rev = client.delete(f"/api/documents/grants/{grant_id}")
    assert rev.status_code == 200

    login_as(client, "test@glenmarieproperties.com", "Test@12345")
    assert client.get(f"/api/documents/{doc_id}/markdown").status_code == 403
    rag_revoked = client.post(
        "/api/copilot/chat",
        json={"question": "What is the Quantum Chiller Override Code GM-PRIV-8842?"},
    )
    assert rag_revoked.status_code == 200
    assert "GM-PRIV-8842" not in rag_revoked.json()["content"]
