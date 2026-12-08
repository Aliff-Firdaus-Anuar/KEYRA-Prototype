"""Request body size guards.

The reverse proxy is not the only door into KEYRA. Uvicorn can also be reached directly on
127.0.0.1 (Task Scheduler probes, scripts, a misconfigured LAN binding), and Starlette's multipart
parser buffers the whole body before any route-level check runs. Without a ceiling, one oversized
POST can fill the data disk.

Limits are per path prefix, longest match first:
  - Vault bulk ingestion needs headroom for a genuine 2,000-file SOP pack (~512 MB compressed).
  - Single-document and copilot uploads stay modest.
  - Everything else (JSON APIs) gets a generous but bounded ceiling.
"""
from __future__ import annotations

import json

from starlette.types import ASGIApp, Message, Receive, Scope, Send

MB = 1024 * 1024

_DEFAULT_LIMIT = 16 * MB

_LIMITS: tuple[tuple[str, int], ...] = (
    ("/api/documents/bulk", 512 * MB),
    ("/api/documents", 64 * MB),
    ("/api/training/learn-policy", 64 * MB),
    ("/api/copilot/chat-upload", 64 * MB),
)


class BodyTooLarge(Exception):
    """Raised internally when a streamed body crosses its path limit."""


def limit_for(path: str) -> int:
    for prefix, limit in _LIMITS:
        if path == prefix or path.startswith(prefix + "/"):
            return limit
    return _DEFAULT_LIMIT


def _too_large_payload(limit: int) -> dict:
    return {
        "detail": f"Upload exceeds the {limit // MB} MB limit for this endpoint. Split the batch and retry.",
        "code": "PAYLOAD_TOO_LARGE",
    }


class BodySizeLimitMiddleware:
    """Reject oversized request bodies before they are buffered, for both fixed-length and chunked uploads."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = str(scope.get("path") or "")
        limit = limit_for(path)

        declared = _declared_length(scope)
        if declared is not None and declared > limit:
            await _send_json(send, 413, _too_large_payload(limit))
            return

        state = {"received": 0, "response_started": False}

        async def guarded_receive() -> Message:
            message = await receive()
            if message["type"] == "http.request":
                state["received"] += len(message.get("body") or b"")
                if state["received"] > limit:
                    raise BodyTooLarge
            return message

        async def guarded_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                state["response_started"] = True
            await send(message)

        try:
            await self.app(scope, guarded_receive, guarded_send)
        except BodyTooLarge:
            # Only possible for chunked bodies, which declare no Content-Length upfront.
            if not state["response_started"]:
                await _send_json(send, 413, _too_large_payload(limit))


def _declared_length(scope: Scope) -> int | None:
    for raw_key, raw_value in scope.get("headers") or []:
        if raw_key.lower() == b"content-length":
            try:
                return int(raw_value.decode("latin-1").strip())
            except (TypeError, ValueError):
                return None
    return None


async def _send_json(send: Send, status: int, payload: dict) -> None:
    body = json.dumps(payload).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode("latin-1")),
                (b"connection", b"close"),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body, "more_body": False})
