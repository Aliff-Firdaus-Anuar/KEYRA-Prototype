"""KEYRA V3 — FastAPI application entry point."""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import config
from db.schema import init_db
from routes import admin_users, analytics, approvals, auth, copilot, finance, identity, leasing, maintenance, operations, portal, portfolio, reports, system_ops, tasks, training, war_room, workspaces
from services import backup_service
from services.errors import AppError
from tools import bootstrap_production, seed_demo


@asynccontextmanager
async def lifespan(_: FastAPI):
    config.ensure_storage()
    init_db()
    if config.is_production_mode():
        bootstrap_production.bootstrap_production()
    elif os.environ.get("KEYRA_AUTO_SEED", "1") == "1":
        seed_demo.seed_if_empty()
        seed_demo.ensure_primary_admin()
        seed_demo.ensure_test_user()
    backup_service.start_hourly_scheduler()
    try:
        yield
    finally:
        backup_service.stop_hourly_scheduler()


app = FastAPI(title="KEYRA V3 — Glenmarie Property Operating System", version="3.0.0", lifespan=lifespan)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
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
