---
name: offline-llm-rag-ops
description: 100%-offline Ollama, Hybrid RAG v4, Manglish/typo query normalization, Training Studio SFT/LoRA curation, and offline Whisper/Piper/SAPI5 voice operations.
---

# KEYRA Offline LLM, RAG v4 & Audio Operations

## Zero-Cloud Guarantee

- All inference runs strictly on localhost (`127.0.0.1:11434` for Ollama, local SQLite FTS5 + char-trigram + RRF + MMR for Hybrid RAG v4, `faster-whisper` tiny on CPU, and local Piper/SAPI5/Web Speech TTS).
- Never emit outbound network calls during chat, retrieval, training export, or voice synthesis.

## Manglish, Typos & Shortcuts Pipeline

1. Screen raw user input with `guardrails.check_prompt_injection` **before** normalization.
2. Normalize Manglish fillers, Malaysian SMS shortcuts (`bape`, `tgk`, `depo`, `blh`, `skrg`, `xde`), compact unit codes (`a0802` to `A-08-02`), and domain typos (`renovatn`, `hcking`) via `query_normalizer.normalize_query`.
3. Surface a non-intrusive `"Understood as: ..."` confirmation chip whenever normalization rewrote the query.

## Training & Grounding

- Approved `training_qa` pairs carry top authority in RAG v4 retrieval.
- Deterministic SQL calculations always override free-form LLM math so RM amounts remain exact.
