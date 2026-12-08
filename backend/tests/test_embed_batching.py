"""Embedding pipeline: bounded batches, aligned fallbacks, and honest unembedded-chunk reporting."""
from __future__ import annotations

from typing import Any

import pytest

from services.rag import ollama_client


class _FakeResponse:
    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return self._payload


def _install_fake_post(monkeypatch: pytest.MonkeyPatch, *, fail_from: int | None = None) -> list[int]:
    """Patch httpx.post with a recorder that returns one vector per input text."""
    calls: list[int] = []

    def fake_post(url: str, json: dict[str, Any], timeout: float) -> _FakeResponse:
        batch = json["input"]
        calls.append(len(batch))
        if fail_from is not None and len(calls) >= fail_from:
            raise RuntimeError("ollama batch failed")
        return _FakeResponse({"embeddings": [[float(len(calls))] * 4 for _ in batch]})

    monkeypatch.setattr(ollama_client.httpx, "post", fake_post)
    monkeypatch.delenv("KEYRA_DISABLE_OLLAMA", raising=False)
    return calls


def test_embed_splits_large_documents_into_bounded_batches(monkeypatch: pytest.MonkeyPatch):
    calls = _install_fake_post(monkeypatch)
    monkeypatch.setenv("KEYRA_EMBED_BATCH_SIZE", "8")

    vectors = ollama_client.embed([f"chunk {i}" for i in range(20)])

    assert calls == [8, 8, 4]
    assert len(vectors) == 20
    assert all(len(v) == 4 for v in vectors)


def test_embed_keeps_alignment_when_a_batch_fails(monkeypatch: pytest.MonkeyPatch):
    # Two attempts per batch: batch 1 succeeds, batch 2 fails both attempts.
    calls = _install_fake_post(monkeypatch, fail_from=2)
    monkeypatch.setenv("KEYRA_EMBED_BATCH_SIZE", "5")

    vectors = ollama_client.embed([f"chunk {i}" for i in range(12)])

    assert len(vectors) == 12
    assert vectors[:5] and all(vectors[:5])
    assert vectors[5:] == [[]] * 7
    assert calls == [5, 5, 5, 2, 2]  # batch 1 ok; batches 2 and 3 tried twice each


def test_embed_returns_aligned_placeholders_when_ollama_is_disabled(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("KEYRA_DISABLE_OLLAMA", "1")
    vectors = ollama_client.embed(["a", "b", "c"])
    assert vectors == [[], [], []]


def test_batch_size_env_is_clamped(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("KEYRA_EMBED_BATCH_SIZE", "0")
    assert ollama_client._embed_batch_size() == 1
    monkeypatch.setenv("KEYRA_EMBED_BATCH_SIZE", "9999")
    assert ollama_client._embed_batch_size() == 128
    monkeypatch.setenv("KEYRA_EMBED_BATCH_SIZE", "not-a-number")
    assert ollama_client._embed_batch_size() == 32


def test_ingestion_reports_chunks_that_have_no_embeddings(client, monkeypatch: pytest.MonkeyPatch):
    from services.rag import rag_service
    from services.rag import ollama_client as client_mod

    # Ollama disabled (CI default): every chunk is stored keyword-only, and the API says so.
    doc = rag_service.ingest_document_bytes(
        filename="fire_safety_policy.md",
        content=("# Fire Safety Policy\n\n" + "Evacuation drill every quarter. " * 200).encode("utf-8"),
        access_tier="general",
        department="maintenance",
        property_id=None,
        doc_type="policy",
        actor={"id": None, "email": "system", "role": "super_admin", "department": "management"},
    )
    assert doc["chunk_count"] > 0
    assert doc["unembedded_chunks"] == doc["chunk_count"]

    # Now with a working embedder every chunk gets a vector and nothing is flagged.
    monkeypatch.setattr(client_mod, "embed", lambda texts, model=None: [[0.1, 0.2, 0.3] for _ in texts])
    doc2 = rag_service.ingest_document_bytes(
        filename="lifting_safety_policy.md",
        content=("# Lifting Safety Policy\n\n" + "Inspect slings before each lift. " * 200).encode("utf-8"),
        access_tier="general",
        department="maintenance",
        property_id=None,
        doc_type="policy",
        actor={"id": None, "email": "system", "role": "super_admin", "department": "management"},
    )
    assert doc2["unembedded_chunks"] == 0
