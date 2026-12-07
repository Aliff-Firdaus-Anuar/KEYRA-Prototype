"""Local offline voice transcription backed by faster-whisper (with graceful fallback when model isn't cached)."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

from services.errors import AppError

_ALLOWED_AUDIO_EXT = frozenset({".webm", ".wav", ".ogg", ".mp3", ".m4a", ".mp4"})
_MAX_AUDIO_BYTES = 10 * 1024 * 1024


def transcribe_audio_bytes(filename: str, content: bytes) -> dict:
    if not content:
        raise AppError(422, "Audio file is empty.", "EMPTY_AUDIO")
    if len(content) > _MAX_AUDIO_BYTES:
        raise AppError(422, "Audio file exceeds 10 MB limit.", "AUDIO_TOO_LARGE")

    ext = Path(filename or "voice.webm").suffix.lower()
    if ext not in _ALLOWED_AUDIO_EXT:
        raise AppError(422, f"Unsupported audio format '{ext}'.", "INVALID_AUDIO_FORMAT")

    if os.environ.get("KEYRA_DISABLE_WHISPER", "0") == "1":
        return {
            "transcript": "",
            "engine": "disabled",
            "message": "Offline Whisper disabled in test mode.",
        }

    fd, tmp_path = tempfile.mkstemp(prefix="keyra_voice_", suffix=ext)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(content)
        try:
            from faster_whisper import WhisperModel

            model = WhisperModel("tiny", device="cpu", compute_type="int8", local_files_only=True)
            segments, info = model.transcribe(tmp_path, beam_size=1)
            text = " ".join(seg.text.strip() for seg in segments).strip()
            return {
                "transcript": text,
                "language": getattr(info, "language", "en"),
                "engine": "faster_whisper_tiny",
                "message": "ok",
            }
        except Exception:
            return {
                "transcript": "",
                "engine": "whisper_model_missing",
                "message": "Local Whisper tiny model weights are not cached yet; use Chrome/Edge built-in Speech Recognition.",
            }
    finally:
        Path(tmp_path).unlink(missing_ok=True)
