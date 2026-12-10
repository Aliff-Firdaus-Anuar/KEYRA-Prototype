"""In-memory sliding-window rate limiter for auth, AI chat, and bulk ingestion endpoints."""
from __future__ import annotations

import os
import threading
import time
from collections import deque

_LOCK = threading.Lock()
_WINDOWS: dict[tuple[str, str], deque[float]] = {}

_RULES: tuple[tuple[str, str, int, int], ...] = (
    ("/api/auth/login", "auth", 30, 60),
    ("/api/auth/signup", "auth", 15, 60),
    ("/api/auth/reauth", "auth", 20, 60),
    ("/api/copilot/chat/stream", "copilot", 60, 60),
    ("/api/copilot/chat", "copilot", 60, 60),
    ("/api/documents/bulk", "bulk_upload", 15, 60),
    ("/api/documents", "doc_upload", 120, 60),
    ("/api/copilot/chat-upload", "chat_upload", 60, 60),
    ("/api/identity/me/avatar", "avatar_upload", 20, 60),
    # Policy learning and re-indexing drive real Ollama inference over every clause; letting a
    # single session queue dozens of runs starves interactive chat users.
    ("/api/training/learn-policy", "policy_learning", 3, 60),
    ("/api/training/reindex", "reindex", 2, 300),
    ("/api/training/run-eval", "training_eval", 2, 300),
    ("/api/reports/board-pack.xlsx", "report_export", 20, 60),
    ("/api/reports/board-pack.docx", "report_export", 20, 60),
    ("/api/reports/board-pack.pdf", "report_export", 20, 60),
)


def is_rate_limit_enabled() -> bool:
    return os.environ.get("KEYRA_DISABLE_RATE_LIMIT", "0").strip() != "1"


def reset_rate_limits() -> None:
    with _LOCK:
        _WINDOWS.clear()


def check_rate_limit(bucket: str, client_ip: str, limit: int, window_seconds: int) -> tuple[bool, int]:
    """Return (allowed, retry_after_seconds) for (bucket, client_ip)."""
    now = time.monotonic()
    key = (bucket, client_ip or "unknown")
    cutoff = now - float(window_seconds)
    with _LOCK:
        dq = _WINDOWS.get(key)
        if dq is None:
            dq = deque()
            _WINDOWS[key] = dq
        while dq and dq[0] <= cutoff:
            dq.popleft()
        if len(dq) >= limit:
            retry_after = max(1, int(dq[0] + window_seconds - now) + 1)
            return False, retry_after
        dq.append(now)
    return True, 0


def evaluate_request_rate_limit(path: str, method: str, client_ip: str) -> tuple[bool, int]:
    """Check whether an incoming HTTP request exceeds its endpoint sliding-window budget."""
    if not is_rate_limit_enabled() or method.upper() != "POST":
        return True, 0
    for prefix, bucket, limit, window_s in _RULES:
        if path == prefix:
            return check_rate_limit(bucket, client_ip, limit, window_s)
    return True, 0
