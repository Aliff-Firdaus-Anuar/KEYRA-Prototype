"""Shared isolated pytest fixtures for KEYRA V3 Phase 1 tests."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

APP_DIR = Path(__file__).resolve().parents[1] / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    data_dir = tmp_path / "GlenmarieV3Data"
    monkeypatch.setenv("KEYRA_DATA_DIR", str(data_dir))
    monkeypatch.setenv("KEYRA_AUTO_SEED", "1")
    monkeypatch.setenv("KEYRA_DEMO_PASSWORD", "Glenmarie#2026")
    monkeypatch.setenv("KEYRA_DISABLE_OLLAMA", "1")
    monkeypatch.setenv("KEYRA_BACKUP_SCHEDULER", "0")
    monkeypatch.setenv("KEYRA_AUTOMATION_SCHEDULER", "0")
    monkeypatch.setenv("KEYRA_DISABLE_RATE_LIMIT", "1")
    monkeypatch.setenv("KEYRA_ENABLE_TEST_USER", "1")

    import main  # noqa: E402
    with TestClient(main.app) as tc:
        yield tc


def login_as(client: TestClient, email: str, password: str = "Glenmarie#2026") -> dict:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    csrf = client.cookies.get("keyra_v3_csrf", "")
    client.headers.update({"X-CSRF-Token": csrf})
    return res.json()["user"]
