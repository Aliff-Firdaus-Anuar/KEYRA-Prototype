"""Offline EN/BM/Manglish/Typo & compact unit-code normalizer for KEYRA V3."""
from __future__ import annotations

import difflib
import re

_SLASH_PREFIXES = ("/kpi", "/expiring", "/unit", "/deposit", "/task", "/todo", "/security", "/sop")

_SHORTCUT_MAP: dict[str, str] = {
    "bape": "berapa", "brp": "berapa", "brapa": "berapa", "bp": "berapa",
    "tgk": "check", "tgkkan": "check", "tengok": "check", "tengokkan": "check",
    "depo": "deposit", "dep": "deposit",
    "x": "tidak", "tak": "tidak", "tk": "tidak",
    "xde": "tiada", "takde": "tiada", "tkde": "tiada",
    "blh": "boleh", "bleh": "boleh", "bole": "boleh",
    "kt": "di", "kat": "di",
    "camne": "bagaimana", "cmne": "bagaimana", "cmna": "bagaimana", "mcmana": "bagaimana",
    "skrg": "sekarang", "skg": "sekarang",
    "sbb": "sebab", "utk": "untuk", "dgn": "dengan", "ngn": "dengan", "yg": "yang",
    "plz": "please", "pls": "please", "tlng": "tolong", "tlg": "tolong",
    "asap": "emergency",
    "ac": "aircond", "aircon": "aircond", "airconds": "aircond", "hvac": "aircond",
    "reno": "renovation", "renovatn": "renovation", "renovate": "renovation",
    "maint": "maintenance", "mntnc": "maintenance", "mantenance": "maintenance",
    "hcking": "hacking", "hackng": "hacking",
    "arreaz": "arrears", "arreas": "arrears", "arrear": "arrears", "tunggkn": "tunggakan", "tunggakn": "tunggakan",
    "refnd": "refund", "rfnd": "refund",
    "evac": "evacuation", "tennt": "tenant", "leas": "lease",
    "bcor": "bocor", "pip": "paip", "punye": "punya", "pnye": "punya",
    "lg": "lagi", "ade": "ada", "nk": "nak", "sume": "semua", "smua": "semua",
    "hr": "hours", "hrs": "hours", "mth": "month", "mths": "months",
    "info": "details", "stat": "status", "ok": "ok", "byr": "bayar",
    "sewaa": "sewa", "pmt": "payment", "inv": "invoice", "doc": "document", "docs": "documents",
}

_FILLERS = frozenset({"lah", "leh", "meh", "lor", "kot", "jap", "eh", "bro", "sis", "boss", "wei", "wey", "weh", "ye", "je"})

_DOMAIN_VOCAB = (
    "renovation", "deposit", "refund", "arrears", "evacuation", "facility",
    "loading", "aircond", "plumbing", "electrical", "sprinkler", "tenancy",
    "renewal", "settlement", "invoice", "payment", "maintenance", "contractor",
    "vendor", "emergency", "security", "parking", "function", "hall", "hacking",
    "lift", "entrapment", "assembly", "point", "escrow", "notice", "termination",
    "handover", "permit", "fire", "water", "leak", "overdue", "utility",
    "portfolio", "occupancy", "paip", "bocor", "keselamatan", "sewa", "sewaan",
    "kecemasan", "penyelenggaraan", "ubah", "suai", "pulangan", "notis",
    "penamatan", "tunggakan", "denda", "pembaharuan", "penyewa", "kontraktor",
    "berapa", "bagaimana", "sekarang", "tiada", "boleh", "tolong", "check",
)

_COMPACT_UNIT_RE = re.compile(r"\b([A-Za-z])(\d{2})(\d{2})\b")
_SPACED_UNIT_RE = re.compile(r"\b([A-Za-z])[-\s](\d{1,2})[-\s](\d{2})\b")
_STD_UNIT_RE = re.compile(r"\b([A-Za-z]\d?-\d{2}-\d{2}|[A-Za-z]\d?-\d{2})\b")


