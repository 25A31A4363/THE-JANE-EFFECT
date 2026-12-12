"""Tests for API authentication, RBAC protections, and audit trail logging."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.database.models import AuditLog


def test_unauthenticated_requests_rejected(client: TestClient):
    assert client.get("/api/cases").status_code == 401
    assert client.post("/api/cases", json={"title": "No Auth"}).status_code == 401


def test_admin_self_registration_blocked_and_audit_logged(client: TestClient, test_env):
    resp = client.post(
        "/api/auth/register",
        json={
            "username": "rogue_admin",
            "full_name": "Rogue Admin",
            "password": "Password123!",
            "role": "admin",
        },
    )
    assert resp.status_code == 403

    # Register normal investigator and verify audit trail entry exists
    reg = client.post(
        "/api/auth/register",
        json={
            "username": "lead_io",
            "full_name": "Lead IO",
            "password": "Password123!",
            "role": "investigator",
        },
    )
    assert reg.status_code == 201

    db = test_env["session_factory"]()
    try:
        logs = db.query(AuditLog).filter(AuditLog.action == "USER_REGISTERED").all()
        assert len(logs) == 1
        assert logs[0].username == "lead_io"
    finally:
        db.close()
