"""Tests for Advanced Offline RAG v4, Multi-Turn Chat Memory, Inline Training & Training Studio Workbench."""
from __future__ import annotations

from conftest import login_as


def test_offline_advanced_rag_typo_and_curated_memory_priority(client):
    login_as(client, "pmo@glenmarieproperties.com")

    # Typo-heavy offline query must still resolve Renovation SOP via char-trigrams + IDF + RRF
    typo_chat = client.post(
        "/api/copilot/chat",
        json={"question": "What are the renovatn depost and hacking hours?"},
    )
    assert typo_chat.status_code == 200, typo_chat.text
    tbody = typo_chat.json()
    assert tbody["abstained"] is False
    assert tbody["rag_engine"] == "offline_advanced_rag_v4"
    assert tbody["grounded_policy"] is True
    assert tbody["sources"] == []

    # Non-admin auto_approve=True must be ignored safely (stays pending until Admin/PMO approval)
    login_as(client, "leasing@glenmarieproperties.com")
    staff_prop = client.post(
        "/api/training/pairs",
        json={
            "question": "What is the visitor gate curfew for courier vans?",
            "approved_answer": "Courier vans must check out by 20:00 via Guardhouse Gate B.",
            "department": "general",
            "auto_approve": True,
        },
    )
    assert staff_prop.status_code == 201, staff_prop.text
    assert staff_prop.json()["pair"]["status"] == "pending"

    # Admin auto_approve=True trains & indexes immediately into RAG memory with priority boost
    login_as(client, "admin@glenmarieproperties.com")
    trained = client.post(
        "/api/training/pairs",
        json={
            "question": "What is Glenmarie after-hours chilled water valve isolation code?",
            "approved_answer": "Chilled water riser isolation requires Valve Key CW-409 from Basement B1 Control.",
            "department": "general",
            "auto_approve": True,
        },
    )
    assert trained.status_code == 201, trained.text
    assert trained.json()["pair"]["status"] == "approved"
    assert trained.json()["indexed_document"] is not None

    verified_chat = client.post(
        "/api/copilot/chat",
        json={"question": "What is the after-hours chilled water valve isolation code?"},
    )
    assert verified_chat.status_code == 200, verified_chat.text
    vbody = verified_chat.json()
    assert vbody["abstained"] is False
    assert "CW-409" in vbody["content"]
    assert any(s["filename"].startswith("curated_qa_") for s in vbody["sources"])


def test_multiturn_conversation_memory_and_thread_reload(client):
    login_as(client, "finance@glenmarieproperties.com")

    turn1 = client.post(
        "/api/copilot/chat",
        json={"question": "Show details for Unit A-08-02"},
    )
    assert turn1.status_code == 200, turn1.text
    cid = turn1.json()["conversation_id"]
    assert any(c["type"] == "Unit360Card" for c in turn1.json()["cards"])

    # Follow-up omits A-08-02; backend inherits context from turn 1
    turn2 = client.post(
        "/api/copilot/chat",
        json={"question": "What about its deposit refund?", "conversation_id": cid},
    )
    assert turn2.status_code == 200, turn2.text
    b2 = turn2.json()
    assert b2["contextualized"] is True
    assert any(c["type"] == "DepositRefundCard" for c in b2["cards"])

    detail = client.get(f"/api/copilot/conversations/{cid}")
    assert detail.status_code == 200, detail.text
    msgs = detail.json()["messages"]
    assert len(msgs) == 4


def test_training_studio_rag_status_reindex_eval_and_modelfile(client):
    login_as(client, "leasing@glenmarieproperties.com")
    assert client.post("/api/training/run-eval").status_code == 403
    assert client.post("/api/training/reindex").status_code == 403
    assert client.get("/api/training/modelfile").status_code == 403

    login_as(client, "admin@glenmarieproperties.com")
    status = client.get("/api/training/rag-status")
    assert status.status_code == 200, status.text
    st = status.json()
    assert st["documents_total"] >= 4
    assert st["chunks_total"] >= 4

    reidx = client.post("/api/training/reindex")
    assert reidx.status_code == 200, reidx.text
    assert reidx.json()["cache_cleared"] is True
    assert reidx.json()["chunks_processed"] >= 4

    ev = client.post("/api/training/run-eval")
    assert ev.status_code == 200, ev.text
    ebody = ev.json()
    assert ebody["total"] == 18
    assert ebody["passed"] == 18, ebody
    assert ebody["pass_rate"] == 1.0

    mf = client.get("/api/training/modelfile")
    assert mf.status_code == 200, mf.text
    assert "FROM " in mf.text
    assert "SYSTEM " in mf.text
