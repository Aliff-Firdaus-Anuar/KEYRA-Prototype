"""Safe offline chat-inline multi-format file parser with executable blocking, ZIP-slip guards & PII masking."""
from __future__ import annotations

import base64
import hashlib
import io
import re
import zipfile
from pathlib import Path

from PIL import Image

from services import voice_service
from services.errors import AppError
from services.rag import ollama_client, readers

_MAX_CHAT_FILE_BYTES = 20 * 1024 * 1024
_BLOCKED_EXTS = frozenset({
    ".exe", ".dll", ".bat", ".cmd", ".ps1", ".vbs", ".msi", ".com",
    ".scr", ".sh", ".pif", ".jar", ".hta", ".reg", ".app", ".dmg",
})
_TEXT_CODE_EXTS = frozenset({
    ".json", ".yaml", ".yml", ".xml", ".log", ".ini", ".cfg",
    ".sql", ".py", ".ts", ".tsx", ".css", ".js", ".rtf",
})
_IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"})
_AUDIO_EXTS = frozenset({".wav", ".mp3", ".m4a", ".webm", ".ogg"})

_NRIC_RE = re.compile(r"\b(\d{6})-?(\d{2})-?(\d{4})\b")
_BANK_RE = re.compile(r"\b(\d{6,12})(\d{4})\b")


def _mask_pii(text: str) -> str:
    safe = _NRIC_RE.sub(lambda m: f"xxxxxx-xx-{m.group(3)}", text or "")
    return _BANK_RE.sub(lambda m: ("*" * len(m.group(1))) + m.group(2), safe)


def _safe_name(filename: str) -> tuple[str, str]:
    base = Path(filename or "upload.txt").name.strip() or "upload.txt"
    clean = re.sub(r"[^A-Za-z0-9._ -]+", "_", base)[:120] or "upload.txt"
    ext = Path(clean).suffix.lower()
    return clean, ext


def _parse_zip_archive(safe_name: str, content: bytes) -> tuple[str, str]:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            infos = zf.infolist()
            if len(infos) > 150:
                raise AppError(422, "Archive exceeds 150 file limit.", "ZIP_LIMIT_EXCEEDED")
            if sum(i.file_size for i in infos) > 50 * 1024 * 1024:
                raise AppError(422, "Decompressed archive exceeds 50 MB safety limit.", "ZIP_BOMB_BLOCKED")
            parts: list[str] = [f"# ZIP Archive: {safe_name}"]
            member_names: list[str] = []
            extracted_count = 0
            for info in infos:
                if info.is_dir():
                    continue
                if info.filename.startswith(("/", "\\")) or ".." in Path(info.filename).parts:
                    raise AppError(422, f"Unsafe path inside archive: {info.filename}", "ZIP_SLIP_BLOCKED")
                member_names.append(info.filename)
                mext = Path(info.filename).suffix.lower()
                if extracted_count < 8 and info.file_size <= 2 * 1024 * 1024:
                    raw = zf.read(info.filename)
                    if mext in readers.ALLOWED_DOC_EXTS:
                        txt = readers.extract_markdown(Path(info.filename).name, raw)[:1200]
                        parts.append(f"## {info.filename}\n{txt}")
                        extracted_count += 1
                    elif mext in _TEXT_CODE_EXTS:
                        txt = raw.decode("utf-8", errors="replace")[:1200]
                        parts.append(f"## {info.filename}\n{txt}")
                        extracted_count += 1
            summary = f"ZIP archive ({len(member_names)} file(s): {', '.join(member_names[:5])})"
            parts.insert(1, f"Files: {', '.join(member_names[:20])}")
            return "\n\n".join(parts), summary
    except zipfile.BadZipFile:
        raise AppError(422, "Invalid or corrupt ZIP archive.", "INVALID_ARCHIVE")


def _parse_image(safe_name: str, content: bytes) -> tuple[str, str]:
    try:
        with Image.open(io.BytesIO(content)) as img:
            img.verify()
        with Image.open(io.BytesIO(content)) as img2:
            fmt = img2.format or "IMAGE"
            w, h = img2.size
            mode = img2.mode
    except Exception:
        raise AppError(422, "Invalid or corrupt image file.", "INVALID_IMAGE")

    vision_note = ""
    if ollama_client.is_up(timeout=0.4):
        b64 = base64.b64encode(content).decode("ascii")
        prompt = "Inspect this property management or operational image concisely in 3 bullet points."
        vision_note = ollama_client.vision_chat(prompt, b64) or ""

    meta = f"Image {safe_name}: format {fmt}, resolution {w}x{h} px, color mode {mode}."
    extracted = f"{meta}\n\nLocal Vision Analysis:\n{vision_note}" if vision_note else meta
    summary = f"{fmt} image ({w}x{h})"
    return extracted, summary


def parse_chat_attachment(filename: str, content: bytes) -> dict:
    """Validate and extract offline context from any safe file uploaded inside chat."""
    if not content or len(content) > _MAX_CHAT_FILE_BYTES:
        raise AppError(422, "Uploaded file is empty or exceeds 20 MB limit.", "INVALID_FILE_SIZE")

    safe_name, ext = _safe_name(filename)
    if ext in _BLOCKED_EXTS:
        raise AppError(422, f"File type '{ext}' is blocked for security reasons.", "BLOCKED_EXECUTABLE")

    sha_short = hashlib.sha256(content).hexdigest()[:12]

    if ext in readers.ALLOWED_DOC_EXTS:
        category = "document"
        extracted = readers.extract_markdown(safe_name, content)
        summary = f"Document ({ext or 'text'}, {len(extracted)} chars extracted)"
    elif ext in _TEXT_CODE_EXTS:
        category = "structured_text"
        extracted = f"# {safe_name}\n\n" + content.decode("utf-8", errors="replace")
        summary = f"Structured text ({ext}, {len(content)} bytes)"
    elif ext == ".zip":
        category = "archive"
        extracted, summary = _parse_zip_archive(safe_name, content)
    elif ext in _IMAGE_EXTS:
        category = "image"
        extracted, summary = _parse_image(safe_name, content)
    elif ext in _AUDIO_EXTS:
        category = "audio"
        res = voice_service.transcribe_audio_bytes(safe_name, content)
        transcript = res.get("transcript") or res.get("message") or ""
        extracted = f"# Audio Transcript: {safe_name}\n\n{transcript}"
        summary = f"Audio clip ({ext}, engine={res.get('engine', 'offline')})"
    else:
        category = "binary"
        summary = f"File metadata indexed ({ext or 'binary'}, {len(content)} bytes, sha256:{sha_short})"
        extracted = f"# File: {safe_name}\nType: {ext or 'unknown'}\nSize: {len(content)} bytes\nSHA-256 prefix: {sha_short}"

    masked = _mask_pii(extracted)[:6000].strip()
    return {
        "filename": safe_name,
        "file_ext": ext or ".bin",
        "category": category,
        "size_bytes": len(content),
        "sha256_short": sha_short,
        "summary": summary,
        "extracted_text": masked,
    }
