"""Content-free structured application logging.

Every line is one JSON object written to ``<KEYRA_DATA_DIR>/logs/app.jsonl`` with
5 MB rotation. The rule that shapes this module: **no business content, ever**.

Logged: timestamps, levels, event names, HTTP method, route template (not the
filled URL), status code, duration, caller IP, actor id and role, exception type.

Never logged: request or response bodies, query strings, prompts, RAG passages,
document text, transcripts, emails, NRICs, SSM numbers, bank accounts, tokens.

Anything that slips through as a free-form string is still run through
:func:`_redact`, which masks emails and 6+ digit runs, so a caller mistake cannot
turn the log into a PII store.
"""
from __future__ import annotations

import json
import logging
import os
import re
import sys
import threading
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

import config

_LOGGER_NAME = "keyra.app"
_MAX_BYTES = 5 * 1024 * 1024
_BACKUP_COUNT = 5
_MAX_VALUE_CHARS = 200

_LOCK = threading.Lock()
_STATE: dict = {"path": None, "ok": False, "error": "", "logger": None}

# Field names that must never reach the log, matched case-insensitively as substrings.
_DENY_TOKENS = (
    "password",
    "passwd",
    "token",
    "secret",
    "api_key",
    "apikey",
    "authorization",
    "cookie",
    "body",
    "payload",
    "query",
    "prompt",
    "transcript",
    "passage",
    "content",
    "email",
    "nric",
    "ic_no",
    "ssm",
    "bank",
    "account_no",
    "phone",
    "address",
)

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_LONG_DIGITS_RE = re.compile(r"\d{6,}")


def _redact(value: object) -> object:
    """Mask emails and long digit runs inside any free-form string."""
    if isinstance(value, str):
        masked = _EMAIL_RE.sub("[email]", value)
        masked = _LONG_DIGITS_RE.sub("[digits]", masked)
        return masked[:_MAX_VALUE_CHARS]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return _redact(str(value))


def _sanitize(fields: dict) -> dict:
    clean: dict = {}
    for key, value in fields.items():
        lowered = str(key).lower()
        clean[str(key)[:60]] = "[redacted]" if any(t in lowered for t in _DENY_TOKENS) else _redact(value)
    return clean


def _resolve_log_dir() -> Path:
    override = os.environ.get("KEYRA_LOG_DIR", "").strip()
    if override:
        return Path(override)
    return config.get_data_root() / "logs"


def _level() -> int:
    raw = os.environ.get("KEYRA_LOG_LEVEL", "INFO").strip().upper()
    return getattr(logging, raw, logging.INFO)


def _logger() -> logging.Logger:
    """Return the app logger, attaching a rotating handler for the current data root.

    Reconfiguration is required because tests and the deployment tooling point
    ``KEYRA_DATA_DIR`` at different roots inside one process.
    """
    target = _resolve_log_dir() / "app.jsonl"
    with _LOCK:
        logger = _STATE["logger"]
        if logger is None:
            logger = logging.getLogger(_LOGGER_NAME)
            logger.setLevel(_level())
            logger.propagate = False
            _STATE["logger"] = logger

        if _STATE["ok"] and _STATE["path"] == str(target):
            return logger

        if os.environ.get("KEYRA_DISABLE_APP_LOG", "0").strip() == "1":
            _STATE.update({"path": str(target), "ok": False, "error": "disabled by KEYRA_DISABLE_APP_LOG"})
            return logger

        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()

        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            handler = RotatingFileHandler(
                target, maxBytes=_MAX_BYTES, backupCount=_BACKUP_COUNT, encoding="utf-8"
            )
            handler.setFormatter(logging.Formatter("%(message)s"))
            logger.addHandler(handler)
            _STATE.update({"path": str(target), "ok": True, "error": ""})
        except OSError as exc:
            # A read-only data directory must never crash the app; degrade to stderr
            # and let preflight report the problem.
            fallback = logging.StreamHandler(sys.stderr)
            fallback.setFormatter(logging.Formatter("%(message)s"))
            logger.addHandler(fallback)
            _STATE.update({"path": str(target), "ok": False, "error": type(exc).__name__})
        return logger


def log_event(event: str, level: str = "info", **fields) -> None:
    """Write one structured line. ``event`` is a stable machine-readable name."""
    payload = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "level": level,
        "event": event,
    }
    payload.update(_sanitize(fields))
    # Include request_id from observability contextvar if available
    try:
        from observability import get_request_id
        rid = get_request_id()
        if rid and rid != "-":
            payload["request_id"] = rid
    except Exception:
        pass
    try:
        _logger().log(getattr(logging, level.upper(), logging.INFO), json.dumps(payload, ensure_ascii=False))
    except Exception:  # pragma: no cover - logging must never take the app down
        pass


def log_exception(exc: BaseException, event: str = "unhandled_exception", **fields) -> None:
    """Log an exception's type and a redacted message, never a full traceback body."""
    log_event(
        event,
        level="error",
        error_type=type(exc).__name__,
        error_hint=_redact(str(exc)),
        **fields,
    )


def status() -> dict:
    """Report handler health for preflight and ``/api/health/ready``."""
    target = _resolve_log_dir() / "app.jsonl"
    _logger()
    return {
        "path": str(target),
        "ok": bool(_STATE["ok"]),
        "error": _STATE["error"],
        "exists": target.is_file(),
    }


def reset() -> None:
    """Drop the attached handler. Test helper only."""
    with _LOCK:
        logger = _STATE["logger"]
        if logger is not None:
            logger.propagate = False
            for handler in list(logger.handlers):
                logger.removeHandler(handler)
                handler.close()
        _STATE.update({"path": None, "ok": False, "error": "", "logger": None})
