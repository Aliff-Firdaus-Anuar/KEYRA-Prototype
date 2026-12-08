"""Local-only Ollama client with graceful offline fallback."""
from __future__ import annotations

import os
from urllib.parse import urlsplit

import httpx


def _ollama_url() -> str:
    raw = os.environ.get("KEYRA_OLLAMA_URL", "http://127.0.0.1:11434").strip().rstrip("/")
    parsed = urlsplit(raw)
    if parsed.hostname not in ("127.0.0.1", "localhost", "::1") and os.environ.get("KEYRA_ALLOW_REMOTE_OLLAMA") != "1":
        return "http://127.0.0.1:11434"
    return raw


def chat_model() -> str:
    return os.environ.get("KEYRA_CHAT_MODEL", "qwen3:8b").strip()


def vision_model() -> str:
    return os.environ.get("KEYRA_VISION_MODEL", "gemma4:e2b").strip()


def embed_model() -> str:
    return os.environ.get("KEYRA_EMBED_MODEL", "bge-m3").strip()


def is_up(timeout: float = 0.6) -> bool:
    if os.environ.get("KEYRA_DISABLE_OLLAMA") == "1":
        return False
    try:
        r = httpx.get(_ollama_url() + "/api/tags", timeout=timeout)
        return r.status_code == 200
    except Exception:
        return False


def list_models(timeout: float = 0.6) -> list[str]:
    """Return locally installed Ollama model tags or [] when offline/disabled."""
    if os.environ.get("KEYRA_DISABLE_OLLAMA") == "1":
        return []
    try:
        r = httpx.get(_ollama_url() + "/api/tags", timeout=timeout)
        r.raise_for_status()
        models = r.json().get("models") or []
        names = [str(m.get("name") or "").strip() for m in models if m.get("name")]
        return sorted(dict.fromkeys(names))
    except Exception:
        return []


def list_chat_models(timeout: float = 0.8) -> list[str]:
    """Return locally installed chat/reasoning Ollama model tags (excluding embedding-only models)."""
    return [m for m in list_models(timeout=timeout) if "embed" not in m.lower() and "bge-m3" not in m.lower()]


def embed(texts: list[str], model: str | None = None) -> list[list[float]]:
    """Embed texts in bounded batches, always returning a list aligned with the input.

    A single request carrying every chunk of a 500 KB SOP (~1,000 chunks) cannot finish inside any
    sane timeout on CPU-only Ollama. It used to time out, return [], and store the document with no
    vectors at all — silently degrading hybrid search to keyword-only. Batching keeps each request
    short, and failed batches return empty vectors as placeholders so callers can count and report
    exactly how many chunks were embedded.
    """
    if not texts:
        return []
    if os.environ.get("KEYRA_DISABLE_OLLAMA") == "1":
        return [[] for _ in texts]

    model_name = model or embed_model()
    batch_size = _embed_batch_size()
    vectors: list[list[float]] = []
    for start in range(0, len(texts), batch_size):
        batch = texts[start : start + batch_size]
        batch_vectors = _embed_batch(batch, model_name)
        if batch_vectors is None:
            vectors.extend([] for _ in batch)
        else:
            vectors.extend(batch_vectors)
    return vectors


def _embed_batch_size() -> int:
    raw = os.environ.get("KEYRA_EMBED_BATCH_SIZE", "").strip()
    try:
        return max(1, min(int(raw) if raw else 32, 128))
    except ValueError:
        return 32


def _embed_batch(batch: list[str], model_name: str) -> list[list[float]] | None:
    """One embed request with a single retry; None means the batch could not be embedded."""
    timeout = 120.0
    for _ in range(2):
        try:
            r = httpx.post(
                _ollama_url() + "/api/embed",
                json={"model": model_name, "input": batch},
                timeout=timeout,
            )
            r.raise_for_status()
            embs = r.json().get("embeddings") or []
            if len(embs) == len(batch):
                return embs
        except Exception:
            continue
    return None


def chat(messages: list[dict], model: str | None = None, temperature: float = 0.2) -> str | None:
    if os.environ.get("KEYRA_DISABLE_OLLAMA") == "1":
        return None
    try:
        r = httpx.post(
            _ollama_url() + "/api/chat",
            json={
                "model": model or chat_model(),
                "messages": messages,
                "stream": False,
                "options": {"temperature": temperature, "num_predict": 700},
            },
            timeout=45.0,
        )
        r.raise_for_status()
        return str((r.json().get("message") or {}).get("content") or "").strip() or None
    except Exception:
        return None


def vision_chat(prompt: str, image_b64: str, model: str | None = None) -> str | None:
    if os.environ.get("KEYRA_DISABLE_OLLAMA") == "1":
        return None
    try:
        r = httpx.post(
            _ollama_url() + "/api/chat",
            json={
                "model": model or vision_model(),
                "messages": [{"role": "user", "content": prompt, "images": [image_b64]}],
                "stream": False,
                "options": {"temperature": 0.1, "num_predict": 400},
            },
            timeout=25.0,
        )
        r.raise_for_status()
        return str((r.json().get("message") or {}).get("content") or "").strip() or None
    except Exception:
        return None
