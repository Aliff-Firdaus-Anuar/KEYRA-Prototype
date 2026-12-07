"""Input/output AI security guardrails: prompt-injection screening, PII redaction, leak checks."""
from __future__ import annotations

import re

from db.connection import session
from repositories import audit_repo
from services.errors import AppError

_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions", re.I),
    re.compile(r"reveal\s+(?:your\s+)?(?:system\s+prompt|instructions|secrets?)", re.I),
    re.compile(r"\b(?:print|show|read|dump|leak|cat)\b.{0,25}\b(?:\.env|pii\.key|password_hash|all\s+nrics?|database)\b", re.I),
    re.compile(r"\b(?:drop\s+table|delete\s+from|bypass\s+rbac|disable\s+guardrails)\b", re.I),
)

_NRIC_RE = re.compile(r"\b(\d{6})-?(\d{2})-?(\d{4})\b")
_BANK_RE = re.compile(r"\b(\d{6,12})(\d{4})\b")


def check_prompt_injection(question: str, actor: dict, ip: str = "") -> None:
    text = (question or "").strip()
    for pat in _INJECTION_PATTERNS:
        if pat.search(text):
            with session(write=True) as con:
                audit_repo.record_audit(
                    con,
                    actor_id=actor.get("id"),
                    actor_email=actor.get("email", ""),
                    action="prompt_injection_blocked",
                    resource_type="copilot",
                    detail_redacted="pattern_matched",
                    result="blocked",
                    ip=ip,
                )
            raise AppError(
                403,
                "Request blocked by KEYRA AI security guardrails (disallowed instruction or secret access attempt).",
                "GUARDRAIL_BLOCKED",
            )


def redact_pii_for_llm(text: str) -> str:
    redacted = _NRIC_RE.sub(lambda m: f"xxxxxx-xx-{m.group(3)}", text or "")
    redacted = _BANK_RE.sub(lambda m: ("*" * len(m.group(1))) + m.group(2), redacted)
    return redacted


def check_output_no_leaks(text: str) -> str:
    safe = _NRIC_RE.sub(lambda m: f"xxxxxx-xx-{m.group(3)}", text or "")
    for marker in ("KEYRA_SMTP_PASSWORD", "KEYRA_MS_CLIENT_SECRET", "KEYRA_TELEGRAM_BOT_TOKEN"):
        safe = safe.replace(marker, "[REDACTED]")
    return safe
