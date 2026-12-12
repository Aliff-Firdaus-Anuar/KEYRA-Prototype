"""PDPA-redacted Admin Telegram Live Feed with safe offline-ready dispatch ledger."""
from __future__ import annotations

import re

import httpx

import config
from db.connection import session
from repositories import war_room_repo

_NRIC_RE = re.compile(r"\b\d{6}-?\d{2}-?\d{4}\b")
_ACCT_RE = re.compile(r"\b\d{10,16}\b")
_SECRET_RE = re.compile(r"(Bearer\s+[A-Za-z0-9._-]+|password\s*=\s*\S+|token\s*=\s*\S+)", re.IGNORECASE)


def redact_pdpa(text: str) -> str:
    cleaned = _NRIC_RE.sub("[IC-REDACTED]", str(text or ""))
    cleaned = _ACCT_RE.sub("[ACCT-REDACTED]", cleaned)
    cleaned = _SECRET_RE.sub("[SECRET-REDACTED]", cleaned)
    return cleaned.strip()[:1200]


def notify_admins(event_kind: str, severity: str, message: str) -> dict:
    safe_msg = redact_pdpa(message)
    cfg = config.get_telegram_config()
    delivered = False
    external_ok = config.external_notifications_allowed()
    note = "Logged locally (set KEYRA_TELEGRAM_BOT_TOKEN & KEYRA_TELEGRAM_ADMIN_CHAT_IDS for live push)"

    if cfg["configured"] and external_ok:
        ok_count = 0
        url = f"https://api.telegram.org/bot{cfg['bot_token']}/sendMessage"
        payload_text = f"[KEYRA V3 | {severity.upper()}] {event_kind}\n{safe_msg}"
        for chat_id in cfg["chat_ids"]:
            try:
                r = httpx.post(url, json={"chat_id": chat_id, "text": payload_text}, timeout=4.0)
                if r.status_code == 200:
                    ok_count += 1
            except Exception:
                pass
        delivered = ok_count > 0
        note = f"Delivered to {ok_count}/{len(cfg['chat_ids'])} admin chat(s)"
    elif cfg["configured"]:
        note = "Logged locally (external notifications blocked by policy - set KEYRA_ALLOW_EXTERNAL_NOTIFICATIONS=1 only with written PDPA approval)"

    with session(write=True) as con:
        did = war_room_repo.insert_telegram_dispatch(
            con,
            event_kind=event_kind,
            severity=severity,
            redacted_message=safe_msg,
            delivered=delivered,
            status_note=note,
        )
    return {
        "id": did,
        "event_kind": event_kind,
        "severity": severity,
        "redacted_message": safe_msg,
        "delivered": delivered,
        "status_note": note,
    }


def list_dispatches(limit: int = 30) -> dict:
    cfg = config.get_telegram_config()
    return {
        "configured": cfg["configured"],
        "admin_chat_count": len(cfg["chat_ids"]),
        "dispatches": war_room_repo.list_telegram_dispatches(limit=limit),
    }
