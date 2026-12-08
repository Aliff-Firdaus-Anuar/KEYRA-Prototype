"""Deployment readiness tests: proxy-aware rate limiting, readiness probe, strict startup, and the go-live preflight tool."""
from __future__ import annotations

import io
import json
from contextlib import redirect_stdout

import pytest
from starlette.requests import Request

from routes.deps import client_ip
from tools import preflight_deploy


def _request(peer: str, headers: dict[str, str] | None = None) -> Request:
    raw = [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in (headers or {}).items()]
    return Request({"type": "http", "method": "GET", "path": "/", "headers": raw, "client": (peer, 40000)})


def test_client_ip_trusts_forwarded_header_only_from_loopback_proxy():
    # Behind Caddy/Nginx the peer is loopback and the proxy overwrites X-Forwarded-For.
    assert client_ip(_request("127.0.0.1", {"X-Forwarded-For": "203.0.113.9"})) == "203.0.113.9"
    assert client_ip(_request("::1", {"X-Real-IP": "198.51.100.4"})) == "198.51.100.4"

    # A direct (non-proxy) caller must never be able to spoof its rate-limit bucket.
    assert client_ip(_request("10.1.2.3", {"X-Forwarded-For": "1.1.1.1"})) == "10.1.2.3"

    # Falls back to the socket peer when the proxy sends nothing usable.
    assert client_ip(_request("127.0.0.1")) == "127.0.0.1"


def test_health_ready_endpoint_reports_db_and_storage(client):
    res = client.get("/api/health/ready")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "ready"
    assert body["db"] == "ok"
    assert body["data_dir"] == "ok"
    assert body["ollama"] in {"online", "offline"}

    plain = client.get("/api/health").json()
    assert plain["status"] == "ok"
    assert plain["mode"] in {"demo", "production"}


def test_strict_startup_refuses_to_boot_a_broken_host(monkeypatch: pytest.MonkeyPatch):
    import main

    broken = {"data_dir_writable": False, "db_integrity": "error", "ollama_online": False, "models": []}
    monkeypatch.setenv("KEYRA_STRICT_STARTUP", "1")
    with pytest.raises(RuntimeError) as exc:
        main._enforce_strict_startup(broken)
    message = str(exc.value)
    assert "data directory is not writable" in message
    assert "integrity_check" in message
    assert "Ollama" in message

    # Default behaviour stays forgiving so a laptop can still run in demo mode.
    monkeypatch.setenv("KEYRA_STRICT_STARTUP", "0")
    main._enforce_strict_startup(broken)

    monkeypatch.setenv("KEYRA_STRICT_STARTUP", "1")
    main._enforce_strict_startup(
        {"data_dir_writable": True, "db_integrity": "ok", "ollama_online": True, "models": ["qwen3:8b"]}
    )


def _run_preflight(monkeypatch: pytest.MonkeyPatch, data_dir, *, env_loaded: bool = False) -> tuple[int, dict]:
    monkeypatch.setenv("KEYRA_DATA_DIR", str(data_dir))
    monkeypatch.setattr(preflight_deploy, "_load_env_file", lambda _root: env_loaded)
    monkeypatch.setattr("services.rag.ollama_client.is_up", lambda timeout=0.6: True)
    monkeypatch.setattr("services.rag.ollama_client.list_models", lambda timeout=0.6: ["qwen3:8b", "bge-m3"])
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = preflight_deploy.main(["--json"])
    return code, json.loads(buf.getvalue())


def _statuses(payload: dict) -> dict[str, str]:
    return {row["check"]: row["status"] for row in payload["rows"]}


def test_preflight_blocks_demo_mode_and_never_echoes_secrets(monkeypatch: pytest.MonkeyPatch, tmp_path):
    secret = "Sup3rSecretBoot!2026"
    monkeypatch.setenv("KEYRA_MODE", "demo")
    monkeypatch.setenv("KEYRA_AUTO_SEED", "1")
    monkeypatch.setenv("KEYRA_BOOTSTRAP_ADMIN_PASSWORD", secret)

    code, payload = _run_preflight(monkeypatch, tmp_path / "Data")
    statuses = _statuses(payload)

    assert code == 1
    assert statuses["runtime mode"] == "FAIL"
    assert statuses["demo seeding"] == "FAIL"
    assert statuses["bootstrap admin password"] == "PASS"
    assert payload["failures"] >= 2
    assert secret not in json.dumps(payload)


