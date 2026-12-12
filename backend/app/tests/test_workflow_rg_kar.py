"""End-to-end synthetic workflow test mirroring Section 17 demonstration steps.

Uses synthetic test records only; does not fabricate real RG Kar case evidence.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.intelligence.grounding import INSUFFICIENT_EVIDENCE_MESSAGE
from app.tests.conftest import make_text_pdf


def test_synthetic_demonstration_workflow_steps_1_to_13(
    client: TestClient, investigator_headers
):
    # Step 1: Investigator creates case
    case = client.post(
        "/api/cases",
        headers=investigator_headers,
        json={
            "title": "RG Kar Medical College Investigation — 2024",
            "description": "Synthetic demonstration workflow using placeholder test records.",
            "country": "India",
            "state": "West Bengal",
            "district": "Kolkata",
            "incident_date": "2024-08-09",
        },
    ).json()
    case_id = case["id"]

    # Step 2-5: Upload synthetic placeholder documents, process, extract entities/evidence/connections
    synthetic_order = make_text_pdf(
        [
            "SYNTHETIC TEST RECORD — Court Order Summary dated 2024-08-13. "
            "The High Court directed preservation of CCTV footage and forensic exhibits from Seminar Hall.",
        ]
    )
    synthetic_forensic = make_text_pdf(
        [
            "SYNTHETIC TEST RECORD — Forensic Report dated 2024-08-18. "
            "Physical swab Exhibit S-10 recovered from Seminar Hall underwent DNA analysis at CFSL Kolkata."
        ]
    )

    up = client.post(
        f"/api/cases/{case_id}/documents",
        headers=investigator_headers,
        files=[
            ("files", ("synthetic_court_order.pdf", synthetic_order, "application/pdf")),
            ("files", ("synthetic_forensic_report.pdf", synthetic_forensic, "application/pdf")),
        ],
    )
    assert up.status_code == 202

    # Step 6-8: Ask about forensic evidence -> grounded answer with citations
    q1 = client.post(
        f"/api/cases/{case_id}/chat",
        headers=investigator_headers,
        json={"question": "What forensic evidence is documented in this investigation?"},
    ).json()
    assert "Exhibit S-10" in q1["answer"] or "DNA" in q1["answer"]
    assert "[Document: synthetic_forensic_report.pdf | Page: 1]" in q1["answer"]

    # Step 9-10: Check documented connections and supporting sources
    conns = client.get(f"/api/cases/{case_id}/connections", headers=investigator_headers).json()
    assert len(conns) >= 1
    q2 = client.post(
        f"/api/cases/{case_id}/chat",
        headers=investigator_headers,
        json={"question": "Which documents support the Seminar Hall and CFSL DNA connection?"},
    ).json()
    assert "[Document:" in q2["answer"]

    # Step 11-12: Ask unanswerable question -> explicit acknowledgement
    q3 = client.post(
        f"/api/cases/{case_id}/chat",
        headers=investigator_headers,
        json={"question": "What was the serial number of the witness's train ticket?"},
    ).json()
    assert q3["answer"] == INSUFFICIENT_EVIDENCE_MESSAGE

    # Step 13: Investigator reviews summary and manually updates status
    summary = client.get(f"/api/cases/{case_id}/summary", headers=investigator_headers).json()
    assert summary["documents_processed"] == 2
    assert summary["case_status"] == "UNDER_REVIEW"

    updated = client.patch(
        f"/api/cases/{case_id}/status",
        headers=investigator_headers,
        json={
            "status": "INVESTIGATION_ONGOING",
            "reason": "Synthetic workflow verified; continuing review.",
        },
    ).json()
    assert updated["status"] == "INVESTIGATION_ONGOING"
