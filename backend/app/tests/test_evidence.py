"""Tests for entity extraction, ambiguity preservation, timeline, connections, and gap analysis."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.tests.conftest import make_text_pdf


def test_entities_ambiguity_preservation_and_epistemic_distinction(
    client: TestClient, investigator_headers
):
    case_id = client.post(
        "/api/cases",
        headers=investigator_headers,
        json={"title": "Entity & Ambiguity Case"},
    ).json()["id"]

    pdf = make_text_pdf(
        [
            "Witness PW-1 stated that Dr. A. Roy was on duty at Metro Hospital on 2024-08-09. "
            "Dr. S. Roy conducted the initial examination. "
            "The complainant alleged that Accused R. Das entered the Seminar Room. "
            "The High Court directed CFSL Kolkata to submit the forensic report."
        ]
    )
    up = client.post(
        f"/api/cases/{case_id}/documents",
        headers=investigator_headers,
        files={"file": ("case_record.pdf", pdf, "application/pdf")},
    )
    assert up.status_code == 202

    entities = client.get(f"/api/cases/{case_id}/entities", headers=investigator_headers).json()
    people = [e for e in entities if e["category"] == "PERSON"]
    names = [p["name"] for p in people]

    # Ambiguity preservation: two people sharing surname "Roy" must NOT be merged
    assert any("A. Roy" in n for n in names)
    assert any("S. Roy" in n for n in names)
    roy_entries = [p for p in people if "Roy" in p["name"]]
    assert all(p["is_ambiguous"] is True for p in roy_entries)

    # Epistemic distinction preserved
    allegations = [e for e in entities if e["epistemic_status"] == "allegation"]
    judicial = [e for e in entities if e["epistemic_status"] == "judicial_finding"]
    assert len(allegations) >= 1
    assert len(judicial) >= 1


def test_evidence_connections_graph_and_no_cooccurrence_linking(
    client: TestClient, investigator_headers
):
    case_id = client.post(
        "/api/cases",
        headers=investigator_headers,
        json={"title": "Connection Engine Case"},
    ).json()["id"]

    # Two unrelated items in Doc 1 should NOT be connected purely by co-occurrence,
    # while Location -> Evidence recovery -> Forensic examination MUST connect cleanly.
    doc1 = make_text_pdf(
        [
            "Seizure Memo: Biological blood stains swab Exhibit B-1 was recovered from Seminar Room on 2024-08-09. "
            "Separately, digital CCTV footage from Main Gate was awaited and remains missing."
        ]
    )
    doc2 = make_text_pdf(
        [
            "Forensic Examination Report: CFSL DNA profiling report dated August 2024 examined biological swabs collected from Seminar Room. "
            "Note: Annexure C-4 duty register is not enclosed."
        ]
    )

    client.post(
        f"/api/cases/{case_id}/documents",
        headers=investigator_headers,
        files=[
            ("files", ("seizure_memo.pdf", doc1, "application/pdf")),
            ("files", ("forensic_report.pdf", doc2, "application/pdf")),
        ],
    )

    evidence = client.get(f"/api/cases/{case_id}/evidence", headers=investigator_headers).json()
    assert len(evidence) >= 3

    conns = client.get(f"/api/cases/{case_id}/connections", headers=investigator_headers).json()
    recovery_links = [c for c in conns if c["relationship_type"] == "RECOVERY_TO_FORENSIC_EXAMINATION"]
    assert len(recovery_links) >= 1
    link = recovery_links[0]
    assert link["verification_status"] == "PENDING_REVIEW"
    assert link["suggested_by_ai"] is True
    assert link["supporting_page_number"] == 1
    assert "Seminar Room" in link["supporting_passage"]

    # Verify unrelated CCTV (Main Gate) is NOT linked to DNA (Seminar Room)
    cctv_ids = {e["id"] for e in evidence if e["category"] == "cctv"}
    dna_ids = {e["id"] for e in evidence if e["category"] == "dna"}
    for c in conns:
        assert not (
            (c["source_evidence_id"] in cctv_ids and c["target_evidence_id"] in dna_ids)
            or (c["source_evidence_id"] in dna_ids and c["target_evidence_id"] in cctv_ids)
        )

    # Investigator verifies the connection
    verify_resp = client.post(
        f"/api/cases/{case_id}/connections/{link['id']}/verify",
        headers=investigator_headers,
        json={
            "decision": "VERIFIED",
            "classification": "EXPLICITLY_DOCUMENTED",
            "note": "Verified against seizure memo and CFSL report.",
        },
    )
    assert verify_resp.status_code == 200
    assert verify_resp.json()["verification_status"] == "VERIFIED"
    assert verify_resp.json()["verified_by"] == "jane_investigator"

    # NetworkX Graph output
    graph = client.get(f"/api/cases/{case_id}/graph", headers=investigator_headers).json()
    assert graph["node_count"] >= 3
    assert graph["edge_count"] >= 1

    # Missing information & timeline precision
    timeline = client.get(f"/api/cases/{case_id}/timeline", headers=investigator_headers).json()
    precisions = {ev["date_precision"] for ev in timeline}
    assert "exact_date" in precisions
    assert "month_year" in precisions

    missing = client.get(f"/api/cases/{case_id}/missing-information", headers=investigator_headers).json()
    assert len(missing["referenced_unavailable_documents"]) >= 1
    assert len(missing["incomplete_evidence_items"]) >= 1


def test_contradiction_detection_flags_conflicting_dates_neutrally(
    client: TestClient, investigator_headers
):
    case_id = client.post(
        "/api/cases",
        headers=investigator_headers,
        json={"title": "Contradiction Case"},
    ).json()["id"]

    doc_a = make_text_pdf(["FIR was registered and body was found on 2024-08-09. Witness PW-1 stated the corridor light was working at 03:30."])
    doc_b = make_text_pdf(["Supplementary memo notes body was found on 2024-08-10. Witness PW-2 stated the corridor light was not working at 04:15."])

    client.post(
        f"/api/cases/{case_id}/documents",
        headers=investigator_headers,
        files=[
            ("files", ("doc_a.pdf", doc_a, "application/pdf")),
            ("files", ("doc_b.pdf", doc_b, "application/pdf")),
        ],
    )

    contradictions = client.get(f"/api/cases/{case_id}/contradictions", headers=investigator_headers).json()
    assert len(contradictions["conflicting_dates"]) >= 2
    assert "does not determine witness truthfulness" in contradictions["disclaimer"].lower()