def test_preflight_passes_a_correctly_configured_production_host(monkeypatch: pytest.MonkeyPatch, tmp_path):
    monkeypatch.setenv("KEYRA_MODE", "production")
    monkeypatch.setenv("KEYRA_AUTO_SEED", "0")
    monkeypatch.setenv("KEYRA_ALLOWED_DOMAIN", "glenmarieproperties.com")
    monkeypatch.setenv("KEYRA_BOOTSTRAP_ADMIN_PASSWORD", "Gl3nmarie!Prod#2026X")
    monkeypatch.setenv("KEYRA_BACKUP_SCHEDULER", "0")

    _code, payload = _run_preflight(monkeypatch, tmp_path / "ProdData", env_loaded=True)
    statuses = _statuses(payload)

    assert statuses["runtime mode"] == "PASS"
    assert statuses["demo seeding"] == "PASS"
    assert statuses["bootstrap admin password"] == "PASS"
    assert statuses["local Ollama"] == "PASS"
    assert statuses["Ollama chat model"] == "PASS"
    assert statuses["Ollama embedding model"] == "PASS"
    assert statuses["data directory"] == "PASS"
    assert statuses["data directory writable"] == "PASS"
    # Disabled scheduler is a warning, never a blocker.
    assert statuses["backup scheduler"] == "WARN"


def test_preflight_rejects_a_data_dir_inside_the_repository(monkeypatch: pytest.MonkeyPatch, tmp_path):
    fake_repo = tmp_path / "KEYRA V3"
    (fake_repo / "frontend" / "dist").mkdir(parents=True)
    inside = fake_repo / "GlenmarieV3Data"
    monkeypatch.setattr(preflight_deploy.config, "REPO_ROOT", fake_repo)
    monkeypatch.setenv("KEYRA_MODE", "production")
    monkeypatch.setenv("KEYRA_AUTO_SEED", "0")
    monkeypatch.setenv("KEYRA_BOOTSTRAP_ADMIN_PASSWORD", "Gl3nmarie!Prod#2026X")
    monkeypatch.delenv("KEYRA_BACKUP_SCHEDULER", raising=False)
    monkeypatch.setenv("KEYRA_DATA_DIR", str(inside))

    _code, payload = _run_preflight(monkeypatch, inside, env_loaded=True)
    statuses = _statuses(payload)

    assert statuses["data directory"] == "FAIL"
    assert "inside the git repository" in json.dumps(payload)


def test_body_limit_is_raised_only_for_bulk_ingestion():
    from services.request_guard import limit_for

    assert limit_for("/api/documents/bulk") == 512 * 1024 * 1024
    assert limit_for("/api/documents/bulk") > limit_for("/api/finance/ledger")
    assert limit_for("/api/training/learn-policy") == 64 * 1024 * 1024
    assert limit_for("/api/finance/ledger") == 16 * 1024 * 1024
    # A prefix match must not leak the bulk allowance to unrelated document routes.
    assert limit_for("/api/documents/ingestion-jobs") == 64 * 1024 * 1024


def _asgi_call(middleware, path: str, headers: list[tuple[bytes, bytes]], chunks: list[bytes]) -> list[dict]:
    import asyncio

    sent: list[dict] = []
    pending = list(chunks)

    async def receive() -> dict:
        if pending:
            body = pending.pop(0)
            return {"type": "http.request", "body": body, "more_body": bool(pending)}
        return {"type": "http.disconnect"}

    async def send(message: dict) -> None:
        sent.append(message)

    async def app(scope, rcv, snd):
        while True:
            message = await rcv()
            if message["type"] == "http.disconnect":
                break
            if not message.get("more_body"):
                break
        await snd({"type": "http.response.start", "status": 200, "headers": []})
        await snd({"type": "http.response.body", "body": b"ok", "more_body": False})

    scope = {"type": "http", "method": "POST", "path": path, "headers": headers, "client": ("127.0.0.1", 1234)}
    asyncio.run(middleware(app)(scope, receive, send))
    return sent


