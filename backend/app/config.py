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
