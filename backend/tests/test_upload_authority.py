"""Every staff file intake is Super Admin only, and removal follows the same rule."""
from __future__ import annotations

from fastapi.testclient import TestClient

from conftest import login_as

_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x00\x03\x00\x01\x9a`\xe1\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_non_admin_cannot_upload_or_remove_files(client: TestClient):
    login_as(client, "leasing@glenmarieproperties.com")
    document = client.get("/api/documents").json()["documents"][0]

    attempts = (
        client.post(
            "/api/documents",
            files={"file": ("note.md", b"# Note\nLeasing SOP.", "text/markdown")},
            data={"department": "leasing", "access_tier": "general", "doc_type": "sop"},
        ),
        client.post(
            "/api/documents/bulk",
            files=[("files", ("batch.zip", b"PK\x05\x06" + b"\x00" * 18, "application/zip"))],
            data={"department": "leasing"},
        ),
        client.post(
            "/api/training/learn-policy",
            files={"files": ("policy.md", b"# Policy\nRent is due monthly.", "text/markdown")},
            data={"department": "leasing"},
        ),
        client.post(
            "/api/properties/import",
            files={"file": ("rentroll.csv", b"property_code,unit_code\nGPG-X,X-01-01\n", "text/csv")},
            data={"dry_run": "true"},
        ),
        client.post(
            "/api/copilot/chat-upload",
            files={"file": ("note.txt", b"Chiller setpoint 6.5 C", "text/plain")},
        ),
        client.post(
            "/api/copilot/extract-lease",
            files={"file": ("lease.txt", b"Tenant: Example Sdn Bhd", "text/plain")},
        ),
        client.post(
            "/api/copilot/triage-photo",
            files={"file": ("defect.png", _PNG, "image/png")},
        ),
        client.post(
            "/api/copilot/voice-transcribe",
            files={"file": ("voice.webm", b"not-audio", "audio/webm")},
        ),
        client.post(
            "/api/identity/me/avatar",
            files={"file": ("photo.png", _PNG, "image/png")},
        ),
        client.delete("/api/identity/me/avatar"),
        client.delete(f"/api/documents/{document['id']}"),
    )

    assert [res.status_code for res in attempts] == [403] * len(attempts)


def test_super_admin_keeps_the_same_upload_paths(client: TestClient):
    login_as(client, "admin@glenmarieproperties.com")

    uploaded = client.post(
        "/api/documents",
        files={"file": ("admin_note.md", b"# Admin Note\nVault upload works.", "text/markdown")},
        data={"department": "pmo", "access_tier": "general", "doc_type": "sop"},
    )
    assert uploaded.status_code == 201, uploaded.text
    doc_id = uploaded.json()["document"]["id"]

    preview = client.get(f"/api/documents/{doc_id}/markdown")
    assert preview.status_code == 200
    assert "Vault upload works." in preview.json()["document"]["markdown"]

    removed = client.delete(f"/api/documents/{doc_id}")
    assert removed.status_code == 200, removed.text


def test_confidential_file_open_requires_password_stepup(client: TestClient):
    """Even the Super Admin must re-enter the password before opening a Private file."""
    login_as(client, "admin@glenmarieproperties.com")

    blocked_upload = client.post(
        "/api/documents",
        files={"file": ("board_secret.md", b"# Board\nConfidential valuation note.", "text/markdown")},
        data={"department": "management", "access_tier": "admin_confidential", "doc_type": "policy"},
    )
    assert blocked_upload.status_code == 403

    assert client.post("/api/auth/reauth", json={"password": "Glenmarie#2026"}).status_code == 200
    uploaded = client.post(
        "/api/documents",
        files={"file": ("board_secret.md", b"# Board\nConfidential valuation note.", "text/markdown")},
        data={"department": "management", "access_tier": "admin_confidential", "doc_type": "policy"},
    )
    assert uploaded.status_code == 201, uploaded.text
    doc_id = uploaded.json()["document"]["id"]

    # Fresh sign-in has no step-up yet: preview and download must both demand the password.
    login_as(client, "admin@glenmarieproperties.com")
    preview_blocked = client.get(f"/api/documents/{doc_id}/markdown")
    assert preview_blocked.status_code == 403
    assert preview_blocked.json()["code"] == "STEPUP_REQUIRED"
    download_blocked = client.get(f"/api/documents/{doc_id}/download")
    assert download_blocked.status_code == 403
    assert download_blocked.json()["code"] == "STEPUP_REQUIRED"

    assert client.post("/api/auth/reauth", json={"password": "Glenmarie#2026"}).status_code == 200
    preview = client.get(f"/api/documents/{doc_id}/markdown")
    assert preview.status_code == 200
    assert "Confidential valuation note." in preview.json()["document"]["markdown"]
    assert client.get(f"/api/documents/{doc_id}/download").status_code == 200
