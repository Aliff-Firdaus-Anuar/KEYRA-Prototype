"""Pure-Python 100% offline Advanced RAG v4 primitives: multi-query, IDF, char-trigrams, RRF, MMR & extractive focus."""
from __future__ import annotations

import math
import re
from collections import Counter

_CLAUSE_HINT_RE = re.compile(r"\b(RM\s*\d|assembly|point|hour|hours|day|days|working|section|deposit|evacuation|lif)\b|%", re.IGNORECASE)


def generate_search_queries(question: str, expanded: str) -> list[str]:
    """Generate up to 3 deduplicated query variants for offline multi-query FTS retrieval."""
    variants: list[str] = []
    for cand in (question.strip(), expanded.strip()):
        if cand and cand not in variants:
            variants.append(cand)
    parts = [p.strip() for p in re.split(r"\b(?:and|dan)\b|,", question, flags=re.IGNORECASE) if len(p.strip()) >= 6]
    if len(parts) > 1:
        merged = " ".join(parts[:2])
        if merged not in variants:
            variants.append(merged)
    return variants[:3]


def compute_idf(chunk_token_sets: list[set[str]]) -> dict[str, float]:
    """Compute smooth inverse document frequency across RBAC-scoped corpus chunks."""
    n_docs = len(chunk_token_sets)
    if n_docs == 0:
        return {}
    df: Counter[str] = Counter()
    for tset in chunk_token_sets:
        df.update(tset)
    return {tok: math.log((n_docs + 1.0) / (freq + 1.0)) + 1.0 for tok, freq in df.items()}


def idf_overlap_score(q_tokens: set[str], c_tokens: set[str], idf: dict[str, float]) -> float:
    """Compute IDF-weighted query token recall against a chunk token set (0.0..1.0)."""
    if not q_tokens or not c_tokens:
        return 0.0
    total_w = sum(idf.get(t, 1.0) for t in q_tokens)
    if total_w <= 0.0:
        return 0.0
    matched_w = sum(idf.get(t, 1.0) for t in (q_tokens & c_tokens))
    return min(1.0, matched_w / total_w)


def _trigrams(text: str) -> Counter[str]:
    norm = re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()[:1200]
    if len(norm) < 3:
        return Counter([norm]) if norm else Counter()
    padded = f" {norm} "
    return Counter(padded[i : i + 3] for i in range(len(padded) - 2))


def char_trigram_cosine(text_a: str, text_b: str) -> float:
    """Typo-resilient character 3-gram cosine similarity (0.0..1.0) with zero ML dependencies."""
    ca = _trigrams(text_a)
    cb = _trigrams(text_b)
    if not ca or not cb:
        return 0.0
    if len(ca) > len(cb):
        ca, cb = cb, ca
    dot = sum(cnt * cb[g] for g, cnt in ca.items() if g in cb)
    if dot <= 0:
        return 0.0
    na = math.sqrt(sum(v * v for v in ca.values()))
    nb = math.sqrt(sum(v * v for v in cb.values()))
    return min(1.0, dot / (na * nb)) if (na > 0.0 and nb > 0.0) else 0.0


def reciprocal_rank_fusion(ranked_lists: list[list[int]], k: int = 60) -> dict[int, float]:
    """Fuse multiple independent rank lists using normalized Reciprocal Rank Fusion (0.0..1.0)."""
    raw: dict[int, float] = {}
    active_lists = [rl for rl in ranked_lists if rl]
    if not active_lists:
        return {}
    for rl in active_lists:
        for rank, item_id in enumerate(rl, start=1):
            raw[item_id] = raw.get(item_id, 0.0) + (1.0 / (k + rank))
    max_possible = len(active_lists) / (k + 1.0)
    return {item_id: min(1.0, score / max_possible) for item_id, score in raw.items()}


def mmr_diversify(scored_chunks: list[tuple[float, dict]], top_k: int = 5, lam: float = 0.78) -> list[tuple[float, dict]]:
    """Select diverse top-k passages using Maximal Marginal Relevance."""
    if len(scored_chunks) <= 1 or top_k <= 1:
        return scored_chunks[:top_k]

    pool = list(scored_chunks[: max(top_k * 3, 15)])
    token_cache = {c["id"]: set(re.findall(r"[a-z0-9]{2,}", c["text"].lower())) for _, c in pool}
    selected: list[tuple[float, dict]] = [pool.pop(0)]

    while pool and len(selected) < top_k:
        best_idx = 0
        best_val = -1e9
        for idx, (rel_score, cand) in enumerate(pool):
            cand_tok = token_cache.get(cand["id"], set())
            max_sim = 0.0
            for _, sel in selected:
                sel_tok = token_cache.get(sel["id"], set())
                union_sz = len(cand_tok | sel_tok)
                if union_sz > 0:
                    max_sim = max(max_sim, len(cand_tok & sel_tok) / union_sz)
            mmr_score = lam * rel_score - (1.0 - lam) * max_sim
            if mmr_score > best_val:
                best_val = mmr_score
                best_idx = idx
        selected.append(pool.pop(best_idx))
    return selected


def extract_focused_passage(text: str, query_tokens: set[str], max_lines: int = 8) -> str:
    """Extract highest-signal contiguous/ordered lines from a retrieved SOP chunk."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    if len(lines) <= max_lines:
        return " ".join(lines)

    scored_indices: list[tuple[float, int]] = []
    for idx, ln in enumerate(lines):
        low = ln.lower()
        hits = sum(1 for t in query_tokens if t in low)
        clause_bonus = 0.6 if _CLAUSE_HINT_RE.search(ln) else 0.0
        head_bonus = 0.3 if idx == 0 else 0.0
        scored_indices.append((hits + clause_bonus + head_bonus, idx))

    top_indices = sorted(
        sorted(scored_indices, key=lambda pair: (-pair[0], pair[1]))[:max_lines],
        key=lambda pair: pair[1],
    )
    return " ".join(lines[idx] for _, idx in top_indices)
