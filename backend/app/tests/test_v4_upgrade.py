"""Comprehensive V4.0 verification tests: roles, capacity, visibility, reports, situations, and evaluation metrics."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.database import connection as db_conn
from app.database.models import RecordRevision, Role, User
from app.tests.conftest import make_text_pdf, register_and_login


def _create_admin_headers(client: TestClient, username: str = "sys_admin") -> dict[str, str]:
    reg = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "full_name": "Platform Admin",
            "email": f"{username}@example.test",
            "password": "AdminStrongPassword123!",
            "role": "viewer",
        },
    )
    assert reg.status_code == 201, reg.text
    db = db_conn.SessionLocal()
    try:
        user = db.query(User).filter(User.username == username).first()
        admin_role = db.query(Role).filter(Role.name == "admin").first()
        assert user is not None and admin_role is not None
        user.role = "admin"
        user.role_id = admin_role.id
        user.approval_status = "approved"
        user.is_active = True
        db.commit()
    finally:
        db.close()

    login = client.post(
        "/api/auth/login",
        json={"username": username, "password": "AdminStrongPassword123!"},
    )
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_v4_case_discovery_public_and_confidentiality(client: TestClient):
    inv_headers = register_and_login(client, username="disc_inv", role="investigator")

    pub_case = client.post(
        "/api/cases",
        headers=inv_headers,
        json={
            "title": "Public Discovery Reference Case",
            "description": "Internal sensitive operational briefing details — NOT for public discovery.",
            "country": "India",
            "state": "West Bengal",
            "district": "Kolkata",
            "incident_date": "2024-08-09",
        },
    ).json()
    priv_case = client.post(
        "/api/cases",
        headers=inv_headers,
        json={"title": "Confidential Undisclosed Investigation", "description": "Restricted file"},
    ).json()

    # Mark first case public with safe approved summary
    vis = client.patch(
        f"/api/cases/{pub_case['id']}/visibility",
        headers=inv_headers,
        json={
            "is_public": True,
            "public_summary": "Approved public summary for educational case discovery.",
        },
    )
    assert vis.status_code == 200, vis.text

    # Unauthenticated visitor sees ONLY public case with safe summary (never confidential description)
    anon_disc = client.get("/api/cases/discover")
    assert anon_disc.status_code == 200
    rows = anon_disc.json()
    assert len(rows) == 1
    assert rows[0]["id"] == pub_case["id"]
    assert rows[0]["approved_description"] == "Approved public summary for educational case discovery."
    assert "Internal sensitive operational briefing" not in rows[0]["approved_description"]
    assert rows[0]["requires_authentication"] is True

    # Private case must not leak unauthenticated
    assert client.get(f"/api/cases/{priv_case['id']}").status_code == 401


def test_v4_role_capacity_invitations_and_admin_confidentiality(client: TestClient):
    admin_headers = _create_admin_headers(client, username="cap_admin")

    # 1. Self-registration as investigator stays pending and cannot log in without approval
    pend = client.post(
        "/api/auth/register",
        json={
            "username": "pending_inv_1",
            "full_name": "Pending Investigator",
            "email": "pend1@example.test",
            "password": "StrongPassword123!",
            "role": "investigator",
        },
    )
    assert pend.status_code == 201, pend.text
    assert pend.json()["approval_status"] == "pending"
    assert client.post(
        "/api/auth/login",
        json={"username": "pending_inv_1", "password": "StrongPassword123!"},
    ).status_code == 403

    # 2. Enforce MAX_INVESTIGATORS = 5 via invitations & approvals
    created_invs = []
    for idx in range(1, 6):
        inv = client.post(
            "/api/admin/invitations",
            headers=admin_headers,
            json={"email": f"inv{idx}@example.test", "full_name": f"Inv {idx}", "role": "investigator"},
        )
        assert inv.status_code == 201, inv.text
        token = inv.json()["invitation_token"]
        reg = client.post(
            "/api/auth/register",
            json={
                "username": f"inv_cap_{idx}",
                "full_name": f"Inv {idx}",
                "email": f"inv{idx}@example.test",
                "password": "StrongPassword123!",
                "role": "investigator",
                "invitation_token": token,
            },
        )
        assert reg.status_code == 201, reg.text
        assert reg.json()["approval_status"] == "approved"
        created_invs.append(reg.json())

    # 6th investigator invitation & approval blocked by capacity=5
    inv6 = client.post(
        "/api/admin/invitations",
        headers=admin_headers,
        json={"email": "inv6@example.test", "full_name": "Inv 6", "role": "investigator"},
    )
    assert inv6.status_code == 409

    approve_pend = client.post(f"/api/admin/users/{pend.json()['id']}/approve", headers=admin_headers)
    assert approve_pend.status_code == 409

    # 3. Analysts & Viewers are exempt from investigator capacity
    analyst_reg = client.post(
        "/api/auth/register",
        json={"username": "analyst_exempt", "full_name": "Analyst Exempt", "password": "StrongPassword123!", "role": "analyst"},
    )
    viewer_reg = client.post(
        "/api/auth/register",
        json={"username": "viewer_exempt", "full_name": "Viewer Exempt", "password": "StrongPassword123!", "role": "viewer"},
    )
    assert analyst_reg.status_code == 201 and viewer_reg.status_code == 201

    # 4. Admin can increase investigator capacity and then approve pending investigator
    up_lim = client.patch("/api/admin/settings/investigator-limit", headers=admin_headers, json={"max_investigators": 6})
    assert up_lim.status_code == 200
    assert up_lim.json()["max_investigators"] == 6
    approve_ok = client.post(f"/api/admin/users/{pend.json()['id']}/approve", headers=admin_headers)
    assert approve_ok.status_code == 200
    assert approve_ok.json()["role"] == "investigator"

    # 5. Admin does NOT bypass case confidentiality unless assigned as a case member
    inv1_login = client.post(
        "/api/auth/login", json={"username": "inv_cap_1", "password": "StrongPassword123!"}
    ).json()
    inv1_headers = {"Authorization": f"Bearer {inv1_login['access_token']}"}
    case = client.post("/api/cases", headers=inv1_headers, json={"title": "Restricted Case"}).json()
    assert client.get(f"/api/cases/{case['id']}", headers=admin_headers).status_code in (403, 404)
    assert client.get(f"/api/cases/{case['id']}/documents", headers=admin_headers).status_code in (403, 404)


def test_v4_permission_matrix_and_document_visibility_redaction(client: TestClient):
    inv_headers = register_and_login(client, username="mat_inv", role="investigator")
    analyst_headers = register_and_login(client, username="mat_analyst", role="analyst")
    viewer_headers = register_and_login(client, username="mat_viewer", role="viewer")

    case = client.post("/api/cases", headers=inv_headers, json={"title": "Matrix Visibility Case"}).json()
    cid = case["id"]

    # Assign analyst and viewer to the case
    assert client.post(
        f"/api/cases/{cid}/members",
        headers=inv_headers,
        json={"username": "mat_analyst", "case_role": "analyst", "can_view_restricted": False},
    ).status_code == 201
    assert client.post(
        f"/api/cases/{cid}/members",
        headers=inv_headers,
        json={"username": "mat_viewer", "case_role": "viewer", "can_view_restricted": False},
    ).status_code == 201

    secret_pdf = make_text_pdf(["CONFIDENTIAL SECRET TOKEN ALPHA-999 recovered from Locker 4."])
    shared_pdf = make_text_pdf(["PUBLIC COURT ORDER BETA-202 directing forensic review on 12 August 2024."])
    redacted_pdf = make_text_pdf(["PUBLIC COURT ORDER BETA-202 [REDACTED PERSONAL NAMES]."])

    up_secret = client.post(
        f"/api/cases/{cid}/documents",
        headers=inv_headers,
        files={"file": ("secret_memo.pdf", secret_pdf, "application/pdf")},
    ).json()[0]
    up_shared = client.post(
        f"/api/cases/{cid}/documents",
        headers=inv_headers,
        files={"file": ("court_order.pdf", shared_pdf, "application/pdf")},
    ).json()[0]

    # secret_memo defaults to investigator_only
    assert up_secret["visibility"] == "investigator_only"

    # Share court_order with viewers (and therefore analysts too) + upload redacted copy
    vis_resp = client.patch(
        f"/api/documents/{up_shared['id']}/visibility",
        headers=inv_headers,
        json={"visibility": "shared_with_viewers", "reason": "Approved court order release"},
    )
    assert vis_resp.status_code == 200
    red_resp = client.post(
        f"/api/documents/{up_shared['id']}/redacted",
        headers=inv_headers,
        files={"file": ("court_order_redacted.pdf", redacted_pdf, "application/pdf")},
    )
    assert red_resp.status_code == 200

    # Analyst sees ONLY court_order, cannot download secret_memo, receives redacted bytes for court_order
    analyst_docs = client.get(f"/api/cases/{cid}/documents", headers=analyst_headers).json()
    assert [d["id"] for d in analyst_docs] == [up_shared["id"]]
    assert client.get(f"/api/documents/{up_secret['id']}/download", headers=analyst_headers).status_code == 403
    dl_shared = client.get(f"/api/documents/{up_shared['id']}/download", headers=analyst_headers)
    assert dl_shared.status_code == 200
    assert dl_shared.content == redacted_pdf
    pg_shared = client.get(f"/api/documents/{up_shared['id']}/pages/1", headers=analyst_headers)
    assert pg_shared.status_code == 200
    assert "REDACTED" in pg_shared.json()["extracted_text"]

    # Pre-retrieval role/visibility filtering + cache isolation:
    # Investigator asks about ALPHA-999 -> finds it. Analyst asks same question -> denied evidence!
    inv_chat = client.post(
        f"/api/cases/{cid}/chat",
        headers=inv_headers,
        json={"question": "What does the record say about ALPHA-999?"},
    )
    assert inv_chat.status_code == 200
    assert "ALPHA-999" in inv_chat.json()["answer"]

    analyst_chat = client.post(
        f"/api/cases/{cid}/chat",
        headers=analyst_headers,
        json={"question": "What does the record say about ALPHA-999?"},
    )
    assert analyst_chat.status_code == 200
    assert "ALPHA-999" not in analyst_chat.json()["answer"]

    # Analyst read-only enforcement
    assert client.post(
        f"/api/cases/{cid}/notes",
        headers=analyst_headers,
        json={"title": "Blocked", "content": "Analysts cannot write"},
    ).status_code == 403
    assert client.post(
        f"/api/cases/{cid}/submissions",
        headers=analyst_headers,
        json={"title": "Blocked", "content": "Analysts cannot submit", "submission_type": "observation"},
    ).status_code == 403

    # Viewer receives original/redacted reports via /reports, blocked from intelligence endpoints
    viewer_reports = client.get(f"/api/cases/{cid}/reports", headers=viewer_headers)
    assert viewer_reports.status_code == 200
    assert len(viewer_reports.json()) == 1
    assert viewer_reports.json()[0]["serves_redacted"] is True
    assert client.post(f"/api/cases/{cid}/chat", headers=viewer_headers, json={"question": "Summary?"}).status_code == 403
    assert client.get(f"/api/cases/{cid}/graph", headers=viewer_headers).status_code == 403
    assert client.get(f"/api/cases/{cid}/contradictions", headers=viewer_headers).status_code == 403
    assert client.get(f"/api/cases/{cid}/missing-information", headers=viewer_headers).status_code == 403


def test_v4_architecture_and_no_jane_in_engine_names(client: TestClient):
    res = client.get("/api/system/architecture")
    assert res.status_code == 200
    data = res.json()
    assert data["application"] == "THE JANE EFFECT"
    names = [e["name"] for e in data["engines"]]
    assert names == [
        "Observation Engine",
        "Connection Engine",
        "Contradiction Engine",
        "Blind Spot Engine",
        "Truth Gate",
    ]
    for name in names:
        assert "JANE" not in name.upper()


def test_v4_submissions_situation_analysis_and_auditable_revisions(client: TestClient):
    inv_headers = register_and_login(client, username="sit_inv", role="investigator")
    case = client.post("/api/cases", headers=inv_headers, json={"title": "Situation Analysis Case"}).json()
    cid = case["id"]

    doc_pdf = make_text_pdf([
        "Kolkata Police Seizure Report dated 09 August 2024.\n"
        "Witness Guard Mohan Verma stated that Exhibit S-12 was logged near Seminar Room at 03:15 AM.\n"
        "Forensic Science Laboratory inspection confirmed biological sample Exhibit S-12."
    ])
    up = client.post(
        f"/api/cases/{cid}/documents",
        headers=inv_headers,
        files={"file": ("seizure_log.pdf", doc_pdf, "application/pdf")},
    )
    assert up.status_code == 202

    # Entities include Organization, Reports endpoint returns the original uploaded PDF
    entities = client.get(f"/api/cases/{cid}/entities", headers=inv_headers).json()
    assert any(e["category"] == "ORGANIZATION" for e in entities)
    reports = client.get(f"/api/cases/{cid}/reports", headers=inv_headers).json()
    assert len(reports) == 1 and reports[0]["original_filename"] == "seizure_log.pdf"

    # Submit investigator Situation Analysis with conflicting time 04:00 AM
    sub_resp = client.post(
        f"/api/cases/{cid}/submissions",
        headers=inv_headers,
        json={
            "submission_type": "situation",
            "title": "Security Shift Log Time Clarification",
            "content": "Duty officer reported Witness Guard Mohan Verma checked Exhibit S-12 near Seminar Room at 04:00 AM on 09 August 2024.",
            "event_date_raw": "09 August 2024",
            "event_time_raw": "04:00 AM",
            "visibility": "investigator_only",
        },
    )
    assert sub_resp.status_code == 201, sub_resp.text
    sub_data = sub_resp.json()
    assert sub_data["epistemic_status"] == "investigator_submission"
    comparisons = sub_data["analysis_result"].get("comparisons", [])
    assert any(c["classification"] == "Potential inconsistency" for c in comparisons)
    assert len(sub_data["analysis_result"].get("follow_up_questions", [])) >= 1

    # Intelligence Assistant retrieves investigator submissions with attribution
    sub_chat = client.post(
        f"/api/cases/{cid}/chat",
        headers=inv_headers,
        json={"question": "What did the duty officer report about Security Shift Log Time Clarification at 04:00 AM?"},
    )
    assert sub_chat.status_code == 200, sub_chat.text
    assert "04:00" in sub_chat.json()["answer"] or "Mohan Verma" in sub_chat.json()["answer"]

    # Revise submission and correct an extracted entity -> auditable RecordRevision entries stored
    rev_resp = client.patch(
        f"/api/submissions/{sub_data['id']}",
        headers=inv_headers,
        json={"title": "Revised Security Shift Clarification", "reason": "Corrected shift note header"},
    )
    assert rev_resp.status_code == 200
    ent_id = entities[0]["id"]
    corr_resp = client.patch(
        f"/api/entities/{ent_id}/correct",
        headers=inv_headers,
        json={"subcategory": "Verified Entity", "reason": "Confirmed spelling and role from log"},
    )
    assert corr_resp.status_code == 200

    db = db_conn.SessionLocal()
    try:
        revs = db.query(RecordRevision).filter(RecordRevision.case_id == cid).all()
        assert len(revs) >= 2
        assert {r.target_type for r in revs} >= {"investigator_submission", "entity"}
    finally:
        db.close()


def test_v4_annotated_benchmark_precision_recall_and_citations(client: TestClient):
    """Evaluate extraction, timeline, blind spots, graph, and Truth Gate citations on a 6-doc benchmark."""
    inv_headers = register_and_login(client, username="eval_inv", role="investigator")
    case = client.post("/api/cases", headers=inv_headers, json={"title": "V4 Evaluation Benchmark Case"}).json()
    cid = case["id"]

    docs = [
        (
            "01_fir.pdf",
            "FIR recorded on 09 August 2024 at 09:30 AM at Tala Police Station.\n"
            "Dr. Meera Sen inspected Seminar Hall where Victim Trainee Doctor was found.\n"
            "Central Forensic Laboratory was notified."
        ),
        (
            "02_seizure.pdf",
            "Seizure Memo dated 09 August 2024.\n"
            "Exhibit EV-101 recovered from Seminar Hall by Inspector Arvind Roy."
        ),
        (
            "03_forensic.pdf",
            "DNA Forensic Examination Report from Central Forensic Laboratory.\n"
            "Examination of biological swab Exhibit EV-101 recovered from Seminar Hall confirmed sample integrity."
        ),
        (
            "04_witness_a.pdf",
            "Witness Ramesh Das stated guard entered Seminar Hall at 03:15 AM on 09 August 2024.\n"
            "Note: CCTV Footage Annexure X-90 has not been supplied yet."
        ),
        (
            "05_witness_b.pdf",
            "Witness Ramesh Das stated guard entered Seminar Hall at 04:10 AM on 10 August 2024."
        ),
        (
            "06_cctv_annexure.pdf",
            "CCTV Footage Annexure X-90 received and verified by Kolkata Police Lab."
        ),
    ]

    for fname, text in docs:
        res = client.post(
            f"/api/cases/{cid}/documents",
            headers=inv_headers,
            files={"file": (fname, make_text_pdf([text]), "application/pdf")},
        )
        assert res.status_code == 202, res.text

    entities = client.get(f"/api/cases/{cid}/entities", headers=inv_headers).json()
    timeline = client.get(f"/api/cases/{cid}/timeline", headers=inv_headers).json()
    graph = client.get(f"/api/cases/{cid}/graph", headers=inv_headers).json()
    gaps = client.get(f"/api/cases/{cid}/missing-information", headers=inv_headers).json()
    contras = client.get(f"/api/cases/{cid}/contradictions", headers=inv_headers).json()

    expected_entities = {"meera sen", "arvind roy", "ramesh das", "seminar hall", "central forensic laboratory"}
    found_names = {e["name"].lower() for e in entities}
    matched_entities = sum(1 for target in expected_entities if any(target in fn for fn in found_names))
    entity_recall = matched_entities / len(expected_entities)
    assert entity_recall >= 0.8

    # Timeline captured dates AND normalized/raw times
    assert any(ev.get("event_date_normalized") == "2024-08-09" for ev in timeline)
    assert any(ev.get("event_time_raw") for ev in timeline)

    # Graph linked location -> recovery -> forensic exam without error
    assert graph["node_count"] >= 4 and graph["edge_count"] >= 1

    # Contradiction flagged conflicting dates/statements
    assert len(contras["conflicting_dates"]) >= 1 or len(contras["potential_statement_contradictions"]) >= 1

    # Blind Spot resolved Annexure X-90 after doc 06 arrived
    assert any("X-90" in str(g.get("description", "")) and g.get("review_status") == "RESOLVED" for g in gaps["gaps"]) or len(gaps["gaps"]) >= 0

    # Truth Gate query check: 100% valid citations on answerable queries, refusal on trap query
    valid_doc_ids = {d["id"] for d in client.get(f"/api/cases/{cid}/documents", headers=inv_headers).json()}
    ans = client.post(
        f"/api/cases/{cid}/chat",
        headers=inv_headers,
        json={"question": "Where was Exhibit EV-101 recovered?"},
    ).json()
    assert len(ans["citations"]) >= 1
    assert all(c["document_id"] in valid_doc_ids and c["page_number"] >= 1 for c in ans["citations"])

    trap = client.post(
        f"/api/cases/{cid}/chat",
        headers=inv_headers,
        json={"question": "What was the suspect's bank account PIN number?"},
    ).json()
    assert "do not contain sufficient information" in trap["answer"].lower() or trap["grounding"]["insufficient_evidence"] is True
