"""Tests for case management, investigator-only status updates, and visual state separation."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_create_list_get_case(client: TestClient, investigator_headers):
    create_resp = client.post(
        "/api/cases",
        headers=investigator_headers,
        json={
            "title": "Synthetic Case Alpha",
            "description": "Synthetic case record for automated testing.",
            "country": "India",
            "state": "West Bengal",
            "district": "Kolkata",
            "incident_date": "2024-08-09",
        },
    )
    assert create_resp.status_code == 201
    case = create_resp.json()
    assert case["title"] == "Synthetic Case Alpha"
    assert case["status"] == "CREATED"
    assert case["country"] == "India"

    list_resp = client.get("/api/cases", headers=investigator_headers)
    assert list_resp.status_code == 200
    assert any(c["id"] == case["id"] for c in list_resp.json())

    get_resp = client.get(f"/api/cases/{case['id']}", headers=investigator_headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == case["id"]


def test_case_status_requires_authorized_investigator_and_updates_assistant_state(
    client: TestClient,
    investigator_headers,
    viewer_headers,
):
    case = client.post(
        "/api/cases",
        headers=investigator_headers,
        json={"title": "Status Control Case", "state": "West Bengal", "district": "Kolkata"},
    ).json()
    case_id = case["id"]

    # Viewer cannot create a case or mark it solved/closed
    viewer_create = client.post(
        "/api/cases",
        headers=viewer_headers,
        json={"title": "Unauthorized Case"},
    )
    assert viewer_create.status_code == 403

    # Non-member viewer cannot access or update another investigator's case
    non_member_read = client.get(f"/api/cases/{case_id}", headers=viewer_headers)
    assert non_member_read.status_code == 403

    # Grant viewer membership on the case
    grant = client.post(
        f"/api/cases/{case_id}/members",
        headers=investigator_headers,
        json={"username": "case_viewer", "case_role": "viewer"},
    )
    assert grant.status_code == 201

    viewer_patch = client.patch(
        f"/api/cases/{case_id}/status",
        headers=viewer_headers,
        json={"status": "SOLVED_CONFIRMED_BY_INVESTIGATOR", "reason": "Unauthorized attempt"},
    )
    assert viewer_patch.status_code == 403

    # Authorized investigator manually closes the case
    close_resp = client.patch(
        f"/api/cases/{case_id}/status",
        headers=investigator_headers,
        json={"status": "CLOSED_BY_INVESTIGATOR", "reason": "Review completed by lead IO."},
    )
    assert close_resp.status_code == 200
    assert close_resp.json()["status"] == "CLOSED_BY_INVESTIGATOR"
    assert close_resp.json()["status_updated_by"] == "jane_investigator"

    # Visual state reflects investigator closing action independently of evidence analysis
    state_resp = client.get(f"/api/cases/{case_id}/assistant-state", headers=viewer_headers)
    assert state_resp.status_code == 200
    assert state_resp.json()["state"] == "case_closed"
    assert "closed" in state_resp.json()["message"].lower()

    # Investigator marks solved
    solve_resp = client.patch(
        f"/api/cases/{case_id}/status",
        headers=investigator_headers,
        json={"status": "SOLVED_CONFIRMED_BY_INVESTIGATOR", "reason": "Court judgment confirmed."},
    )
    assert solve_resp.status_code == 200
    state_resp2 = client.get(f"/api/cases/{case_id}/assistant-state", headers=viewer_headers)
    assert state_resp2.json()["state"] == "case_solved"
