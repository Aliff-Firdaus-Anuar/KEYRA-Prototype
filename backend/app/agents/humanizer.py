"""Natural executive, J.A.R.V.I.S., & Malaysian office humanizer + speech formatter for KEYRA V3."""
from __future__ import annotations

import re

PERSONAS = ("executive", "jarvis", "friendly_my")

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


def build_system_prompt(lang: str, persona: str = "executive") -> str:
    """Return grounded, zero-hallucination system instructions tailored to the selected persona."""
    base_lang = "Bahasa Melayu" if lang == "ms" else "English"
    tone_guide = {
        "jarvis": (
            "Adopt J.A.R.V.I.S.-style poise: calm, crisp, refined executive clarity, direct answer in the first sentence, "
            "concise formatting, and a focused next-step offer only when genuinely useful."
        ),
        "friendly_my": (
            "Adopt a warm, helpful Malaysian Glenmarie office tone: approachable, clear, and practical in EN/BM."
        ),
        "executive": (
            "Adopt an executive advisor tone: direct answer first, crisp Markdown highlights, zero fluff or generic AI filler."
        ),
    }.get(persona, "Adopt an executive advisor tone: direct answer first, zero filler.")

    return (
        f"You are KEYRA V3, Glenmarie Properties' offline operational assistant. Reply in {base_lang}. "
        f"{tone_guide} "
        "Never use filler openings like 'Certainly!' or 'Here is a comprehensive overview'. "
        "Use ONLY the provided live database cards, uploaded attachments, and SOP excerpts. Cite SOP passages as [1], [2]. Never invent RM numbers."
    )


def humanize_response(
    answer: str,
    *,
    lang: str,
    persona: str = "executive",
    abstained: bool = False,
    has_cards: bool = False,
    has_attachments: bool = False,
) -> str:
    """Polish offline/LLM replies for natural cadence while keeping numbers, unit codes, and citations exact."""
    clean = strip_ai_slop(answer)
    if not clean:
        return answer
    if abstained:
        return clean

    if persona == "jarvis":
        if lang == "ms":
            prefix = "Berikut ialah semakan terkini — " if (has_cards or has_attachments) else ""
            if prefix and not clean.startswith(("Berikut", "At a glance", "Right away")):
                clean = f"{prefix}{clean}"
        else:
            if (has_cards or has_attachments) and not clean.startswith(("At a glance", "Right away", "Here is")):
                clean = f"At a glance — {clean}"
    elif persona == "friendly_my":
        if lang == "ms" and not clean.startswith(("Baik,", "Berikut", "Untuk")):
            clean = f"Baik, ini semakan penuhnya:\n\n{clean}"
        elif lang != "ms" and (has_cards or has_attachments) and not clean.startswith(("Here's", "Good news", "Checked")):
            clean = f"Checked for you:\n\n{clean}"

    return clean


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
