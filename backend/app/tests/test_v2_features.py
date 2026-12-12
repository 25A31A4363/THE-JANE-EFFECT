"""Comprehensive V2.0 tests: AI providers, jobs, graph paths, SSE streaming, notes, and grounding evaluation."""

from __future__ import annotations

import io
import time

from fastapi.testclient import TestClient
from PIL import Image

from app.intelligence.grounding import INSUFFICIENT_EVIDENCE_MESSAGE
from app.services import ocr_service
from app.tests.conftest import make_text_pdf, register_and_login


def _make_png_bytes() -> bytes:
    img = Image.new("RGB", (400, 120), color=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_ai_status_and_cloud_gate(client: TestClient, monkeypatch):
    from app.config import get_settings

    # Default retrieval-only mode in test fixture
    resp = client.get("/api/system/ai-status")
    assert resp.status_code == 200
    data = resp.json()
    assert data["active_provider"] == "retrieval_only"
    assert data["available"] is True

    # Cloud provider blocked when ALLOW_CLOUD_PROCESSING=false
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
    monkeypatch.setenv("ALLOW_CLOUD_PROCESSING", "false")
    get_settings.cache_clear()
    blocked = client.get("/api/system/ai-status").json()
    assert blocked["active_provider"] == "gemini"
    assert blocked["available"] is False
    assert any("ALLOW_CLOUD_PROCESSING=false" in err for err in blocked["configuration_errors"])

    # Readiness check (returns 'degraded' honestly when cloud AI disabled / OCR absent, never fake 'ready')
    ready = client.get("/api/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] in {"ready", "degraded"}
    assert ready.json()["database"] == "connected"
    assert ready.json()["vector_store"]["available"] is True
    get_settings.cache_clear()


def test_refresh_token_rotation_and_logout_revocation(client: TestClient):
    reg = client.post(
        "/api/auth/register",
        json={
            "username": "session_user",
            "full_name": "Session User",
            "password": "StrongPassword123!",
            "role": "viewer",
        },
    )
    assert reg.status_code == 201, reg.text
    login = client.post(
        "/api/auth/login",
        json={"username": "session_user", "password": "StrongPassword123!"},
    ).json()
    refresh_1 = login["refresh_token"]
    assert refresh_1

    refreshed = client.post("/api/auth/refresh", json={"refresh_token": refresh_1})
    assert refreshed.status_code == 200
    refresh_2 = refreshed.json()["refresh_token"]
    assert refresh_2 != refresh_1

    # Old rotated token cannot be reused
    reuse = client.post("/api/auth/refresh", json={"refresh_token": refresh_1})
    assert reuse.status_code == 401

    # Logout revokes active refresh token
    headers = {"Authorization": f"Bearer {refreshed.json()['access_token']}"}
    out = client.post("/api/auth/logout", headers=headers, json={"refresh_token": refresh_2})
    assert out.status_code == 200
    assert client.post("/api/auth/refresh", json={"refresh_token": refresh_2}).status_code == 401


def test_cross_case_authorization_blocks_other_investigators(client: TestClient, investigator_headers):
    case_id = client.post(
        "/api/cases",
        headers=investigator_headers,
        json={"title": "Restricted Case"},
    ).json()["id"]

    other_headers = register_and_login(client, username="other_investigator", role="investigator")
    assert client.get(f"/api/cases/{case_id}", headers=other_headers).status_code == 403
    assert client.post(
        f"/api/cases/{case_id}/chat",
        headers=other_headers,
        json={"question": "What is in this case?"},
    ).status_code == 403
    assert client.post(
        f"/api/cases/{case_id}/search",
        headers=other_headers,
        json={"query": "evidence"},
    ).status_code == 403


def test_duplicate_detection_corrupted_pdf_png_ocr_and_synchronized_deletion(
    client: TestClient,
    investigator_headers,
    monkeypatch,
):
    case_id = client.post(
        "/api/cases",
        headers=investigator_headers,
        json={"title": "Lifecycle & Sync Case"},
    ).json()["id"]

    pdf_bytes = make_text_pdf(
        ["In the High Court: Judgment ordered forensic examination of Exhibit Z-77 recovered from Room 102."]
    )

    # First upload
    up1 = client.post(
        f"/api/cases/{case_id}/documents",
        headers=investigator_headers,
        files={"file": ("court_judgment.pdf", pdf_bytes, "application/pdf")},
        data={"provenance": "high_court_portal", "source_url": "https://example.invalid/order.pdf"},
    )
    assert up1.status_code == 202
    doc1 = up1.json()[0]
    doc1_id = doc1["id"]
    job1_id = doc1["job_id"]
    assert job1_id is not None

    job_status = client.get(f"/api/jobs/{job1_id}", headers=investigator_headers).json()
    assert job_status["status"] == "COMPLETED"

    # Duplicate upload detection
    up_dup = client.post(
        f"/api/cases/{case_id}/documents",
        headers=investigator_headers,
        files={"file": ("copy_judgment.pdf", pdf_bytes, "application/pdf")},
    ).json()[0]
    assert up_dup["duplicate_of_document_id"] == doc1_id

    # Classification & manual override + download
    assert client.get(f"/api/documents/{doc1_id}", headers=investigator_headers).json()["classification"] == "court_judgment"
    reclass = client.patch(
        f"/api/documents/{doc1_id}/classification",
        headers=investigator_headers,
        json={"classification": "court_order", "verified": True},
    )
    assert reclass.status_code == 200
    assert reclass.json()["classification"] == "court_order"
    assert client.get(f"/api/documents/{doc1_id}/download", headers=investigator_headers).status_code == 200

    # PNG supporting image upload with mocked OCR
    monkeypatch.setattr(
        ocr_service.pytesseract,
        "image_to_string",
        lambda _img, lang="eng": "Seizure Memo: Exhibit IMG-55 photographed at Main Corridor.",
    )
    png_up = client.post(
        f"/api/cases/{case_id}/documents",
        headers=investigator_headers,
        files={"file": ("evidence_photo.png", _make_png_bytes(), "image/png")},
    )
    assert png_up.status_code == 202
    assert client.get(f"/api/documents/{png_up.json()[0]['id']}/pages/1", headers=investigator_headers).json()["ocr_applied"] is True

    # Corrupted PDF fails explicitly without faking success
    bad_pdf = client.post(
        f"/api/cases/{case_id}/documents",
        headers=investigator_headers,
        files={"file": ("corrupted.pdf", b"%PDF-1.4\n%%CORRUPTED_TRUNCATED_BODY", "application/pdf")},
    ).json()[0]
    bad_status = client.get(f"/api/documents/{bad_pdf['id']}/status", headers=investigator_headers).json()
    assert bad_status["processing_status"] == "FAILED"

    # Job retry & cancel
    retry_resp = client.post(f"/api/jobs/{job1_id}/retry", headers=investigator_headers)
    assert retry_resp.status_code == 200
    assert retry_resp.json()["retry_count"] == 1

    # Controlled deletion removes evidence from chatbot retrieval immediately
    pre_chat = client.post(
        f"/api/cases/{case_id}/chat",
        headers=investigator_headers,
        json={"question": "What was documented about Exhibit Z-77?"},
    ).json()
    assert "Exhibit Z-77" in pre_chat["answer"]

    del_resp = client.delete(f"/api/documents/{doc1_id}", headers=investigator_headers)
    assert del_resp.status_code == 200

    post_chat = client.post(
        f"/api/cases/{case_id}/chat",
        headers=investigator_headers,
        json={"question": "What was documented about Exhibit Z-77?"},
    ).json()
    assert post_chat["answer"] == INSUFFICIENT_EVIDENCE_MESSAGE


def test_orchestrator_greeting_followup_sse_streaming_graph_path_and_workspace(
    client: TestClient, investigator_headers
):
    case_id = client.post(
        "/api/cases",
        headers=investigator_headers,
        json={"title": "Orchestrator & Graph Case"},
    ).json()["id"]

    # Greeting without unnecessary retrieval
    greet = client.post(
        f"/api/cases/{case_id}/chat",
        headers=investigator_headers,
        json={"question": "Hi"},
    ).json()
    assert "Which part of the investigation" in greet["answer"]
    conv_id = greet["conversation_id"]

    doc1 = make_text_pdf(
        [
            "Witness PW-3 stated that blood stained spectacles Exhibit E-1 were recovered from Seminar Hall on 2024-08-09.",
        ]
    )
    doc2 = make_text_pdf(
        [
            "CFSL Forensic Report: Forensic examination of biological sample recovered from Seminar Hall recorded DNA analysis.",
        ]
    )
    up = client.post(
        f"/api/cases/{case_id}/documents",
        headers=investigator_headers,
        files=[
            ("files", ("witness_pw3.pdf", doc1, "application/pdf")),
            ("files", ("cfsl_dna.pdf", doc2, "application/pdf")),
        ],
    ).json()
    doc1_id = up[0]["id"]

    # Turn 1: Witness statement
    t1 = client.post(
        f"/api/cases/{case_id}/chat",
        headers=investigator_headers,
        json={"question": "What did Witness PW-3 state?", "conversation_id": conv_id},
    ).json()
    assert "Exhibit E-1" in t1["answer"]
    assert len(t1["claims"]) >= 1
    assert len(t1["citations"]) >= 1
    assert t1["citations"][0]["source_id"].startswith("src_")

    # Turn 2: Follow-up resolution
    t2 = client.post(
        f"/api/cases/{case_id}/chat",
        headers=investigator_headers,
        json={"question": "Which document supports that?", "conversation_id": conv_id},
    ).json()
    assert "[Document: witness_pw3.pdf | Page: 1]" in t2["answer"]

    # SSE Streaming endpoint
    stream_resp = client.post(
        f"/api/cases/{case_id}/chat/stream",
        headers=investigator_headers,
        json={"question": "What forensic examination was recorded?", "conversation_id": conv_id},
    )
    assert stream_resp.status_code == 200
    body_text = stream_resp.text
    assert "event: state" in body_text
    assert "event: retrieval_complete" in body_text
    assert "event: verification_complete" in body_text
    assert "event: final_response" in body_text

    # Hybrid & semantic search
    s_hybrid = client.post(
        f"/api/cases/{case_id}/search",
        headers=investigator_headers,
        json={"query": "Seminar Hall spectacles"},
    ).json()
    assert s_hybrid["total_hits"] >= 1
    s_sem = client.post(
        f"/api/cases/{case_id}/search/semantic",
        headers=investigator_headers,
        json={"query": "forensic DNA sample"},
    ).json()
    assert s_sem["total_hits"] >= 1

    # Knowledge Graph Path query
    ev_items = client.get(f"/api/cases/{case_id}/evidence", headers=investigator_headers).json()
    path_resp = client.post(
        f"/api/cases/{case_id}/graph/path",
        headers=investigator_headers,
        json={"source_node_id": ev_items[0]["id"], "target_node_id": doc1_id, "max_depth": 4},
    ).json()
    assert path_resp["found"] is True

    # Investigator notes, bookmarks, review, report & audit
    note = client.post(
        f"/api/cases/{case_id}/notes",
        headers=investigator_headers,
        json={"title": "Follow-up Check", "content": "Verify Exhibit E-1 chain of custody.", "linked_document_id": doc1_id},
    ).json()
    assert note["note_origin"] == "INVESTIGATOR_CREATED_NOTE"

    bm = client.post(
        f"/api/cases/{case_id}/bookmarks",
        headers=investigator_headers,
        json={"target_type": "evidence", "target_id": ev_items[0]["id"], "label": "Key Exhibit"},
    )
    assert bm.status_code == 201

    ev_review = client.post(
        f"/api/evidence/{ev_items[0]['id']}/review",
        headers=investigator_headers,
        json={"decision": "VERIFIED", "note": "Confirmed against original scan."},
    )
    assert ev_review.status_code == 200
    assert ev_review.json()["review_status"] == "VERIFIED"

    report = client.get(f"/api/cases/{case_id}/report", headers=investigator_headers).json()
    assert len(report["document_inventory"]) == 2
    assert len(report["investigator_notes"]) == 1
    assert "not officially endorsed" in report["disclaimer"].lower()

    audit = client.get(f"/api/cases/{case_id}/audit", headers=investigator_headers).json()
    assert len(audit) >= 3


def test_grounding_evaluation_suite_metrics(client: TestClient, investigator_headers):
    """Automated grounding benchmark measuring citation validity, claim support, isolation, and latency."""
    case_1 = client.post("/api/cases", headers=investigator_headers, json={"title": "Eval Case 1"}).json()["id"]
    case_2 = client.post("/api/cases", headers=investigator_headers, json={"title": "Eval Case 2"}).json()["id"]

    pdf_1 = make_text_pdf(["Forensic Report: Blood swab Exhibit G-9 from Corridor was tested for DNA at CFSL."])
    pdf_2 = make_text_pdf(["Witness Statement: Blue backpack Exhibit Z-99 was left at Platform 4."])

    client.post(f"/api/cases/{case_1}/documents", headers=investigator_headers, files={"file": ("eval1.pdf", pdf_1, "application/pdf")})
    client.post(f"/api/cases/{case_2}/documents", headers=investigator_headers, files={"file": ("eval2.pdf", pdf_2, "application/pdf")})

    t0 = time.perf_counter()
    supported = client.post(
        f"/api/cases/{case_1}/chat",
        headers=investigator_headers,
        json={"question": "What did CFSL test from Corridor?"},
    ).json()
    latency_ms = (time.perf_counter() - t0) * 1000.0

    unanswerable = client.post(
        f"/api/cases/{case_1}/chat",
        headers=investigator_headers,
        json={"question": "What was the suspect's bank balance?"},
    ).json()
    cross_case = client.post(
        f"/api/cases/{case_1}/chat",
        headers=investigator_headers,
        json={"question": "Where was the blue backpack Exhibit Z-99 left?"},
    ).json()

    assert supported["grounding"]["grounding_score"] == 1.0
    assert supported["grounding"]["supported_claims"] >= 1
    assert all(c["filename"] == "eval1.pdf" for c in supported["citations"])
    assert unanswerable["answer"] == INSUFFICIENT_EVIDENCE_MESSAGE
    assert cross_case["answer"] == INSUFFICIENT_EVIDENCE_MESSAGE
    assert latency_ms < 5000.0
