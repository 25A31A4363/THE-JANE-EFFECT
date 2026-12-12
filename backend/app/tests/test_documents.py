"""Tests for multi-document PDF ingestion, OCR processing, failed-page reporting, and upload security."""

from __future__ import annotations

import hashlib

from fastapi.testclient import TestClient

from app.services import ocr_service
from app.tests.conftest import make_scanned_image_pdf, make_text_pdf


def test_multi_pdf_ingestion_preserves_pages_and_hashes(client: TestClient, investigator_headers):
    case_id = client.post(
        "/api/cases",
        headers=investigator_headers,
        json={"title": "Ingestion Test Case", "state": "West Bengal", "district": "Kolkata"},
    ).json()["id"]

    pdf1 = make_text_pdf(
        [
            "Page one of seizure memo. Investigating Officer Inspector A. Sen seized Exhibit A-1 from Seminar Hall on 2024-08-09.",
            "Page two of seizure memo. Biological swab Sample B-2 was sealed and forwarded to CFSL Kolkata.",
        ]
    )
    pdf2 = make_text_pdf(
        [
            "Forensic examination report dated 2024-08-14. CFSL Forensic Expert Dr. R. Verma examined Sample B-2 from Seminar Hall.",
        ]
    )

    resp = client.post(
        f"/api/cases/{case_id}/documents",
        headers=investigator_headers,
        files=[
            ("files", ("seizure_memo.pdf", pdf1, "application/pdf")),
            ("files", ("cfsl_report.pdf", pdf2, "application/pdf")),
        ],
    )
    assert resp.status_code == 202, resp.text
    docs = resp.json()
    assert len(docs) == 2

    expected_sha1 = hashlib.sha256(pdf1).hexdigest()
    assert docs[0]["sha256_hash"] == expected_sha1

    doc1_id = docs[0]["id"]
    status_resp = client.get(f"/api/documents/{doc1_id}/status", headers=investigator_headers)
    assert status_resp.status_code == 200
    assert status_resp.json()["processing_status"] == "COMPLETED"
    assert status_resp.json()["page_count"] == 2

    page2_resp = client.get(f"/api/documents/{doc1_id}/pages/2", headers=investigator_headers)
    assert page2_resp.status_code == 200
    assert "Sample B-2" in page2_resp.json()["extracted_text"]
    assert page2_resp.json()["page_number"] == 2


def test_scanned_pdf_ocr_and_failure_reporting(
    client: TestClient,
    investigator_headers,
    monkeypatch,
):
    case_id = client.post(
        "/api/cases",
        headers=investigator_headers,
        json={"title": "OCR Test Case"},
    ).json()["id"]

    scanned_pdf = make_scanned_image_pdf("Witness PW-1 stated he saw Exhibit X-9 at Corridor.")

    # 1) Simulate working Tesseract OCR output
    monkeypatch.setattr(
        ocr_service.pytesseract,
        "image_to_string",
        lambda _img, lang="eng": "Witness PW-1 stated on 2024-08-10 that Exhibit X-9 was recovered from Corridor.",
    )
    resp = client.post(
        f"/api/cases/{case_id}/documents",
        headers=investigator_headers,
        files={"file": ("scanned_statement.pdf", scanned_pdf, "application/pdf")},
    )
    assert resp.status_code == 202
    doc_id = resp.json()[0]["id"]

    status_resp = client.get(f"/api/documents/{doc_id}/status", headers=investigator_headers).json()
    assert status_resp["processing_status"] == "COMPLETED"
    assert status_resp["ocr_pages"] == [1]

    page_resp = client.get(f"/api/documents/{doc_id}/pages/1", headers=investigator_headers).json()
    assert page_resp["ocr_applied"] is True
    assert page_resp["extraction_method"] == "tesseract_ocr"
    assert "Exhibit X-9" in page_resp["extracted_text"]

    # 2) Simulate missing Tesseract executable -> must report failed page, never silently discard
    def _raise_missing(_img, lang="eng"):
        raise ocr_service.pytesseract.TesseractNotFoundError()

    monkeypatch.setattr(ocr_service.pytesseract, "image_to_string", _raise_missing)
    scanned_pdf_2 = make_scanned_image_pdf("Distinct unreadable scan page 2.")
    resp2 = client.post(
        f"/api/cases/{case_id}/documents",
        headers=investigator_headers,
        files={"file": ("unreadable_scan.pdf", scanned_pdf_2, "application/pdf")},
    )
    assert resp2.status_code == 202
    doc2_id = resp2.json()[0]["id"]
    status2 = client.get(f"/api/documents/{doc2_id}/status", headers=investigator_headers).json()
    assert status2["processing_status"] == "COMPLETED_WITH_WARNINGS"
    assert len(status2["failed_pages"]) == 1
    assert status2["failed_pages"][0]["page_number"] == 1


def test_invalid_uploads_rejected(client: TestClient, investigator_headers):
    case_id = client.post(
        "/api/cases",
        headers=investigator_headers,
        json={"title": "Upload Validation Case"},
    ).json()["id"]

    # Disallowed extension
    bad_ext = client.post(
        f"/api/cases/{case_id}/documents",
        headers=investigator_headers,
        files={"file": ("malware.exe", b"MZ1234", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    # Fake PDF header
    fake_pdf = client.post(
        f"/api/cases/{case_id}/documents",
        headers=investigator_headers,
        files={"file": ("fake.pdf", b"NOT_A_REAL_PDF_CONTENT", "application/pdf")},
    )
    assert fake_pdf.status_code == 400

    # Empty file
    empty_pdf = client.post(
        f"/api/cases/{case_id}/documents",
        headers=investigator_headers,
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert empty_pdf.status_code == 400

    # Path traversal filename gets safely stripped and cannot escape upload root
    valid_pdf = make_text_pdf(["Valid text inside a file uploaded with traversal filename attempt."])
    traversal_resp = client.post(
        f"/api/cases/{case_id}/documents",
        headers=investigator_headers,
        files={"file": ("../../outside/safe_name.pdf", valid_pdf, "application/pdf")},
    )
    assert traversal_resp.status_code == 202
    assert traversal_resp.json()[0]["original_filename"] == "safe_name.pdf"
