"""Pytest fixtures and synthetic PDF generators for The Jane Effect tests."""

from __future__ import annotations

import io
import textwrap
from pathlib import Path
from typing import Dict, List

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.database import connection as db_conn
from app.database.connection import Base, get_db
from app.services import document_analyzer, retrieval_service


def make_text_pdf(pages_text: List[str]) -> bytes:
    """Create a real multi-page PDF with extractable text using ReportLab."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    for page_text in pages_text:
        text_obj = c.beginText(50, 740)
        text_obj.setFont("Helvetica", 10)
        for line in page_text.splitlines():
            wrapped = textwrap.wrap(line, width=85) if line.strip() else [""]
            for wline in wrapped:
                text_obj.textLine(wline)
        c.drawText(text_obj)
        c.showPage()
    c.save()
    return buf.getvalue()


def make_scanned_image_pdf(text_label: str = "SCANNED PAGE") -> bytes:
    """Create a PDF containing only a rasterized image (no extractable text layer)."""
    img = Image.new("RGB", (800, 300), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((40, 120), text_label, fill=(0, 0, 0))
    img_buf = io.BytesIO()
    img.save(img_buf, format="PNG")
    img_buf.seek(0)

    pdf_buf = io.BytesIO()
    c = canvas.Canvas(pdf_buf, pagesize=letter)
    c.drawImage(ImageReader(img_buf), 50, 450, width=450, height=170)
    c.showPage()
    c.save()
    return pdf_buf.getvalue()


@pytest.fixture()
def test_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Provide an isolated SQLite DB, ChromaDB directory, and storage paths per test."""
    db_path = tmp_path / "test_jane.db"
    uploads_dir = tmp_path / "uploads"
    processed_dir = tmp_path / "processed"
    chroma_dir = tmp_path / "chroma"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)
    chroma_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("STORAGE_UPLOADS_DIR", str(uploads_dir))
    monkeypatch.setenv("STORAGE_PROCESSED_DIR", str(processed_dir))
    monkeypatch.setenv("CHROMA_PERSIST_DIRECTORY", str(chroma_dir))
    monkeypatch.setenv("EMBEDDING_PROVIDER", "hash")
    monkeypatch.setenv("AI_PROVIDER", "retrieval_only")
    monkeypatch.setenv("LLM_PROVIDER", "none")
    monkeypatch.setenv("ALLOW_CLOUD_PROCESSING", "false")
    monkeypatch.setenv("JWT_SECRET", "test-secret-key-for-pytest-only-0123456789abcdef")

    get_settings.cache_clear()
    retrieval_service._CHROMA_CLIENTS.clear()

    test_engine = db_conn._build_engine(f"sqlite:///{db_path.as_posix()}")
    TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine, future=True)
    monkeypatch.setattr(db_conn, "engine", test_engine)
    monkeypatch.setattr(db_conn, "SessionLocal", TestSessionLocal)
    monkeypatch.setattr(document_analyzer, "SessionLocal", TestSessionLocal)

    from app.database import models  # noqa: F401
    Base.metadata.create_all(bind=test_engine)
    seed_db = TestSessionLocal()
    try:
        db_conn.seed_default_roles(seed_db)
    finally:
        seed_db.close()

    from app.main import create_app
    app = create_app()

    def _override_get_db():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db

    with TestClient(app) as client:
        yield {
            "client": client,
            "session_factory": TestSessionLocal,
            "tmp_path": tmp_path,
        }

    test_engine.dispose()
    retrieval_service._CHROMA_CLIENTS.clear()
    get_settings.cache_clear()


@pytest.fixture()
def client(test_env) -> TestClient:
    return test_env["client"]


def register_and_login(
    client: TestClient,
    username: str = "investigator1",
    password: str = "StrongPass123!",
    role: str = "investigator",
) -> Dict[str, str]:
    reg = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "full_name": f"Test {username}",
            "email": f"{username}@example.test",
            "password": password,
            "role": role,
        },
    )
    assert reg.status_code == 201, reg.text
    if reg.json().get("approval_status") == "pending":
        from app.database.models import Role, User

        db = db_conn.SessionLocal()
        try:
            user = db.query(User).filter(User.username == username).first()
            target_role = db.query(Role).filter(Role.name == role).first()
            if user and target_role:
                user.role = role
                user.role_id = target_role.id
                user.approval_status = "approved"
                user.is_active = True
                db.commit()
        finally:
            db.close()
    login = client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
    )
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def investigator_headers(client: TestClient) -> Dict[str, str]:
    return register_and_login(client, username="jane_investigator", role="investigator")


@pytest.fixture()
def viewer_headers(client: TestClient) -> Dict[str, str]:
    return register_and_login(client, username="case_viewer", role="viewer")
