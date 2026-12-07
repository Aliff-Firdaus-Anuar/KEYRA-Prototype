"""Cryptographic password hashing, token helpers, PDPA PII encryption/masking, and Excel safety."""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

import config

PBKDF2_ITERATIONS = 600_000
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        alg, iters_s, salt_hex, hash_hex = stored.split("$", 3)
        if alg != "pbkdf2_sha256":
            return False
        iters = int(iters_s)
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            iters,
        )
        return hmac.compare_digest(digest.hex(), hash_hex)
    except Exception:
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _get_fernet() -> Fernet:
    config.ensure_storage()
    key_path: Path = config.get_pii_key_path()
    if key_path.is_file():
        key = key_path.read_bytes().strip()
    else:
        key = Fernet.generate_key()
        fd = os.open(str(key_path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(fd, key)
        finally:
            os.close(fd)
    return Fernet(key)


def encrypt_pii(value: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        return ""
    return _get_fernet().encrypt(cleaned.encode("utf-8")).decode("ascii")


def decrypt_pii(token: str) -> str:
    if not token:
        return ""
    try:
        return _get_fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken:
        return ""


def mask_nric(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    digits = "".join(ch for ch in s if ch.isalnum())
    if len(digits) <= 4:
        return "*" * len(digits)
    if len(digits) == 12 and digits.isdigit():
        return f"xxxxxx-xx-{digits[-4:]}"
    return ("x" * (len(digits) - 4)) + digits[-4:]


def mask_ssm(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    if len(s) <= 4:
        return "*" * len(s)
    return ("*" * (len(s) - 4)) + s[-4:]


def mask_bank(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    digits = "".join(ch for ch in s if ch.isalnum())
    if len(digits) <= 4:
        return "*" * len(digits)
    return ("*" * (len(digits) - 4)) + digits[-4:]


def mask_id(raw: str, entity_type: str = "individual") -> str:
    return mask_ssm(raw) if entity_type == "corporate" else mask_nric(raw)


def sanitize_cell(value: object) -> str:
    """Neutralize spreadsheet formula-injection payloads on text cells."""
    text = "" if value is None else str(value).strip()
    if text.startswith(_FORMULA_PREFIXES):
        return "'" + text
    return text
