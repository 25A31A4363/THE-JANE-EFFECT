"""Adversarial QA, security, Truth Gate quote/attribution, and failure-recovery tests."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.intelligence.grounding import INSUFFICIENT_EVIDENCE_MESSAGE
from app.intelligence.validation import validate_and_sanitize_claims
from app.services import retrieval_service
from app.services.auth_service import redact_sensitive_info
from app.tests.conftest import make_text_pdf


def test_vector_db_unavailable_degrades_gracefully_to_fts5(
    client: TestClient, investigator_headers, monkeypatch
):
    case_id = client.post(
        "/api/cases",
        headers=investigator_headers,
        json={"title": "Vector DB Outage Case"},
    ).json()["id"]

    # Simulate ChromaDB failure during both indexing and retrieval
    def _chroma_down(_dir):
        raise RuntimeError("Simulated ChromaDB outage")

    monkeypatch.setattr(retrieval_service, "_get_chroma_collection", _chroma_down)

    pdf = make_text_pdf(["Toxicology memorandum recorded presence of benzodiazepine residue in Exhibit T-5."])
    up = client.post(
        f"/api/cases/{case_id}/documents",
        headers=investigator_headers,
        files={"file": ("toxicology_t5.pdf", pdf, "application/pdf")},
    )
    assert up.status_code == 202
    doc_id = up.json()[0]["id"]
    assert client.get(f"/api/documents/{doc_id}/status", headers=investigator_headers).json()["processing_status"] == "COMPLETED"

    # Keyword / FTS5 retrieval still answers with verifiable citation
    chat = client.post(
        f"/api/cases/{case_id}/chat",
        headers=investigator_headers,
        json={"question": "What did toxicology memorandum record about Exhibit T-5?"},
    ).json()
    assert "[Document: toxicology_t5.pdf | Page: 1]" in chat["answer"]
    assert "benzodiazepine" in chat["answer"].lower()


def test_oversized_upload_rejected_and_empty_case_handled(
    client: TestClient, investigator_headers, monkeypatch
):
    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    get_settings.cache_clear()

    case_id = client.post(
        "/api/cases",
        headers=investigator_headers,
        json={"title": "Empty & Oversize Case"},
    ).json()["id"]

    # Empty case must return honest insufficient evidence response
    empty_chat = client.post(
        f"/api/cases/{case_id}/chat",
        headers=investigator_headers,
        json={"question": "What evidence exists?"},
    ).json()
    assert empty_chat["answer"] == INSUFFICIENT_EVIDENCE_MESSAGE
    assert empty_chat["assistant_state"] == "uncertain"

    # >1 MB upload must return 413
    oversized = b"%PDF-1.4\n" + (b"A" * (1024 * 1024 + 100))
    up = client.post(
        f"/api/cases/{case_id}/documents",
        headers=investigator_headers,
        files={"file": ("huge.pdf", oversized, "application/pdf")},
    )
    assert up.status_code == 413
    get_settings.cache_clear()


def test_truth_gate_rejects_fabricated_quotes_and_preserves_attribution():
    chunks = [
        {
            "document_id": "d1",
            "document_version": 1,
            "original_filename": "fir_record.pdf",
            "page_number": 2,
            "text": "The complainant alleged that Person X entered Ward 4 around midnight.",
        }
    ]
    # Fabricated quote not present in stored passage -> rejected
    bad_quote = (
        'The record states "Person X confessed to everything in writing" [Document: fir_record.pdf | Page: 2].'
    )
    sanitized_q, report_q, _, _ = validate_and_sanitize_claims(bad_quote, chunks)
    assert sanitized_q == INSUFFICIENT_EVIDENCE_MESSAGE
    assert report_q.insufficient_evidence is True

    # Unattributed assertion derived from an allegation source -> attribution preserved
    unattributed = "Person X entered Ward 4 around midnight [Document: fir_record.pdf | Page: 2]."
    sanitized_a, report_a, claims_a, _ = validate_and_sanitize_claims(unattributed, chunks)
    assert "attributed" in sanitized_a.lower()
    assert claims_a[0].verification_status == "ATTRIBUTED_STATEMENT"
    assert report_a.supported_claims == 1


def test_pii_redaction_and_production_secret_validation(monkeypatch):
    masked = redact_sensitive_info(
        {
            "api_key": "sk-secret1234567890",
            "note": "Contact user@example.com or +91 9876543210 with Bearer eyJhbGciOiJIUzI1NiJ9.abc.def",
        }
    )
    assert masked["api_key"] == "[REDACTED]"
    assert "user@example.com" not in masked["note"]
    assert "9876543210" not in masked["note"]
    assert "eyJhbGciOiJIUzI1NiJ9" not in masked["note"]

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET", "dev-only-ephemeral-secret-change-in-production-0123456789abcdef")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="Insecure default JWT_SECRET"):
        get_settings().validate_startup()
    get_settings.cache_clear()
