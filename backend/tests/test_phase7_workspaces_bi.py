"""Phase 7 tests: username-only login/signup, Shared Department Workspaces, BI Studio & Auto-Correct."""
from __future__ import annotations

from conftest import login_as


def test_username_only_login_and_signup(client):
    # Bare username signs in as admin@glenmarieproperties.com
    res = client.post("/api/auth/login", json={"email": "admin", "password": "PAC#2026"})
    assert res.status_code == 200, res.text
    assert res.json()["user"]["email"] == "admin@glenmarieproperties.com"

    # Bare username signs up as aliff.test@glenmarieproperties.com (pending approval)
    sr = client.post(
        "/api/auth/signup",
        json={"email": "aliff.test", "name": "Aliff Firdaus", "password": "Password#2026"},
    )
    assert sr.status_code == 201, sr.text
    assert sr.json()["user"]["email"] == "aliff.test@glenmarieproperties.com"
    assert sr.json()["user"]["status"] == "pending"


def test_department_workspaces_sharing_invites_and_posts(client):
    # Admin views all default workspaces
    login_as(client, "admin@glenmarieproperties.com")
    ws_res = client.get("/api/workspaces")
    assert ws_res.status_code == 200
    all_ws = ws_res.json()["workspaces"]
    slugs = {w["slug"]: w for w in all_ws}
    for key in ("finance", "hr", "sales", "it", "project", "property-ops"):
        assert key in slugs

    fin_id = slugs["finance"]["id"]

    # Maintenance Tech cannot see Finance workspace before invite
    login_as(client, "maint@glenmarieproperties.com")
    maint_ws = {w["slug"] for w in client.get("/api/workspaces").json()["workspaces"]}
    assert "finance" not in maint_ws
    assert "property-ops" in maint_ws
    assert client.post(f"/api/workspaces/{fin_id}/invite", json={"email_or_username": "desk", "access_level": "viewer"}).status_code == 403

    # Admin invites maint using bare username ("maint") with editor permission
    login_as(client, "admin@glenmarieproperties.com")
    inv_res = client.post(
        f"/api/workspaces/{fin_id}/invite",
        json={"email_or_username": "maint", "access_level": "editor"},
    )
    assert inv_res.status_code == 201, inv_res.text
    members = inv_res.json()["members"]
    assert any(m["email"] == "maint@glenmarieproperties.com" and m["access_level"] == "editor" for m in members)

    # Maint now sees Finance workspace, receives notification, and can publish a handoff post
    login_as(client, "maint@glenmarieproperties.com")
    maint_ws_after = {w["slug"] for w in client.get("/api/workspaces").json()["workspaces"]}
    assert "finance" in maint_ws_after
    post_res = client.post(
        f"/api/workspaces/{fin_id}/posts",
        json={"kind": "handoff", "title": "Chiller repair quotation attached", "body": "Ready for finance review."},
    )
    assert post_res.status_code == 201
    assert any(p["title"] == "Chiller repair quotation attached" for p in post_res.json()["posts"])

    # Admin revokes maint's invite
    maint_uid = next(m["user_id"] for m in members if m["email"] == "maint@glenmarieproperties.com")
    login_as(client, "admin@glenmarieproperties.com")
    assert client.delete(f"/api/workspaces/{fin_id}/members/{maint_uid}").status_code == 200


def test_user_creates_own_department_workspace_and_searches_colleagues(client):
    # Any staff user can create a workspace for a department they choose
    login_as(client, "finance@glenmarieproperties.com")
    opts = client.get("/api/workspaces/department-options")
    assert opts.status_code == 200
    assert "finance" in [d["code"] for d in opts.json()["departments"]]

    bad = client.post("/api/workspaces", json={"name": "Nope Desk", "department_code": "outer-space"})
    assert bad.status_code == 422

    created = client.post(
        "/api/workspaces",
        json={"name": "Treasury Ops", "department_code": "finance", "description": "Daily treasury checks."},
    )
    assert created.status_code == 201, created.text
    ws = created.json()["workspace"]
    assert ws["slug"] == "treasury-ops"
    assert ws["can_manage"] is True

    # Creator (owner) can share it; invited colleague gains access and can post
    inv = client.post(
        f"/api/workspaces/{ws['id']}/invite",
        json={"email_or_username": "maint@glenmarieproperties.com", "access_level": "editor"},
    )
    assert inv.status_code == 201, inv.text
    login_as(client, "maint@glenmarieproperties.com")
    assert "treasury-ops" in {w["slug"] for w in client.get("/api/workspaces").json()["workspaces"]}

    # Colleague search for the invite picker: finds others, excludes self
    res = client.get("/api/workspaces/colleagues", params={"q": "finance"})
    assert res.status_code == 200
    emails = [c["email"] for c in res.json()["colleagues"]]
    assert "finance@glenmarieproperties.com" in emails
    assert "maint@glenmarieproperties.com" not in emails


def test_power_bi_analytics_cross_filtering_and_rbac(client):
    login_as(client, "admin@glenmarieproperties.com")
    full = client.get("/api/analytics/bi-dataset")
    assert full.status_code == 200, full.text
    body = full.json()
    assert body["kpis"]["total_units"] >= 1
    assert len(body["by_property"]) >= 2
    assert len(body["arrears_buckets"]) == 4

    # Cross-filter by property_code
    filtered = client.get("/api/analytics/bi-dataset?property_code=GPG-TOWER-A")
    assert filtered.status_code == 200
    f_body = filtered.json()
    assert f_body["filters"]["property_code"] == "GPG-TOWER-A"
    assert all(u["property_code"] == "GPG-TOWER-A" for u in f_body["unit_drilldown"])

    # Maintenance tech blocked from financial BI studio
    login_as(client, "maint@glenmarieproperties.com")
    assert client.get("/api/analytics/bi-dataset").status_code == 403


def test_copilot_autocorrect_and_suggestions(client):
    login_as(client, "admin@glenmarieproperties.com")
    res = client.get("/api/copilot/suggest?q=renvoation%20depost")
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["changed"] is True
    assert data["corrected"] == "renovation deposit"
    assert isinstance(data["suggestions"], list)
