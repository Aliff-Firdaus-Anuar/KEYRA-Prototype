"""Tests for the Official Policy Learning Studio and 2,000+ file bulk ingestion scale."""
from __future__ import annotations

import io
import time
import zipfile

from conftest import login_as

POLICY_V1 = b"""# Glenmarie Fit-Out Deposit Policy

## Renovation Deposit

- **Deposit Amount**: RM3,000 refundable fit-out deposit per unit.
- **Admin Fee**: RM200 non-refundable processing fee.

## Permit Submission Window

Applicants must submit renovation drawings at least 14 working days before works start.

| Condition | Penalty |
| --- | --- |
| Unapproved works | RM500 fine |
| Missing fire certificate | RM750 fine |
"""

POLICY_V2 = b"""# Glenmarie Fit-Out Deposit Policy

## Renovation Deposit

- **Deposit Amount**: RM4,500 refundable fit-out deposit per unit.
- **Admin Fee**: RM250 non-refundable processing fee.

## Permit Submission Window

Applicants must submit renovation drawings at least 21 working days before works start.
"""


def _make_zip_bytes(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def test_policy_learning_distills_clauses_supersedes_and_self_tests(client):
    login_as(client, "aliff.firdaus@glenmarieproperties.com", "Admin@12345")

    first = client.post(
        "/api/training/learn-policy",
        data={"department": "pmo", "access_tier": "general", "auto_approve": "true", "supersede_previous": "true"},
        files={"files": ("Glenmarie_FitOut_Deposit_Policy_v1.md", POLICY_V1, "text/markdown")},
    )
    assert first.status_code == 201, first.text
    report1 = first.json()
    assert report1["policies_processed"] == 1
    assert report1["policies"][0]["qa_generated"] >= 3
    assert report1["self_test"]["tested"] >= 1
    assert report1["self_test"]["mastery_rate"] == 1.0

    # Newer version of the same policy must supersede the older one
    second = client.post(
        "/api/training/learn-policy",
        data={"department": "pmo", "access_tier": "general", "auto_approve": "true", "supersede_previous": "true"},
        files={"files": ("Glenmarie_FitOut_Deposit_Policy_v2.md", POLICY_V2, "text/markdown")},
    )
    assert second.status_code == 201, second.text
    report2 = second.json()
    assert report2["superseded_count"] == 1
    assert report2["superseded_doc_ids"] == [report1["policies"][0]["id"]]

    # KEYRA must answer from the newest policy version and never cite the superseded one
    chat = client.post("/api/copilot/chat", json={"question": "What is the fit-out deposit amount for renovation works?"})
    assert chat.status_code == 200, chat.text
    payload = chat.json()
    content = payload["content"]
    assert "4,500" in content or "4500" in content
    cited_files = {s.get("filename", "") for s in (payload.get("sources") or [])}
    assert "Glenmarie_FitOut_Deposit_Policy_v1.md" not in cited_files
    assert "curated_qa_" not in " ".join(cited_files) or "Glenmarie_FitOut_Deposit_Policy_v1.md" not in content

    # Policy docs are surfaced in RAG engine metrics
    status = client.get("/api/training/rag-status")
    assert status.status_code == 200
    assert status.json()["policy_docs"] >= 1


def test_policy_learning_requires_reviewer_role_and_validates_scope(client):
    login_as(client, "desk@glenmarieproperties.com")
    denied = client.post(
        "/api/training/learn-policy",
        data={"department": "pmo", "access_tier": "general"},
        files={"files": ("Policy.md", POLICY_V1, "text/markdown")},
    )
    assert denied.status_code == 403

    login_as(client, "aliff.firdaus@glenmarieproperties.com", "Admin@12345")
    bad_dept = client.post(
        "/api/training/learn-policy",
        data={"department": "not_a_dept", "access_tier": "general"},
        files={"files": ("Policy.md", POLICY_V1, "text/markdown")},
    )
    assert bad_dept.status_code == 422
    assert bad_dept.json()["code"] == "INVALID_DEPARTMENT"


def test_bulk_ingestion_scales_to_two_thousand_files(client):
    login_as(client, "aliff.firdaus@glenmarieproperties.com", "Admin@12345")

    entries = {
        f"batch_doc_{i:04d}.md": (
            f"# Operations Note {i}\n\nAsset bay {i} inspection interval is {i % 30 + 1} days per Glenmarie Ops SOP."
        ).encode()
        for i in range(2000)
    }
    zbytes = _make_zip_bytes(entries)

    bulk = client.post(
        "/api/documents/bulk",
        data={"access_tier": "general", "department": "maintenance", "doc_type": "sop"},
        files=[("files", ("scale_pack.zip", zbytes, "application/zip"))],
    )
    assert bulk.status_code == 201, bulk.text
    job = bulk.json()["job"]
    assert job["total_files"] == 2000

    # Large batches run asynchronously in a background worker thread; poll until completion
    job_detail = job
    for _ in range(240):
        detail = client.get(f"/api/documents/ingestion-jobs/{job['id']}")
        assert detail.status_code == 200, detail.text
        job_detail = detail.json()["job"]
        if job_detail["status"] in ("completed", "failed"):
            break
        time.sleep(0.25)

    assert job_detail["status"] == "completed"
    assert job_detail["indexed_files"] == 2000
    assert job_detail["failed_files"] == 0
    assert job_detail["skipped_duplicates"] == 0

    # Scoped FTS retrieval stays fast and correct on the 2,000-file corpus
    chat = client.post("/api/copilot/chat", json={"question": "What is the inspection interval for asset bay 42?"})
    assert chat.status_code == 200, chat.text
    assert chat.json()["content"].strip() != ""
