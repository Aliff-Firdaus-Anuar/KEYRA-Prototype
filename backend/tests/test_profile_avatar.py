"""Profile updates, extended departments, and safe profile-photo handling."""
from __future__ import annotations

import io
import sqlite3

import pytest
from PIL import Image

import config
from conftest import login_as
from db import schema


def _image_bytes(size: tuple[int, int] = (160, 160), fmt: str = "PNG") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, (212, 162, 76)).save(buffer, format=fmt)
    return buffer.getvalue()


def test_department_update_accepts_all_configured_departments(client):
    login_as(client, "leasing@glenmarieproperties.com")

    for department in ("general", "hr", "it", "project", "leasing"):
        res = client.patch("/api/identity/me", json={"department": department})
        assert res.status_code == 200, res.text
        assert res.json()["profile"]["department"] == department


def test_department_update_rejects_unknown_values(client):
    login_as(client, "leasing@glenmarieproperties.com")

    res = client.patch("/api/identity/me", json={"department": "not_a_department"})
    assert res.status_code == 422
    assert res.json()["code"] == "INVALID_DEPARTMENT"


def test_avatar_upload_is_reencoded_and_served(client):
    user = login_as(client, "admin@glenmarieproperties.com")

    upload = client.post(
        "/api/identity/me/avatar",
        files={"file": ("portrait-with-metadata.png", _image_bytes(), "image/png")},
    )
    assert upload.status_code == 200, upload.text
    updated_at = upload.json()["avatar_updated_at"]
    assert updated_at > 0

    me = client.get("/api/identity/me").json()["profile"]
    assert me["avatar_updated_at"] == updated_at

    fetched = client.get(f"/api/identity/avatar/{user['id']}")
    assert fetched.status_code == 200
    assert fetched.headers["content-type"] == "image/webp"
    assert fetched.headers["cache-control"] == "private, max-age=300"
    assert fetched.headers["x-content-type-options"] == "nosniff"
    assert fetched.content[:4] == b"RIFF" and fetched.content[8:12] == b"WEBP"

    with Image.open(io.BytesIO(fetched.content)) as avatar:
        assert avatar.format == "WEBP"
        assert avatar.size == (512, 512)


@pytest.mark.parametrize(
    ("payload", "expected_code"),
    [
        (b"not an image at all", "INVALID_AVATAR"),
        (_image_bytes((32, 32)), "AVATAR_TOO_SMALL"),
        (_image_bytes((120, 120), fmt="GIF"), "UNSUPPORTED_AVATAR_TYPE"),
        (b"x" * (4 * 1024 * 1024 + 1), "AVATAR_TOO_LARGE"),
    ],
)
def test_avatar_rejects_unsafe_or_unusable_images(client, payload, expected_code):
    login_as(client, "admin@glenmarieproperties.com")
    res = client.post(
        "/api/identity/me/avatar",
        files={"file": ("avatar.bin", payload, "application/octet-stream")},
    )
    assert res.status_code == 422, res.text
    assert res.json()["code"] == expected_code


def test_avatar_requires_authentication(client):
    assert client.get("/api/identity/avatar/1").status_code == 401


def test_avatar_upload_and_removal_are_super_admin_only(client):
    login_as(client, "leasing@glenmarieproperties.com")
    upload = client.post(
        "/api/identity/me/avatar",
        files={"file": ("portrait.png", _image_bytes(), "image/png")},
    )
    assert upload.status_code == 403
    assert client.delete("/api/identity/me/avatar").status_code == 403


def test_avatar_can_be_removed(client):
    user = login_as(client, "admin@glenmarieproperties.com")
    assert client.post(
        "/api/identity/me/avatar",
        files={"file": ("me.png", _image_bytes(), "image/png")},
    ).status_code == 200
    assert client.get(f"/api/identity/avatar/{user['id']}").status_code == 200

    removed = client.delete("/api/identity/me/avatar")
    assert removed.status_code == 200
    assert removed.json()["avatar_updated_at"] is None
    assert client.get(f"/api/identity/avatar/{user['id']}").status_code == 404
    assert client.get("/api/identity/me").json()["profile"]["avatar_updated_at"] is None


def test_legacy_six_department_table_is_rebuilt_without_losing_rows(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("KEYRA_DATA_DIR", str(tmp_path / "legacy-data"))
    db_path = config.get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)

    con = sqlite3.connect(db_path)
    con.executescript(
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'front_desk'
                CHECK (role IN ('super_admin','pmo_manager','leasing_officer','maintenance_tech','finance_officer','front_desk')),
            department TEXT NOT NULL DEFAULT 'front_desk'
                CHECK (department IN ('management','pmo','leasing','maintenance','finance','front_desk')),
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending','active','disabled')),
            job_title TEXT NOT NULL DEFAULT '',
            office_location TEXT NOT NULL DEFAULT '',
            phone TEXT NOT NULL DEFAULT '',
            voice_enabled INTEGER NOT NULL DEFAULT 0,
            avatar_updated_at REAL,
            created_at REAL NOT NULL,
            approved_at REAL,
            approved_by INTEGER REFERENCES users(id),
            last_login REAL
        );
        CREATE TABLE tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            assignee_id INTEGER REFERENCES users(id)
        );
        INSERT INTO users(email, name, password_hash, department, created_at)
            VALUES ('legacy@glenmarieproperties.com', 'Legacy Staff', 'hash', 'leasing', 1.0);
        INSERT INTO tasks(assignee_id) VALUES (1);
        """
    )
    con.commit()
    con.close()

    schema._migrate_users_departments()

    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        row = con.execute(
            "SELECT id, email, department FROM users WHERE email = 'legacy@glenmarieproperties.com'"
        ).fetchone()
        assert dict(row) == {"id": 1, "email": "legacy@glenmarieproperties.com", "department": "leasing"}

        # The rebuilt table accepts the wider department list and keeps child FKs valid.
        con.execute("UPDATE users SET department = 'hr' WHERE id = 1")
        con.commit()
        assert con.execute("SELECT department FROM users WHERE id = 1").fetchone()[0] == "hr"
        assert con.execute("PRAGMA foreign_key_check").fetchall() == []
        assert con.execute("SELECT assignee_id FROM tasks").fetchone()[0] == 1
        table_sql = con.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'users'"
        ).fetchone()[0]
        assert "'general'" in table_sql and "'hr'" in table_sql
    finally:
        con.close()

    # Idempotent: a second run must not rebuild or change anything.
    schema._migrate_users_departments()
    con = sqlite3.connect(db_path)
    try:
        assert con.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1
        assert con.execute("SELECT department FROM users WHERE id = 1").fetchone()[0] == "hr"
    finally:
        con.close()
