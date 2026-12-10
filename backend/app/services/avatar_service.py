"""Staff profile photos: strict image validation, metadata stripping, and safe storage.

Avatars live outside the repository in ``<data root>/avatars`` and are always normalised to a
512x512 WebP. Accepting user-supplied image bytes without re-encoding would allow polyglot files,
oversized decompression bombs, EXIF location leaks, and inconsistent content types, so the original
upload is never stored.
"""
from __future__ import annotations

import io
import os
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

import config
from services.errors import AppError

MAX_AVATAR_BYTES = 4 * 1024 * 1024
MIN_AVATAR_DIMENSION = 64
MAX_AVATAR_PIXELS = 40_000_000
AVATAR_SIZE = 512
ALLOWED_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})


def _avatars_dir() -> Path:
    directory = (config.get_data_root() / "avatars").resolve()
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def avatar_path(user_id: int) -> Path:
    """Deterministic per-user path; never derived from a client-supplied filename."""
    return _avatars_dir() / f"user_{int(user_id)}.webp"


def save_avatar(user_id: int, content: bytes) -> Path:
    if not content:
        raise AppError(422, "Choose a profile photo to upload.", "EMPTY_AVATAR")
    if len(content) > MAX_AVATAR_BYTES:
        raise AppError(
            422,
            f"Profile photo must be {MAX_AVATAR_BYTES // (1024 * 1024)} MB or smaller.",
            "AVATAR_TOO_LARGE",
        )

    try:
        with Image.open(io.BytesIO(content)) as probe:
            image_format = (probe.format or "").upper()
            width, height = probe.size
            if image_format not in ALLOWED_FORMATS:
                raise AppError(422, "Use a JPEG, PNG or WebP image.", "UNSUPPORTED_AVATAR_TYPE")
            if width < MIN_AVATAR_DIMENSION or height < MIN_AVATAR_DIMENSION:
                raise AppError(
                    422,
                    f"Profile photo must be at least {MIN_AVATAR_DIMENSION}x{MIN_AVATAR_DIMENSION} pixels.",
                    "AVATAR_TOO_SMALL",
                )
            if width * height > MAX_AVATAR_PIXELS:
                raise AppError(422, "Profile photo resolution is too large.", "AVATAR_TOO_LARGE")
            probe.verify()
    except AppError:
        raise
    except Exception:
        raise AppError(422, "That file is not a valid image.", "INVALID_AVATAR")

    target = avatar_path(user_id)
    tmp_name = ""
    try:
        # Re-open after verify(): Pillow objects are single-use for decoding. Re-encoding drops
        # EXIF/GPS metadata and guarantees the served bytes are WebP, regardless of input claims.
        with Image.open(io.BytesIO(content)) as img:
            img = ImageOps.exif_transpose(img)
            img.load()
            square = ImageOps.fit(
                img.convert("RGBA"),
                (AVATAR_SIZE, AVATAR_SIZE),
                method=Image.Resampling.LANCZOS,
                centering=(0.5, 0.5),
            )

        fd, tmp_name = tempfile.mkstemp(prefix=f"user_{int(user_id)}_", suffix=".webp", dir=str(target.parent))
        os.close(fd)
        square.save(tmp_name, format="WEBP", quality=88, method=6)
        os.replace(tmp_name, target)
        return target
    except Exception:
        raise AppError(422, "The image could not be processed. Try a different photo.", "AVATAR_PROCESSING_FAILED")
    finally:
        if tmp_name and os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


def delete_avatar(user_id: int) -> None:
    try:
        avatar_path(user_id).unlink(missing_ok=True)
    except OSError:
        # An un-deletable stale file is harmless: the database timestamp is cleared, so clients
        # fall back to initials. Do not fail the request because of a filesystem edge case.
        pass
