"""Encrypted backup, file coverage, restore roundtrip, and external-notification gates."""
from __future__ import annotations

from pathlib import Path

import pytest

import config
from services import backup_service, telegram_service
from tools import bootstrap_production, hourly_backup, restore_data


def _prepare(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, encrypt: bool = True) -> None:
    monkeypatch.setenv("KEYRA_DATA_DIR", str(tmp_path / "DrData"))
    monkeypatch.setenv("KEYRA_MODE", "production")
    monkeypatch.setenv("KEYRA_BACKUP_SCHEDULER", "0")
    monkeypatch.setenv("KEYRA_DISABLE_OLLAMA", "1")
    monkeypatch.setenv("KEYRA_BACKUP_ENCRYPTION", "1" if encrypt else "0")
    monkeypatch.delenv("KEYRA_BOOTSTRAP_ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("KEYRA_BACKUP_KEY", raising=False)
    res = bootstrap_production.bootstrap_production(
        admin_email="audit.admin@glenmarieproperties.com",
        admin_password="AuditProd!Backup#2026",
    )
    assert res["created_admin"] is True


def _write_documents() -> None:
    root = config.get_data_root()
    (root / "vault").mkdir(parents=True, exist_ok=True)
    (root / "avatars").mkdir(parents=True, exist_ok=True)
    (root / "vault" / "SOP_Deposit_Refund.md").write_text("MARKER-VAULT-CONTENT", encoding="utf-8")
    (root / "avatars" / "user_1.webp").write_bytes(b"MARKER-AVATAR-BYTES")


def test_encrypted_backup_covers_documents_and_restores_them(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _prepare(tmp_path, monkeypatch)
    _write_documents()

    result = hourly_backup.run_hourly_backup()
    assert result["ok"] is True
    assert result["verification"]["valid"] is True
    assert result["verification"]["encrypted"] is True
    assert result["verification"]["file_count"] >= 2
    assert result["verification"]["bad_files"] == []

    archive = config.get_data_root() / "backups" / result["created"]["filename"]
    raw = archive.read_bytes()
    assert raw.startswith(b"KEYRABK1")
    assert b"MARKER-VAULT-CONTENT" not in raw
    assert b"MARKER-AVATAR-BYTES" not in raw
    assert b"SQLite format 3" not in raw

    (config.get_data_root() / "vault" / "SOP_Deposit_Refund.md").unlink()
    (config.get_data_root() / "avatars" / "user_1.webp").unlink()

    restored = restore_data.restore_backup(latest=True)
    assert restored["ok"] is True
    assert restored["encrypted"] is True
    assert restored["files_restored"] >= 2
    assert (config.get_data_root() / "vault" / "SOP_Deposit_Refund.md").read_text(encoding="utf-8") == (
        "MARKER-VAULT-CONTENT"
    )
    assert (config.get_data_root() / "avatars" / "user_1.webp").read_bytes() == b"MARKER-AVATAR-BYTES"


def test_tampered_encrypted_backup_fails_verification(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _prepare(tmp_path, monkeypatch)
    _write_documents()
    result = hourly_backup.run_hourly_backup()
    filename = result["created"]["filename"]

    archive = config.get_data_root() / "backups" / filename
    blob = bytearray(archive.read_bytes())
    blob[-1] ^= 0xFF
    archive.write_bytes(bytes(blob))

    verified = backup_service.verify_backup(filename)
    assert verified["valid"] is False


def test_plaintext_backup_still_verifies_when_encryption_disabled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _prepare(tmp_path, monkeypatch, encrypt=False)
    _write_documents()

    result = hourly_backup.run_hourly_backup()
    assert result["ok"] is True
    assert result["verification"]["valid"] is True
    assert result["verification"]["encrypted"] is False


def test_external_notifications_are_blocked_without_explicit_approval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _prepare(tmp_path, monkeypatch)
    monkeypatch.setenv("KEYRA_TELEGRAM_BOT_TOKEN", "123456789:TEST-TOKEN-NOT-REAL-0000000000000")
    monkeypatch.setenv("KEYRA_TELEGRAM_ADMIN_CHAT_IDS", "111,222")
    monkeypatch.setenv("KEYRA_ALLOW_EXTERNAL_NOTIFICATIONS", "0")

    result = telegram_service.notify_admins("sla_breach", "high", "Unit A-01 leak reported by tenant")
    assert result["delivered"] is False
    assert "blocked by policy" in result["status_note"]
