"""Procedure-aware SOP & contract document chunker."""
from __future__ import annotations

import re

_NUMBERED_LINE = re.compile(r"^\s*\d+[.)]\s+", re.M)
_HEADING_LINE = re.compile(r"^\s*(?:#{1,4}\s+.+|[A-Z][A-Za-z0-9 &/()-]{2,70}:?)\s*$")


def chunk_document(text: str, filename: str, max_chars: int = 900) -> list[dict]:
    cleaned = (text or "").replace("\r\n", "\n").strip()
    if not cleaned:
        return []

    blocks = [b.strip() for b in re.split(r"\n{2,}", cleaned) if b.strip()]
    chunks: list[dict] = []
    current = ""
    current_group = ""
    order = 0

    for block in blocks:
        is_proc = bool(_NUMBERED_LINE.search(block))
        first_line = block.splitlines()[0]
        if _HEADING_LINE.match(first_line):
            current_group = first_line.lstrip("# ").strip()[:80]

        if is_proc and len(block) <= max_chars * 2:
            if current:
                chunks.append({"order": order, "group_key": current_group, "text": current, "metadata": {"file": filename}})
                order += 1
                current = ""
            chunks.append({"order": order, "group_key": current_group, "text": block, "metadata": {"file": filename, "procedure": True}})
            order += 1
            continue

        if len(current) + len(block) + 2 <= max_chars:
            current = (current + "\n\n" + block).strip() if current else block
        else:
            if current:
                chunks.append({"order": order, "group_key": current_group, "text": current, "metadata": {"file": filename}})
                order += 1
            if len(block) <= max_chars:
                current = block
            else:
                for i in range(0, len(block), max_chars):
                    chunks.append({"order": order, "group_key": current_group, "text": block[i : i + max_chars], "metadata": {"file": filename}})
                    order += 1
                current = ""

    if current:
        chunks.append({"order": order, "group_key": current_group, "text": current, "metadata": {"file": filename}})
    return chunks
