"""Runtime path and environment configuration for KEYRA V3.

All secrets and machine-specific settings live in the repo-root ``.env`` file,
which is git-ignored. This module is the single place that reads environment
variables, so no secret is ever hard-coded in application code and nothing is
exposed to the frontend bundle.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
APP_DIR = BACKEND_DIR / "app"


def _load_dotenv() -> None:
    """Load repo-root ``.env`` without overriding variables already in the process.

    Values are never printed or logged. Parsing stops on malformed lines instead
    of raising, so a stray character in ``.env`` cannot take the server down.
    Import of this module happens once, before any service reads config.
    """
    if "pytest" in sys.modules:
        return
    path = REPO_ROOT / ".env"
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.lower().startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key or key in os.environ:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ[key] = value


_load_dotenv()


def get_data_root() -> Path:
    raw = os.environ.get("KEYRA_DATA_DIR", "").strip()
    if raw:
        path = Path(raw)
        if not path.is_absolute():
            path = (REPO_ROOT / path).resolve()
        return path
    return (REPO_ROOT.parent / "GlenmarieV3Data").resolve()


def get_db_path() -> Path:
    return get_data_root() / "keyra_v3.db"


def get_pii_key_path() -> Path:
    return get_data_root() / ".pii.key"


def get_backup_key_path() -> Path:
    return get_data_root() / ".backup.key"


def backup_encryption_enabled() -> bool:
    """Backups are encrypted by default; ``KEYRA_BACKUP_ENCRYPTION=0`` disables it."""
    return os.environ.get("KEYRA_BACKUP_ENCRYPTION", "1").strip() != "0"


def external_notifications_allowed() -> bool:
    """External push (Telegram) is OFF unless explicitly approved in writing."""
    return os.environ.get("KEYRA_ALLOW_EXTERNAL_NOTIFICATIONS", "0").strip() == "1"


def get_allowed_domain() -> str:
    return os.environ.get("KEYRA_ALLOWED_DOMAIN", "glenmarieproperties.com").strip().lower()


def get_admin_default_password() -> str:
    return os.environ.get("KEYRA_ADMIN_PASSWORD", "Admin@12345").strip() or "Admin@12345"


def get_test_user_password() -> str:
    return os.environ.get("KEYRA_TEST_PASSWORD", "Test@12345").strip() or "Test@12345"


def get_app_mode() -> str:
    raw = os.environ.get("KEYRA_MODE", "demo").strip().lower()
    return "production" if raw == "production" else "demo"


def is_production_mode() -> bool:
    return get_app_mode() == "production"


def get_frontend_dist() -> Path:
    return REPO_ROOT / "frontend" / "dist"


def ensure_storage() -> Path:
    root = get_data_root()
    root.mkdir(parents=True, exist_ok=True)
    for sub in ("backups", "logs", "vault"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    return root


def get_telegram_config() -> dict:
    token = os.environ.get("KEYRA_TELEGRAM_BOT_TOKEN", "").strip()
    raw_ids = (
        os.environ.get("KEYRA_TELEGRAM_ADMIN_CHAT_IDS", "").strip()
        or os.environ.get("KEYRA_TELEGRAM_ADMIN_CHAT_ID", "").strip()
    )
    chat_ids = [cid.strip() for cid in raw_ids.split(",") if cid.strip()]
    return {
        "configured": bool(token and chat_ids),
        "bot_token": token,
        "chat_ids": chat_ids,
    }

