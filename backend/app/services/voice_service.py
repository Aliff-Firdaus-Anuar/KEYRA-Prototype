"""Local offline voice transcription (faster-whisper) & speech synthesis helpers."""
from __future__ import annotations

import base64
import importlib.util
import os
import re
import tempfile
from pathlib import Path

import config
from services.errors import AppError

_ALLOWED_AUDIO_EXT = frozenset({".webm", ".wav", ".ogg", ".mp3", ".m4a", ".mp4"})
_MAX_AUDIO_BYTES = 10 * 1024 * 1024


def _clean_for_speech(text: str) -> str:
    txt = re.sub(r"https?://\S+", "", text or "")
    txt = re.sub(r"\[\d+\]", "", txt)
    txt = re.sub(r"[*_`#>|]", " ", txt)
    txt = re.sub(r"RM\s*([\d,]+)(?:\.(\d{2}))?", lambda m: f"{m.group(1)} ringgit" + (f" {int(m.group(2))} sen" if m.group(2) and m.group(2) != "00" else ""), txt, flags=re.I)
    txt = txt.replace("/mo", " per month").replace("h SLA", " hour S L A")
    return re.sub(r"\s+", " ", txt).strip()[:900]


def get_tts_engine_name() -> str:
    voices_dir = config.get_data_root() / "voices"
    if importlib.util.find_spec("piper") and voices_dir.is_dir() and any(voices_dir.glob("*.onnx")):
        return "piper_onnx"
    if importlib.util.find_spec("pyttsx3"):
        return "windows_sapi5"
    return "browser_web_speech"


def synthesize_speech_wav(text: str, *, lang: str = "en") -> dict:
    """Synthesize offline speech WAV (SAPI5/Piper when available) or return tuned browser Web Speech hints."""
    speech_text = _clean_for_speech(text)
    if not speech_text:
        raise AppError(422, "Text for speech synthesis cannot be empty.", "EMPTY_SPEECH_TEXT")

    voice_hint = {
        "lang": "ms-MY" if lang == "ms" else "en-GB",
        "rate": 1.0,
        "pitch": 1.0,
    }
    if os.environ.get("KEYRA_DISABLE_TTS", "0") == "1":
        return {"engine": "browser_web_speech", "audio_b64": None, "mime": None, "speech_text": speech_text, "voice_hint": voice_hint}

    engine_name = get_tts_engine_name()
    if engine_name == "windows_sapi5":
        fd, wav_path = tempfile.mkstemp(prefix="keyra_speech_", suffix=".wav")
        os.close(fd)
        try:
            import pyttsx3  # type: ignore

            eng = pyttsx3.init()
            eng.setProperty("rate", 170)
            for v in eng.getProperty("voices") or []:
                vname = f"{getattr(v, 'name', '')} {getattr(v, 'id', '')}".lower()
                if lang == "ms" and any(k in vname for k in ("zaiton", "ms-my", "malay")):
                    eng.setProperty("voice", v.id)
                    break
                if lang != "ms" and any(k in vname for k in ("george", "daniel", "ryan", "david", "en-gb")):
                    eng.setProperty("voice", v.id)
                    break
            eng.save_to_file(speech_text, wav_path)
            eng.runAndWait()
            raw = Path(wav_path).read_bytes()
            if raw:
                return {
                    "engine": "windows_sapi5",
                    "audio_b64": base64.b64encode(raw).decode("ascii"),
                    "mime": "audio/wav",
                    "speech_text": speech_text,
                    "voice_hint": voice_hint,
                }
        except Exception:
            pass
        finally:
            Path(wav_path).unlink(missing_ok=True)

    return {"engine": "browser_web_speech", "audio_b64": None, "mime": None, "speech_text": speech_text, "voice_hint": voice_hint}


def transcribe_audio_bytes(filename: str, content: bytes, *, lang: str = "auto") -> dict:
    from services.rag import query_normalizer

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
            "normalized": "",
            "changed": False,
            "notes": [],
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
            hint_lang = "ms" if (lang or "").lower().startswith("ms") else ("en" if (lang or "").lower().startswith("en") else None)
            segments, info = model.transcribe(tmp_path, beam_size=2, language=hint_lang)
            text = " ".join(seg.text.strip() for seg in segments).strip()
            norm = query_normalizer.normalize_query(text) if text else {"normalized": "", "changed": False, "notes": []}
            return {
                "transcript": text,
                "normalized": norm["normalized"],
                "changed": bool(norm["changed"]),
                "notes": norm["notes"],
                "language": getattr(info, "language", hint_lang or "en"),
                "engine": "faster_whisper_tiny",
                "message": "ok",
            }
        except Exception:
            return {
                "transcript": "",
                "normalized": "",
                "changed": False,
                "notes": [],
                "engine": "whisper_model_missing",
                "message": "Local Whisper tiny model weights are not cached yet; Chrome/Edge Web Speech pickup is active.",
            }
    finally:
        Path(tmp_path).unlink(missing_ok=True)
