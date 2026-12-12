"""Structured application logging: JSON lines, PII redaction, content-free request logs."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from conftest import login_as


def _lines(path: Path) -> list[dict]:
    assert path.is_file(), f"missing log file {path}"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_event_line_is_json_and_redacts_pii(tmp_path, monkeypatch):
    from services import app_logging

    data_dir = tmp_path / "LoggedData"
    monkeypatch.setenv("KEYRA_DATA_DIR", str(data_dir))
    app_logging.reset()

    app_logging.log_event(
        "probe",
        note="tenant ahmad@example.com nric 900101015533",
        password="SuperSecret1",
        duration_ms=12.5,
    )

    lines = _lines(data_dir / "logs" / "app.jsonl")
    assert len(lines) == 1
    entry = lines[0]
    assert entry["event"] == "probe"
    assert entry["level"] == "info"
    assert entry["ts"].endswith("+00:00")
    assert entry["duration_ms"] == 12.5
    assert entry["note"] == "tenant [email] nric [digits]"
    assert entry["password"] == "[redacted]"
    assert "SuperSecret1" not in (data_dir / "logs" / "app.jsonl").read_text(encoding="utf-8")
    assert app_logging.status()["ok"] is True


def test_request_log_uses_route_template_and_never_the_raw_url(client: TestClient, tmp_path):
    login_as(client, "pmo@glenmarieproperties.com")
    # An unknown query parameter is ignored by FastAPI, so the call still returns data
    # while proving the URL (and anything a user typed into it) never reaches the log.
    units = client.get("/api/units?zzz=secret-tenant-name").json()["units"]
    assert units
    unit_id = units[0]["id"]
    assert client.get(f"/api/units/{unit_id}/360").status_code == 200

    log_path = tmp_path / "GlenmarieV3Data" / "logs" / "app.jsonl"
    entries = [entry for entry in _lines(log_path) if entry["event"] == "http_request"]
    assert entries, "no http_request lines were written"

    routes = {entry["route"] for entry in entries}
    assert "/api/units" in routes
    assert "/api/units/{unit_id}/360" in routes

    # The query string and the concrete id must never reach the log.
    raw = log_path.read_text(encoding="utf-8")
    assert "secret-tenant-name" not in raw
    assert f"/api/units/{unit_id}" not in raw

    detail = next(entry for entry in entries if entry["route"] == "/api/units")
    assert detail["status"] == 200
    assert detail["method"] == "GET"
    assert detail["actor_role"] == "pmo_manager"
    assert isinstance(detail["duration_ms"], (int, float))
    assert "email" not in detail and "query" not in detail


def test_login_failure_is_logged_without_credentials(client: TestClient, tmp_path):
    client.post(
        "/api/auth/login",
        json={"email": "nobody@glenmarieproperties.com", "password": "WrongPassword123"},
    )
    raw = (tmp_path / "GlenmarieV3Data" / "logs" / "app.jsonl").read_text(encoding="utf-8")
    assert "WrongPassword123" not in raw
    assert "nobody@glenmarieproperties.com" not in raw


def test_request_id_header_matches_log_line(client: TestClient, tmp_path):
    res = client.get("/api/auth/me")
    assert res.status_code == 401
    request_id = res.headers.get("x-request-id", "")
    assert len(request_id) == 16

    log_path = tmp_path / "GlenmarieV3Data" / "logs" / "app.jsonl"
    matches = [entry for entry in _lines(log_path) if entry.get("request_id") == request_id]
    assert matches, "request id did not appear in the log"
    assert matches[0]["route"] == "/api/auth/me"
    assert matches[0]["status"] == 401


def test_readiness_reports_logging_health(client: TestClient):
    res = client.get("/api/health/ready")
    assert res.status_code == 200
    body = res.json()
    assert body["logging"] == "ok"
    assert body["status"] == "ready"
