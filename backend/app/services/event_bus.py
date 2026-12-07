"""Lightweight in-process asyncio Server-Sent Events (SSE) event bus."""
from __future__ import annotations

import asyncio
import threading
import time

_LOCK = threading.Lock()
_SUBSCRIBERS: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = set()


def subscribe() -> tuple[asyncio.AbstractEventLoop, asyncio.Queue]:
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue(maxsize=32)
    entry = (loop, queue)
    with _LOCK:
        _SUBSCRIBERS.add(entry)
    return entry


def unsubscribe(entry: tuple[asyncio.AbstractEventLoop, asyncio.Queue]) -> None:
    with _LOCK:
        _SUBSCRIBERS.discard(entry)


def _enqueue_safe(q: asyncio.Queue, event: dict) -> None:
    if q.full():
        try:
            q.get_nowait()
        except asyncio.QueueEmpty:
            pass
    try:
        q.put_nowait(event)
    except asyncio.QueueFull:
        pass


def publish(topic: str, payload: dict | None = None) -> int:
    """Publish a live event safely from sync worker threads or async coroutines."""
    event = {"topic": topic, "ts": time.time(), "payload": payload or {}}
    with _LOCK:
        targets = list(_SUBSCRIBERS)
    sent = 0
    for loop, q in targets:
        try:
            if not loop.is_closed():
                loop.call_soon_threadsafe(_enqueue_safe, q, event)
                sent += 1
        except RuntimeError:
            pass
    return sent
