---
name: multimodal-file-ingestion
description: Safe chat-inline multi-format file parsing (PDF, Office, CSV, structured text/code, ZIP, images, audio) with OWASP & PDPA redaction guardrails.
---

# KEYRA Safe Multimodal File Ingestion

## Accepted Offline Formats (Max 20 MB)

- **Documents & Tables:** `.pdf`, `.docx`, `.xlsx`, `.pptx`, `.csv`, `.txt`, `.md`, `.html`
- **Structured Text & Code:** `.json`, `.yaml`, `.yml`, `.xml`, `.log`, `.ini`, `.cfg`, `.sql`, `.py`, `.ts`, `.tsx`, `.css`, `.js`, `.rtf`
- **Archives:** `.zip` (in-memory inspection, max 150 entries, max 50 MB decompressed, zero path traversal)
- **Images:** `.png`, `.jpg`, `.jpeg`, `.webp`, `.gif`, `.bmp` (PIL verification + local Ollama Vision when online, else offline metadata summary)
- **Audio:** `.wav`, `.mp3`, `.m4a`, `.webm`, `.ogg` (offline `faster-whisper` transcription)

## Mandatory Security Guardrails

1. Reject OS executables and active script installers (`.exe`, `.dll`, `.bat`, `.cmd`, `.ps1`, `.vbs`, `.msi`, `.com`, `.scr`, `.sh`, `.pif`, `.jar`, `.hta`, `.reg`, `.app`, `.dmg`) immediately with HTTP `422`.
2. Block ZIP-slip (`..`, leading `/` or `\`) and ZIP bombs before reading entry bytes.
3. Redact Malaysian NRICs and bank account numbers via `guardrails.redact_pii_for_llm` before attaching extracted text to chat context.
