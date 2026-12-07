"""Milestone 3 tests: KEYRA_MODE=production bootstrap, DR backup/restore roundtrip, and env aliases."""
from __future__ import annotations

import os
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import config
from services.errors import AppError
from tools import bootstrap_production, hourly_backup, restore_data


def test_production_bootstrap_rejects_weak_password_and_stays_clean(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    data_dir = tmp_path / "ProdData"
    monkeypatch.setenv("KEYRA_DATA_DIR", str(data_dir))
    monkeypatch.setenv("KEYRA_MODE", "production")
    monkeypatch.setenv("KEYRA_AUTO_SEED", "1")
    monkeypatch.setenv("KEYRA_BACKUP_SCHEDULER", "0")
    monkeypatch.setenv("KEYRA_DISABLE_OLLAMA", "1")

    # Reject short or demo passwords
    with pytest.raises(AppError) as short_exc:
        bootstrap_production.bootstrap_production(
            admin_email="admin@glenmarieproperties.com",
            admin_password="short",
        )
    assert short_exc.value.code == "WEAK_BOOTSTRAP_PASSWORD"

    with pytest.raises(AppError) as demo_exc:
        bootstrap_production.bootstrap_production(
            admin_email="admin@glenmarieproperties.com",
            admin_password="Glenmarie#2026",
        )
    assert demo_exc.value.code == "WEAK_BOOTSTRAP_PASSWORD"

    monkeypatch.setenv("KEYRA_BOOTSTRAP_ADMIN_EMAIL", "director@glenmarieproperties.com")
    monkeypatch.setenv("KEYRA_BOOTSTRAP_ADMIN_NAME", "Glenmarie Director")
    monkeypatch.setenv("KEYRA_BOOTSTRAP_ADMIN_PASSWORD", "Gl3nmarie!Prod#2026X")

    import main  # noqa: E402

    with TestClient(main.app) as tc:
        health = tc.get("/api/health")
        assert health.status_code == 200
        assert health.json()["mode"] == "production"
        assert "Strict-Transport-Security" in health.headers

        sso = tc.get("/api/auth/microsoft/status")
        assert sso.status_code == 200
        assert sso.json()["app_mode"] == "production"

        login = tc.post(
            "/api/auth/login",
            json={"email": "director@glenmarieproperties.com", "password": "Gl3nmarie!Prod#2026X"},
        )
        assert login.status_code == 200, login.text
        assert login.json()["user"]["role"] == "super_admin"

    # Idempotent second run creates no duplicates and keeps portfolio/tenants/SOPs clean
    second = bootstrap_production.bootstrap_production(
        admin_email="director@glenmarieproperties.com",
        admin_password="Gl3nmarie!Prod#2026X",
    )
    assert second["created_admin"] is False

    with closing(sqlite3.connect(str(config.get_db_path()))) as con:
        assert con.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1
        assert con.execute("SELECT COUNT(*) FROM properties").fetchone()[0] == 0
        assert con.execute("SELECT COUNT(*) FROM tenants").fetchone()[0] == 0
        assert con.execute("SELECT COUNT(*) FROM leases").fetchone()[0] == 0
        assert con.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 0
        assert con.execute("SELECT COUNT(*) FROM workspaces").fetchone()[0] >= 5


def test_hourly_backup_and_bare_metal_restore_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    data_dir = tmp_path / "DrData"
    monkeypatch.setenv("KEYRA_DATA_DIR", str(data_dir))
    monkeypatch.setenv("KEYRA_MODE", "production")
    monkeypatch.setenv("KEYRA_BACKUP_SCHEDULER", "0")
    monkeypatch.setenv("KEYRA_DISABLE_OLLAMA", "1")
    monkeypatch.delenv("KEYRA_BOOTSTRAP_ADMIN_PASSWORD", raising=False)

    res0 = bootstrap_production.bootstrap_production(
        admin_email="ops.admin@glenmarieproperties.com",
        admin_password="OpsProd!Backup#2026",
    )
    assert res0["created_admin"] is True

    # Insert a sentinel workspace post to survive backup/restore
    with closing(sqlite3.connect(str(config.get_db_path()))) as con:
        ws_id = con.execute("SELECT id FROM workspaces LIMIT 1").fetchone()[0]
        uid = con.execute("SELECT id FROM users LIMIT 1").fetchone()[0]
        con.execute(
            "INSERT INTO workspace_posts(workspace_id, author_id, title, body, created_at) VALUES (?, ?, ?, ?, ?)",
            (ws_id, uid, "DR Sentinel", "Must survive restore", 1700000000.0),
        )
        con.commit()

    bkp = hourly_backup.run_hourly_backup()
    assert bkp["ok"] is True
    assert bkp["verification"]["valid"] is True

    verify = hourly_backup.run_hourly_backup(verify_only=True)
    assert verify["ok"] is True
    assert verify["verify_only"] is True

    # Simulate accidental deletion in live DB
    with closing(sqlite3.connect(str(config.get_db_path()))) as con:
        con.execute("DELETE FROM workspace_posts")
        con.commit()
        assert con.execute("SELECT COUNT(*) FROM workspace_posts").fetchone()[0] == 0

    restored = restore_data.restore_backup(latest=True)
    assert restored["ok"] is True
    assert restored["integrity_check"] == "ok"
    assert restored["safety_backup"] is not None

    with closing(sqlite3.connect(str(config.get_db_path()))) as con:
        titles = [r[0] for r in con.execute("SELECT title FROM workspace_posts").fetchall()]
        assert "DR Sentinel" in titles


def test_env_aliases_for_ms_sso_and_telegram(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("KEYRA_AZURE_TENANT_ID", raising=False)
    monkeypatch.delenv("KEYRA_AZURE_CLIENT_ID", raising=False)
    monkeypatch.delenv("KEYRA_AZURE_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("KEYRA_TELEGRAM_ADMIN_CHAT_IDS", raising=False)

    monkeypatch.setenv("KEYRA_MS_TENANT_ID", "ms-tenant-alias")
    monkeypatch.setenv("KEYRA_MS_CLIENT_ID", "ms-client-alias")
    monkeypatch.setenv("KEYRA_MS_CLIENT_SECRET", "ms-secret-should-not-leak")
    monkeypatch.setenv("KEYRA_TELEGRAM_BOT_TOKEN", "bot123")
    monkeypatch.setenv("KEYRA_TELEGRAM_ADMIN_CHAT_ID", "99887766")

    sso_cfg = config.get_microsoft_sso_config()
    assert sso_cfg["configured"] is True
    assert sso_cfg["tenant_id"] == "ms-tenant-alias"
    assert sso_cfg["client_id"] == "ms-client-alias"
    assert "ms-secret-should-not-leak" not in str(sso_cfg)
    assert config.get_microsoft_sso_secret() == "ms-secret-should-not-leak"

    tg_cfg = config.get_telegram_config()
    assert tg_cfg["configured"] is True
    assert tg_cfg["chat_ids"] == ["99887766"]