def test_oversized_declared_body_is_rejected_before_buffering():
    from services.request_guard import BodySizeLimitMiddleware

    sent = _asgi_call(
        BodySizeLimitMiddleware,
        "/api/documents/bulk",
        [(b"content-length", str(513 * 1024 * 1024).encode()), (b"content-type", b"multipart/form-data")],
        [b""],
    )
    assert sent[0]["status"] == 413
    assert b"PAYLOAD_TOO_LARGE" in sent[1]["body"]


def test_chunked_body_without_content_length_is_cut_off_mid_stream(monkeypatch):
    from services import request_guard

    monkeypatch.setattr(request_guard, "_LIMITS", (("/api/tiny", 16),))
    sent = _asgi_call(request_guard.BodySizeLimitMiddleware, "/api/tiny", [], [b"x" * 16, b"y"])
    assert sent[0]["status"] == 413
    assert b"PAYLOAD_TOO_LARGE" in sent[1]["body"]


def test_normal_sized_upload_passes_through():
    from services.request_guard import BodySizeLimitMiddleware

    sent = _asgi_call(
        BodySizeLimitMiddleware,
        "/api/documents/bulk",
        [(b"content-length", b"2048")],
        [b"x" * 2048],
    )
    assert sent[0]["status"] == 200
    assert sent[-1]["body"] == b"ok"


def test_is_secure_request_detects_tls_terminated_at_the_proxy():
    from routes.deps import is_secure_request

    assert is_secure_request(_request("127.0.0.1", {"X-Forwarded-Proto": "https"})) is True
    assert is_secure_request(_request("10.0.0.5", {"X-Forwarded-Proto": "http"})) is False


def test_login_sets_secure_session_cookie_behind_https_proxy(client):
    res = client.post(
        "/api/auth/login",
        json={"email": "admin@glenmarieproperties.com", "password": "Glenmarie#2026"},
        headers={"X-Forwarded-Proto": "https"},
    )
    assert res.status_code == 200, res.text
    cookies = res.headers.get_list("set-cookie")
    session = next(c for c in cookies if c.startswith("keyra_v3_session="))
    assert "Secure" in session
    assert "HttpOnly" in session
    csrf = next(c for c in cookies if c.startswith("keyra_v3_csrf="))
    assert "Secure" in csrf
    assert "HttpOnly" not in csrf


def test_readiness_checks_are_cached_between_polls(client, monkeypatch):
    import main

    calls = {"n": 0}

    def counting_is_up(timeout: float = 0.6) -> bool:
        calls["n"] += 1
        return True

    monkeypatch.setattr(main.ollama_client, "is_up", counting_is_up)
    monkeypatch.setattr(main.ollama_client, "list_models", lambda timeout=0.6: ["qwen3:8b", "bge-m3"])

    main._PREFLIGHT_CACHE.update({"at": 0.0, "value": None, "key": ""})
    first = main._preflight(force=True)
    second = main._preflight()

    assert calls["n"] == 1
    assert first == second
    # A monitor hammering /api/health/ready must not re-run integrity_check or hit Ollama each time.
    assert client.get("/api/health/ready").status_code == 200
    assert client.get("/api/health/ready").status_code == 200
    assert calls["n"] == 1


def test_bulk_uncompressed_ceiling_is_operator_tunable_and_clamped(monkeypatch: pytest.MonkeyPatch):
    from services.rag import bulk_ingest_service as bulk

    monkeypatch.delenv("KEYRA_BULK_UNCOMPRESSED_MB", raising=False)
    assert bulk.max_uncompressed_bytes() == 600 * 1024 * 1024

    monkeypatch.setenv("KEYRA_BULK_UNCOMPRESSED_MB", "1200")
    assert bulk.max_uncompressed_bytes() == 1200 * 1024 * 1024

    # Never allow an operator to disable the bomb guard by mistake.
    monkeypatch.setenv("KEYRA_BULK_UNCOMPRESSED_MB", "1")
    assert bulk.max_uncompressed_bytes() == 50 * 1024 * 1024
    monkeypatch.setenv("KEYRA_BULK_UNCOMPRESSED_MB", "99999")
    assert bulk.max_uncompressed_bytes() == 4096 * 1024 * 1024
    monkeypatch.setenv("KEYRA_BULK_UNCOMPRESSED_MB", "lots")
    assert bulk.max_uncompressed_bytes() == 600 * 1024 * 1024




