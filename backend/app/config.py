"""Runtime path and environment configuration for KEYRA V3."""
from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
APP_DIR = BACKEND_DIR / "app"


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


def get_allowed_domain() -> str:
    return os.environ.get("KEYRA_ALLOWED_DOMAIN", "glenmarieproperties.com").strip().lower()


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
    raw_ids = os.environ.get("KEYRA_TELEGRAM_ADMIN_CHAT_IDS", "").strip()
    chat_ids = [cid.strip() for cid in raw_ids.split(",") if cid.strip()]
    return {
        "configured": bool(token and chat_ids),
        "bot_token": token,
        "chat_ids": chat_ids,
    }


def get_microsoft_sso_config() -> dict:
    tenant_id = os.environ.get("KEYRA_AZURE_TENANT_ID", "").strip()
    client_id = os.environ.get("KEYRA_AZURE_CLIENT_ID", "").strip()
    return {
        "configured": bool(tenant_id and client_id),
        "tenant_id": tenant_id,
        "client_id": client_id,
        "allowed_domain": get_allowed_domain(),
        "mode": "entra_live" if (tenant_id and client_id) else "ics_and_domain_ready",
    }
