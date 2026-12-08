"""Lightweight Glenmarie EN/BM Auto-Correct, Manglish normalization & RBAC-safe query autocompletion."""
from __future__ import annotations

import difflib
import re

from services import portfolio_service
from services.rag import query_normalizer, rag_service

_DOMAIN_WORDS = (
    # English Property & Ops
    "renovation", "deposit", "refund", "arrears", "evacuation", "facility",
    "loading", "aircond", "plumbing", "electrical", "sprinkler", "tenancy",
    "renewal", "settlement", "invoice", "payment", "maintenance", "contractor",
    "vendor", "emergency", "security", "parking", "function", "hall", "hacking",
    "lift", "entrapment", "assembly", "point", "escrow", "notice", "termination",
    "handover", "permit", "fire", "water", "leak", "overdue", "utility",
    # Bahasa Melayu Property & Ops
    "paip", "bocor", "keselamatan", "sewa", "sewaan", "kecemasan",
    "penyelenggaraan", "ubah", "suai", "pulangan", "notis", "penamatan",
    "tunggakan", "denda", "pembaharuan", "penyewa", "kontraktor",
)

_CANONICAL_PROMPTS = [
    "Unit A-08-02 deposit refund & arrears",
    "Paip bocor Unit A-12-03",
    "Where are the fire assembly points and lift entrapment procedure?",
    "What are the renovation deposit, hacking hours, and function hall rates?",
    "List all overdue invoices aging 30+ days",
    "Show active leases expiring within 90 days",
    "Approved HVAC & plumbing contractors for 4h emergency dispatch",
]


def suggest_query(raw_query: str, actor: dict) -> dict:
    raw = " ".join((raw_query or "").split())
    if not raw:
        return {"original": "", "corrected": "", "changed": False, "suggestions": _CANONICAL_PROMPTS[:4]}

    norm = query_normalizer.normalize_query(raw)
    words = norm["normalized"].split(" ")
    corrected_words: list[str] = []
    changed = bool(norm["changed"])
    for token in words:
        m = re.match(r"^([^A-Za-z]*)([A-Za-z]{4,})([^A-Za-z]*)$", token)
        if not m:
            corrected_words.append(token)
            continue
        prefix, core, suffix = m.groups()
        low = core.lower()
        if low in _DOMAIN_WORDS:
            corrected_words.append(token)
            continue
        matches = difflib.get_close_matches(low, _DOMAIN_WORDS, n=1, cutoff=0.72)
        if matches and matches[0] != low:
            corrected_words.append(f"{prefix}{matches[0]}{suffix}")
            changed = True
        else:
            corrected_words.append(token)

    corrected = " ".join(corrected_words)
    search_basis = corrected.lower()
    terms = [t for t in re.findall(r"[a-z0-9-]+", search_basis) if len(t) >= 2]

    candidates: list[str] = []
    # Match live unit codes
    try:
        for u in portfolio_service.list_units():
            code = str(u.get("unit_code") or "")
            if code and any(t in code.lower() for t in terms):
                candidates.append(f"Unit {code} lease status, rent & arrears summary")
    except Exception:
        pass

    # Match RBAC-scoped documents only (zero restricted doc title leakage)
    try:
        for doc in rag_service.list_documents(actor):
            fname = str(doc.get("filename") or "")
            if fname and any(t in fname.lower() for t in terms):
                candidates.append(f"Summarize SOP clauses in {fname}")
    except Exception:
        pass

    # Match canonical prompts
    for p in _CANONICAL_PROMPTS:
        if any(t in p.lower() for t in terms):
            candidates.append(p)

    # Deduplicate preserving order
    seen: set[str] = set()
    unique_suggestions: list[str] = []
    for item in candidates:
        if item not in seen and item.lower() != raw.lower():
            seen.add(item)
            unique_suggestions.append(item)
        if len(unique_suggestions) >= 4:
            break

    return {
        "original": raw,
        "corrected": corrected,
        "changed": changed and corrected.lower() != raw.lower(),
        "suggestions": unique_suggestions,
    }