def _replace_unit_tokens(text: str) -> tuple[str, list[str], str | None]:
    notes: list[str] = []
    first_unit: str | None = None

    def _fmt_spaced(m: re.Match[str]) -> str:
        nonlocal first_unit
        prefix = m.group(1).upper()
        if prefix in ("R", "M"):
            return m.group(0)
        unit = f"{prefix}-{int(m.group(2)):02d}-{m.group(3)}"
        first_unit = first_unit or unit
        if m.group(0).upper() != unit:
            notes.append(f"{m.group(0)} -> {unit}")
        return unit

    def _fmt_compact(m: re.Match[str]) -> str:
        nonlocal first_unit
        prefix = m.group(1).upper()
        unit = f"{prefix}-{m.group(2)}-{m.group(3)}"
        first_unit = first_unit or unit
        notes.append(f"{m.group(0)} -> {unit}")
        return unit

    updated = _COMPACT_UNIT_RE.sub(_fmt_compact, text)
    updated = _SPACED_UNIT_RE.sub(_fmt_spaced, updated)
    if not first_unit:
        std_m = _STD_UNIT_RE.search(updated)
        if std_m:
            first_unit = std_m.group(1).upper()
    return updated, notes, first_unit


def _normalize_body(body: str, *, allow_filler_strip: bool = True) -> tuple[str, list[str], str]:
    styles: list[str] = []
    notes: list[str] = []
    raw_tokens = body.split()
    kept_tokens: list[str] = []

    non_filler_count = sum(
        1 for tok in raw_tokens if re.sub(r"^[^A-Za-z0-9]+|[^A-Za-z0-9]+$", "", tok).lower() not in _FILLERS
    )

    for tok in raw_tokens:
        if _STD_UNIT_RE.fullmatch(tok) or "#" in tok or "!" in tok or "@" in tok:
            kept_tokens.append(tok)
            continue
        m = re.match(r"^([^A-Za-z0-9]*)([A-Za-z0-9]+)([^A-Za-z0-9]*)$", tok)
        if not m:
            kept_tokens.append(tok)
            continue
        prefix, core, suffix = m.groups()
        low = core.lower()

        if allow_filler_strip and non_filler_count >= 2 and low in _FILLERS and not suffix.endswith("?"):
            styles.append("manglish")
            continue

        if low in _SHORTCUT_MAP:
            repl = _SHORTCUT_MAP[low]
            if repl != low:
                styles.append("shortcut" if low in ("tgk", "depo", "bape", "brp", "blh", "skrg", "pls", "plz", "reno", "maint", "ac") else "manglish")
                notes.append(f"{core} -> {repl}")
            kept_tokens.append(f"{prefix}{repl}{suffix}")
            continue

        if len(low) >= 5 and core.isalpha() and low not in _DOMAIN_VOCAB:
            matches = difflib.get_close_matches(low, _DOMAIN_VOCAB, n=1, cutoff=0.76)
            if matches and matches[0] != low:
                styles.append("typo")
                notes.append(f"{core} -> {matches[0]}")
                kept_tokens.append(f"{prefix}{matches[0]}{suffix}")
                continue

        kept_tokens.append(tok)

    normalized = " ".join(kept_tokens).strip() or body.strip()
    style = styles[0] if styles else "clean"
    return normalized, notes, style


def normalize_query(raw_query: str) -> dict:
    """Normalize typos, Manglish fillers, SMS shortcuts, and compact unit codes cleanly."""
    original = " ".join((raw_query or "").split())
    if not original:
        return {"original": "", "normalized": "", "changed": False, "detected_style": "clean", "notes": [], "unit_code": None}

    unit_fixed, unit_notes, unit_code = _replace_unit_tokens(original)
    low = unit_fixed.lower()

    if low.startswith(("/task", "/todo")):
        changed = unit_fixed.lower() != original.lower()
        return {
            "original": original,
            "normalized": unit_fixed,
            "changed": changed,
            "detected_style": "shortcut" if changed else "clean",
            "notes": unit_notes[:4],
            "unit_code": unit_code,
        }

    slash_cmd = ""
    body = unit_fixed
    for pref in _SLASH_PREFIXES:
        if low == pref or low.startswith(pref + " "):
            slash_cmd = unit_fixed[: len(pref)]
            body = unit_fixed[len(pref) :].strip()
            break

    if not body:
        return {
            "original": original,
            "normalized": slash_cmd or unit_fixed,
            "changed": unit_fixed.lower() != original.lower(),
            "detected_style": "clean",
            "notes": unit_notes[:4],
            "unit_code": unit_code,
        }

    norm_body, body_notes, body_style = _normalize_body(body)
    normalized = f"{slash_cmd} {norm_body}".strip() if slash_cmd else norm_body
    all_notes = list(dict.fromkeys([*unit_notes, *body_notes]))[:4]
    changed = normalized.lower() != original.lower()
    detected_style = body_style if body_style != "clean" else ("shortcut" if unit_notes else "clean")

    return {
        "original": original,
        "normalized": normalized,
        "changed": changed,
        "detected_style": detected_style,
        "notes": all_notes,
        "unit_code": unit_code,
    }
