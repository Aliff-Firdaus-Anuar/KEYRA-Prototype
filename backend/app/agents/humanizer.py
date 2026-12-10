"""Grounded answer formatter for KEYRA V3: accurate feedback only, no reply-style personas."""
from __future__ import annotations

import re

_SLOP_OPENERS = (
    re.compile(r"^(?:certainly|sure|of course|absolutely|definitely)[!,.:\s]+", re.I),
    re.compile(r"^(?:here(?:'s| is)\s+(?:a\s+)?(?:comprehensive\s+)?(?:overview|breakdown|summary|response)[:!.\s]*)", re.I),
    re.compile(r"^(?:i['’]?d be happy to help(?: with that)?[.!:\s]*)", re.I),
    re.compile(r"^as an ai(?:\s+language\s+model)?[,.\s]+", re.I),
)


def strip_ai_slop(text: str) -> str:
    """Remove boilerplate robotic openings without touching grounded facts or citations."""
    out = (text or "").strip()
    for pat in _SLOP_OPENERS:
        out = pat.sub("", out).strip()
    return out


def build_system_prompt(lang: str) -> str:
    """Return grounded, zero-hallucination system instructions with one accurate reply style."""
    base_lang = "Bahasa Melayu" if lang == "ms" else "English"
    return (
        f"You are KEYRA V3, Glenmarie Properties' offline operational assistant. Reply in {base_lang}. "
        "Give accurate feedback only: answer directly, state the facts, and stop. "
        "Never use filler openings like 'Certainly!' or 'Here is a comprehensive overview'. "
        "Use ONLY the provided live database cards, uploaded attachments, and SOP excerpts. Cite SOP passages as [1], [2]. Never invent RM numbers. "
        "If the evidence is insufficient to answer, say so plainly instead of guessing."
    )


def humanize_response(
    answer: str,
    *,
    lang: str = "en",
    abstained: bool = False,
    has_cards: bool = False,
    has_attachments: bool = False,
) -> str:
    """Strip AI-slop openers while keeping numbers, unit codes, and citations exact. No persona prefixes."""
    clean = strip_ai_slop(answer)
    return clean or answer


def _rm_to_spoken(m: re.Match[str]) -> str:
    whole = m.group(1)
    cents = m.group(2)
    if cents and cents != "00":
        return f"{whole} ringgit {int(cents)} sen"
    return f"{whole} ringgit"


def to_speech_text(markdown_text: str) -> str:
    """Convert Markdown response into smooth, natural speech text for offline TTS."""
    txt = markdown_text or ""
    txt = re.sub(r"https?://\S+", "", txt)
    txt = re.sub(r"\[\d+\]", "", txt)
    txt = re.sub(r"[*_`#>|]", " ", txt)
    txt = re.sub(r"RM\s*([\d,]+)(?:\.(\d{2}))?", _rm_to_spoken, txt, flags=re.I)
    txt = txt.replace("/mo", " per month").replace("h SLA", " hour S L A")
    txt = txt.replace("—", ", ").replace("·", ", ")
    txt = re.sub(r"\s+", " ", txt).strip()

    if len(txt) <= 880:
        return txt
    cut = txt[:880]
    last_dot = max(cut.rfind("."), cut.rfind("!"), cut.rfind("?"))
    if last_dot >= 300:
        return cut[: last_dot + 1]
    return cut.rsplit(" ", 1)[0] + "."
