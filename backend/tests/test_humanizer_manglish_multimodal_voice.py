"""Tests for Manglish/typo normalization, Humanizer/J.A.R.V.I.S. personas, universal chat uploads, SSE streaming & TTS."""
from __future__ import annotations

import io
import json
import zipfile

from PIL import Image

from conftest import login_as


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), color=(212, 168, 83)).save(buf, format="PNG")
    return buf.getvalue()


def _make_zip_bytes(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def test_manglish_typo_normalization_and_personas(client, monkeypatch):
    monkeypatch.setenv("KEYRA_DISABLE_OLLAMA", "1")
    login_as(client, "admin@glenmarieproperties.com")

    # 1. Manglish + compact unit normalization -> DepositRefundCard + feedback chip
    r1 = client.post(
        "/api/copilot/chat",
        json={
            "question": "eh bro unit a0802 punye depo bape lg? tgkkan jap ada tunggakan x",
            "persona": "jarvis",
        },
    )
    assert r1.status_code == 200, r1.text
    b1 = r1.json()
    assert b1["normalization"]["changed"] is True
    assert "A-08-02" in b1["normalization"]["normalized"]
    assert any(c["type"] == "DepositRefundCard" and c["unit_code"] == "A-08-02" for c in b1["cards"])
    assert b1["persona"] == "jarvis"
    assert "At a glance" in b1["content"] or "Berikut" in b1["content"]
    assert "ringgit" in b1["speech_text"].lower()

    # 2. Typo resilience -> finds renovation SOP without abstaining
    r2 = client.post(
        "/api/copilot/chat",
        json={"question": "renovatn hcking hrs", "persona": "friendly_my"},
    )
    assert r2.status_code == 200, r2.text
    b2 = r2.json()
    assert b2["abstained"] is False
    assert b2["normalization"]["changed"] is True
    assert len(b2["sources"]) >= 1

    # 3. Conversation persistence retains normalization/persona/speech_text
    det = client.get(f"/api/copilot/conversations/{b1['conversation_id']}")
    assert det.status_code == 200
    assistant_msgs = [m for m in det.json()["messages"] if m["role"] == "assistant"]
    assert assistant_msgs and assistant_msgs[0]["persona"] == "jarvis"
    assert assistant_msgs[0]["normalization"]["changed"] is True


def test_universal_chat_file_upload_security_and_grounding(client, monkeypatch):
    monkeypatch.setenv("KEYRA_DISABLE_OLLAMA", "1")
    login_as(client, "admin@glenmarieproperties.com")

    # 1. Reject dangerous executables
    for bad_name in ("payload.exe", "script.ps1"):
        bad = client.post(
            "/api/copilot/chat-upload",
            files={"file": (bad_name, b"MZ-fake-binary", "application/octet-stream")},
        )
        assert bad.status_code == 422, bad.text

    # 2. Reject ZIP-slip traversal
    slip_zip = _make_zip_bytes({"../../evil.txt": b"escape"})
    bad_zip = client.post(
        "/api/copilot/chat-upload",
        files={"file": ("slip.zip", slip_zip, "application/zip")},
    )
    assert bad_zip.status_code == 422, bad_zip.text

    # 3. Accept .json, safe .zip, and .png
    json_up = client.post(
        "/api/copilot/chat-upload",
        files={"file": ("chiller_log.json", b'{"chiller_temp_c": 6.8, "wing": "GPG-TOWER-A"}', "application/json")},
    )
    assert json_up.status_code == 200, json_up.text
    att_json = json_up.json()["attachment"]
    assert att_json["category"] == "structured_text"
    assert "6.8" in att_json["extracted_text"]

    safe_zip = _make_zip_bytes({"notes.txt": b"Roof waterproofing warranty expires 2028-11-30."})
    zip_up = client.post(
        "/api/copilot/chat-upload",
        files={"file": ("bundle.zip", safe_zip, "application/zip")},
    )
    assert zip_up.status_code == 200, zip_up.text
    assert zip_up.json()["attachment"]["category"] == "archive"

    img_up = client.post(
        "/api/copilot/chat-upload",
        files={"file": ("lobby.png", _make_png_bytes(), "image/png")},
    )
    assert img_up.status_code == 200, img_up.text
    assert "64x48" in img_up.json()["attachment"]["summary"]

    # 4. Ground chat reply directly on uploaded attachment (no global cache pollution)
    chat_att = client.post(
        "/api/copilot/chat",
        json={
            "question": "Summarize the attached chiller log reading",
            "persona": "executive",
            "attachments": [att_json],
        },
    )
    assert chat_att.status_code == 200, chat_att.text
    ca = chat_att.json()
    assert ca["abstained"] is False
    assert any(c["type"] == "AttachmentCard" for c in ca["cards"])
    assert "6.8" in ca["content"]


def test_sse_streaming_and_offline_voice_tts(client, monkeypatch):
    monkeypatch.setenv("KEYRA_DISABLE_OLLAMA", "1")
    monkeypatch.setenv("KEYRA_FAST_STREAM", "1")
    monkeypatch.setenv("KEYRA_DISABLE_TTS", "1")
    login_as(client, "admin@glenmarieproperties.com")

    with client.stream("POST", "/api/copilot/chat/stream", json={"question": "/kpi", "persona": "jarvis"}) as resp:
        assert resp.status_code == 200
        raw = "".join(resp.iter_text())

    assert "event: step" in raw
    assert "event: delta" in raw
    assert "event: done" in raw
    done_line = [ln for ln in raw.splitlines() if ln.startswith("data:")][-1]
    done_payload = json.loads(done_line[5:].strip())
    assert any(c["type"] == "PortfolioKpiCard" for c in done_payload["cards"])
    assert done_payload["persona"] == "jarvis"

    tts = client.post(
        "/api/copilot/voice-speak",
        json={"text": "**Portfolio KPIs**: Rent roll **RM 38,350.00/mo** [1].", "persona": "jarvis", "lang": "en"},
    )
    assert tts.status_code == 200, tts.text
    tb = tts.json()
    assert tb["engine"] in ("browser_web_speech", "windows_sapi5", "piper_onnx")
    assert "38,350 ringgit per month" in tb["speech_text"]
    assert tb["voice_hint"]["lang"] == "en-GB"

    monkeypatch.setenv("KEYRA_DISABLE_WHISPER", "1")
    vt = client.post(
        "/api/copilot/voice-transcribe",
        files={"file": ("voice.webm", b"RIFF-fake-audio", "audio/webm")},
        data={"lang": "ms"},
    )
    assert vt.status_code == 200, vt.text
    vb = vt.json()
    assert "transcript" in vb and "normalized" in vb and vb["engine"] == "disabled"


def test_copilot_3_model_capabilities_and_offline_rag_selection(client, monkeypatch):
    monkeypatch.setenv("KEYRA_DISABLE_OLLAMA", "1")
    login_as(client, "admin@glenmarieproperties.com")

    caps = client.get("/api/copilot/capabilities")
    assert caps.status_code == 200, caps.text
    models = caps.json()["available_models"]
    model_ids = {m["id"] for m in models}
    assert {"gemma4:e2b", "qwen3:8b", "gpt-oss:20b", "offline_rag"}.issubset(model_ids)

    chat = client.post(
        "/api/copilot/chat",
        json={"question": "/kpi", "model": "offline_rag", "persona": "executive"},
    )
    assert chat.status_code == 200, chat.text
    body = chat.json()
    assert body["model_used"] == "offline_rag_v4"
    assert any(c["type"] == "PortfolioKpiCard" for c in body["cards"])
