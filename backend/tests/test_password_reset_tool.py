"""Operator password-reset tool: weak-password guard, hash rotation, lockout clearing and audit trail."""
from __future__ import annotations

import pytest

from db.connection import session
from services import security
from tools import set_password


def _hash_for(email: str) -> str:
    with session() as con:
        row = con.execute("SELECT password_hash FROM users WHERE email = ?", (email,)).fetchone()
    assert row is not None
    return row[0]


def test_weak_password_is_refused_unless_explicitly_allowed(client):
    email = "admin@glenmarieproperties.com"
    before = _hash_for(email)

    assert set_password.main(["--email", email, "--password", "Admin@12345"]) == 2
    assert set_password.main(["--email", email, "--password", "short"]) == 2
    assert _hash_for(email) == before


def test_strong_reset_rotates_hash_clears_lockout_and_audits(client):
    email = "admin@glenmarieproperties.com"
    with session(write=True) as con:
        user_id = con.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()[0]
        con.execute(
            "INSERT OR IGNORE INTO account_flags(user_id) VALUES (?)", (user_id,)
        )
        con.execute(
            "UPDATE account_flags SET failed_attempts = 5, locked_until = ? WHERE user_id = ?",
            (9999999999.0, user_id),
        )

    assert set_password.main(["--email", email, "--password", "Gl3nmarie!Ops#2026Reset"]) == 0

    assert security.verify_password("Gl3nmarie!Ops#2026Reset", _hash_for(email))
    assert not security.verify_password("Glenmarie#2026", _hash_for(email))

    with session() as con:
        flags = con.execute(
            "SELECT failed_attempts, locked_until FROM account_flags WHERE user_id = ?", (user_id,)
        ).fetchone()
        audit = con.execute(
            "SELECT action, actor_email, detail_redacted FROM audit_log WHERE action = 'operator_password_reset' ORDER BY id DESC LIMIT 1"
        ).fetchone()

    assert flags["failed_attempts"] == 0
    assert flags["locked_until"] is None
    assert audit["actor_email"] == "cli:set_password"
    # The audit trail must never contain the password itself.
    assert "Gl3nmarie" not in (audit["detail_redacted"] or "")


def test_unknown_email_is_reported_not_crashed(client):
    assert set_password.main(["--email", "nobody@glenmarieproperties.com", "--password", "Gl3nmarie!Ops#2026Reset"]) == 1


def test_list_is_read_only_and_succeeds(client, capsys):
    assert set_password.main(["--list"]) == 0
    out = capsys.readouterr().out
    assert "admin@glenmarieproperties.com" in out
    assert "super_admin" in out


def test_revoke_sessions_flag_ends_existing_sessions(client):
    email = "pmo@glenmarieproperties.com"
    client.post("/api/auth/login", json={"email": email, "password": "Glenmarie#2026"})
    assert client.get("/api/auth/me").status_code == 200

    assert (
        set_password.main(
            ["--email", email, "--password", "Gl3nmarie!Ops#2026Reset", "--revoke-sessions"]
        )
        == 0
    )

    with session() as con:
        live = con.execute(
            """
            SELECT COUNT(*) FROM sessions s JOIN users u ON u.id = s.user_id
            WHERE u.email = ? AND s.revoked_at IS NULL
            """,
            (email,),
        ).fetchone()[0]
    assert live == 0
