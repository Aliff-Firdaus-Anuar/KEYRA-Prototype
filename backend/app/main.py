"""PAC · KEYRA Prototype — FastAPI application entry point."""
from __future__ import annotations

import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import config
from db.connection import session
from db.schema import init_db
from routes import admin_users, analytics, approvals, auth, copilot, finance, identity, leasing, maintenance, operations, portal, portfolio, reports, system_ops, tasks, training, war_room, workspaces
from routes.deps import client_ip
from services import automation_service, backup_service, security_middleware
from services.errors import AppError
from services.rag import ollama_client
from services.request_guard import BodySizeLimitMiddleware
from tools import bootstrap_production, seed_demo


_PREFLIGHT_TTL_SECONDS = 30.0
_PREFLIGHT_CACHE: dict = {"at": 0.0, "value": None, "key": ""}


def _preflight(*, force: bool = False) -> dict:
    """Operational readiness checks: data-dir writability, DB integrity and local Ollama availability.

    `PRAGMA integrity_check` reads the whole database, so the result is cached briefly. An uptime
    monitor polling every few seconds must not turn into a disk-thrashing workload.
    """
    cache_key = str(config.get_data_root())
    cached = _PREFLIGHT_CACHE
    if (
        not force
        and cached["value"] is not None
        and cached["key"] == cache_key
        and (time.monotonic() - cached["at"]) < _PREFLIGHT_TTL_SECONDS
    ):
        return dict(cached["value"])

    checks: dict = {"data_dir_writable": False, "db_integrity": "unknown", "ollama_online": False, "models": []}
    root = config.ensure_storage()
    try:
        probe = root / ".write-probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        checks["data_dir_writable"] = True
    except OSError:
        checks["data_dir_writable"] = False
    try:
        with session() as con:
            checks["db_integrity"] = str(con.execute("PRAGMA integrity_check").fetchone()[0])
    except Exception:
        checks["db_integrity"] = "error"
    checks["ollama_online"] = ollama_client.is_up(timeout=0.6)
    if checks["ollama_online"]:
        checks["models"] = ollama_client.list_models(timeout=0.6)

    _PREFLIGHT_CACHE.update({"at": time.monotonic(), "value": dict(checks), "key": cache_key})
    return checks


def _enforce_strict_startup(checks: dict) -> None:
    """Fail fast on a broken production host when KEYRA_STRICT_STARTUP=1."""
    if os.environ.get("KEYRA_STRICT_STARTUP", "0").strip() != "1":
        return
    problems: list[str] = []
    if not checks["data_dir_writable"]:
        problems.append(f"data directory is not writable ({config.get_data_root()})")
    if checks["db_integrity"] != "ok":
        problems.append(f"SQLite integrity_check returned '{checks['db_integrity']}'")
    if not checks["ollama_online"]:
        problems.append("local Ollama is unreachable (127.0.0.1:11434)")
    if problems:
        raise RuntimeError("KEYRA strict startup failed: " + "; ".join(problems))


@asynccontextmanager
async def lifespan(_: FastAPI):
    config.ensure_storage()
    init_db()
    _enforce_strict_startup(_preflight(force=True))
    if config.is_production_mode():
        bootstrap_production.bootstrap_production()
    else:
        # Demo/local mode: the primary admin always bootstraps so a clean DB is sign-in ready.
        # Demo business data is seeded ONLY on explicit opt-in (KEYRA_AUTO_SEED=1: tests/local evaluation).
        if os.environ.get("KEYRA_AUTO_SEED", "0").strip() == "1":
            seed_demo.seed_if_empty()
        seed_demo.ensure_primary_admin()
        seed_demo.ensure_test_user()
    backup_service.start_hourly_scheduler()
    automation_service.start_scheduler()
    try:
        yield
    finally:
        automation_service.stop_scheduler()
        backup_service.stop_hourly_scheduler()


app = FastAPI(
    title="PAC · KEYRA Prototype",
    version="3.0.0",
    lifespan=lifespan,
    # Interactive API docs reveal the full attack surface, so they are dev-only.
    docs_url=None if config.is_production_mode() else "/docs",
    redoc_url=None if config.is_production_mode() else "/redoc",
    openapi_url=None if config.is_production_mode() else "/openapi.json",
)

# Registered before the rate-limiting middleware so rate limits stay outermost, while still
# rejecting oversized bodies before Starlette buffers them.
app.add_middleware(BodySizeLimitMiddleware)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    ip = client_ip(request)
    allowed, retry_after = security_middleware.evaluate_request_rate_limit(request.url.path, request.method, ip)
    if not allowed:
        return JSONResponse(
            status_code=429,
            content={"detail": "Too many requests. Please slow down.", "code": "RATE_LIMITED"},
            headers={"Retry-After": str(retry_after)},
        )

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), geolocation=(), payment=(), usb=(), microphone=(self)"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    if request.url.path.startswith("/api/") and "cache-control" not in response.headers:
        response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; font-src 'self' data:; connect-src 'self';"
    )
    if (
        config.is_production_mode()
        or request.headers.get("x-forwarded-proto", "").lower() == "https"
        or request.url.scheme == "https"
    ):
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


@app.exception_handler(AppError)
async def app_error_handler(_: Request, exc: AppError):
    return JSONResponse(status_code=exc.status, content={"detail": exc.message, "code": exc.code})


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "version": "3.0.0", "phase": 5, "mode": config.get_app_mode()}


@app.get("/api/health/ready")
def health_ready() -> JSONResponse:
    """Content-free readiness probe for the reverse proxy / Task Scheduler watchdog."""
    checks = _preflight()
    ready = checks["data_dir_writable"] and checks["db_integrity"] == "ok"
    return JSONResponse(
        status_code=200 if ready else 503,
        content={
            "status": "ready" if ready else "degraded",
            "db": checks["db_integrity"],
            "data_dir": "ok" if checks["data_dir_writable"] else "unwritable",
            "ollama": "online" if checks["ollama_online"] else "offline",
        },
    )


app.include_router(auth.router)
app.include_router(admin_users.router)
app.include_router(portfolio.router)
app.include_router(leasing.router)
app.include_router(maintenance.router)
app.include_router(operations.router)
app.include_router(finance.router)
app.include_router(approvals.router)
app.include_router(reports.router)
app.include_router(copilot.router)
app.include_router(portal.router)
app.include_router(system_ops.router)
app.include_router(workspaces.router)
app.include_router(analytics.router)
app.include_router(war_room.router)
app.include_router(training.router)
app.include_router(tasks.router)
app.include_router(identity.router)

_dist = config.get_frontend_dist()
if (_dist / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=str(_dist / "assets")), name="assets")


@app.get("/{full_path:path}", include_in_schema=False)
def spa_fallback(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API endpoint not found.")
    if config.is_production_mode() and full_path.split("/", 1)[0] in {"docs", "redoc", "openapi.json"}:
        raise HTTPException(status_code=404, detail="Not found.")
    dist_dir: Path = config.get_frontend_dist()
    if dist_dir.is_dir():
        candidate = (dist_dir / full_path).resolve()
        if full_path and candidate.is_file() and dist_dir.resolve() in candidate.parents:
            return FileResponse(candidate)
        index_file = dist_dir / "index.html"
        if index_file.is_file():
            return FileResponse(index_file)
    return JSONResponse(
        status_code=200,
        content={"message": "KEYRA V3 API is running. Build frontend/dist to serve the web UI."},
    )
