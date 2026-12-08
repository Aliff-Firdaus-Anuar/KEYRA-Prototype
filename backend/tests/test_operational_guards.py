"""Operational guards: disk headroom, expensive-endpoint rate limits, and upload ceiling policy."""
from __future__ import annotations

import pytest

from services import security_middleware
from services.errors import AppError
from services.rag import rag_service


def test_min_free_disk_defaults_to_two_gigabytes(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("KEYRA_MIN_FREE_DISK_MB", raising=False)
    assert rag_service._min_free_disk_bytes() == 2048 * 1024 * 1024


def test_min_free_disk_is_tunable_but_clamped(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("KEYRA_MIN_FREE_DISK_MB", "8192")
    assert rag_service._min_free_disk_bytes() == 8192 * 1024 * 1024
    monkeypatch.setenv("KEYRA_MIN_FREE_DISK_MB", "1")
    assert rag_service._min_free_disk_bytes() == 128 * 1024 * 1024
    monkeypatch.setenv("KEYRA_MIN_FREE_DISK_MB", "999999")
    assert rag_service._min_free_disk_bytes() == 102400 * 1024 * 1024
    monkeypatch.setenv("KEYRA_MIN_FREE_DISK_MB", "plenty")
    assert rag_service._min_free_disk_bytes() == 2048 * 1024 * 1024


def test_upload_is_refused_when_the_volume_is_almost_full(tmp_path, monkeypatch: pytest.MonkeyPatch):
    class _Usage:
        free = 100 * 1024 * 1024  # 100 MB left

    monkeypatch.setenv("KEYRA_MIN_FREE_DISK_MB", "2048")
    monkeypatch.setattr(rag_service.shutil, "disk_usage", lambda _path: _Usage)

    with pytest.raises(AppError) as exc:
        rag_service._assert_disk_headroom(tmp_path)
    assert exc.value.status == 507
    assert exc.value.code == "INSUFFICIENT_DISK"


def test_upload_proceeds_when_there_is_headroom(tmp_path, monkeypatch: pytest.MonkeyPatch):
    class _Usage:
        free = 50 * 1024 * 1024 * 1024

    monkeypatch.setenv("KEYRA_MIN_FREE_DISK_MB", "2048")
    monkeypatch.setattr(rag_service.shutil, "disk_usage", lambda _path: _Usage)
    rag_service._assert_disk_headroom(tmp_path)


def test_expensive_policy_learning_endpoint_is_rate_limited(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("KEYRA_DISABLE_RATE_LIMIT", raising=False)
    security_middleware.reset_rate_limits()

    results = [
        security_middleware.evaluate_request_rate_limit("/api/training/learn-policy", "POST", "203.0.113.77")
        for _ in range(4)
    ]

    assert [allowed for allowed, _ in results[:3]] == [True, True, True]
    allowed, retry_after = results[3]
    assert allowed is False
    assert retry_after >= 1

    # A separate caller keeps its own budget.
    other, _ = security_middleware.evaluate_request_rate_limit("/api/training/learn-policy", "POST", "198.51.100.9")
    assert other is True


def test_rate_limit_ignores_reads_and_unlisted_paths(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("KEYRA_DISABLE_RATE_LIMIT", raising=False)
    security_middleware.reset_rate_limits()

    for _ in range(50):
        allowed, _ = security_middleware.evaluate_request_rate_limit("/api/training/learn-policy", "GET", "203.0.113.5")
        assert allowed is True
    allowed, _ = security_middleware.evaluate_request_rate_limit("/api/finance/ledger", "POST", "203.0.113.5")
    assert allowed is True


def test_policy_learning_runs_are_serialized(monkeypatch: pytest.MonkeyPatch):
    from services import training_service

    monkeypatch.setattr(training_service, "_learn_policy_files_locked", lambda **_: {"ok": True})

    assert training_service.learn_policy_files(items=[]) == {"ok": True}

    held = training_service._LEARN_RUN_LOCK.acquire(blocking=False)
    try:
        assert held is True
        with pytest.raises(AppError) as exc:
            training_service.learn_policy_files(items=[])
        assert exc.value.status == 409
        assert exc.value.code == "POLICY_RUN_IN_PROGRESS"
    finally:
        if held:
            training_service._LEARN_RUN_LOCK.release()

    # The failed attempt must not leave the lock held.
    assert training_service.learn_policy_files(items=[]) == {"ok": True}
