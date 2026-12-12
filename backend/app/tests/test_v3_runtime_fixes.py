"""Regression tests for V3.0 runtime fixes: homepage, .env parsing, Ollama tags, OCR lookup, and startup."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.services import ai_provider, ocr_service


def test_homepage_and_favicon_routes(client: TestClient):
    home = client.get("/")
    assert home.status_code == 200
    assert "text/html" in home.headers["content-type"]
    assert "The Jane Effect" in home.text
    assert "/docs" in home.text
    assert "/api/ready" in home.text

    fav = client.get("/favicon.ico")
    assert fav.status_code == 204


def test_dotenv_cors_origins_parsing(tmp_path: Path):
    env_file = tmp_path / ".env.test"
    env_file.write_text(
        "APP_ENV=development\n"
        "CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:5173\n"
        "OLLAMA_MODEL=qwen2.5:7b\n"
        "OLLAMA_FALLBACK_MODEL=qwen2.5:3b\n",
        encoding="utf-8",
    )
    cfg = Settings(_env_file=str(env_file))
    assert cfg.cors_origins == ["http://localhost:3000", "http://127.0.0.1:5173"]
    assert cfg.ollama_model == "qwen2.5:7b"
    assert cfg.ollama_fallback_model == "qwen2.5:3b"


def test_missing_ollama_models_reported_explicitly(client: TestClient, monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5:7b")
    monkeypatch.setenv("OLLAMA_FALLBACK_MODEL", "qwen2.5:3b")
    get_settings.cache_clear()

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url):
            return SimpleNamespace(
                status_code=200,
                raise_for_status=lambda: None,
                json=lambda: {"models": []},
            )

    monkeypatch.setattr(ai_provider.httpx, "Client", _FakeClient)
    status_data = client.get("/api/system/ai-status").json()
    assert status_data["active_provider"] == "ollama"
    assert status_data["available"] is False
    assert any("ollama pull qwen2.5:7b" in err for err in status_data["configuration_errors"])
    get_settings.cache_clear()


def test_ocr_executable_detection_and_diagnostics_counts(
    client: TestClient, tmp_path: Path, monkeypatch
):
    fake_tess = tmp_path / "tesseract.exe"
    fake_tess.write_text("stub", encoding="utf-8")
    resolved = ocr_service.resolve_tesseract_executable(str(fake_tess))
    assert resolved == str(fake_tess)

    ready = client.get("/api/ready").json()
    assert ready["total_checks"] == 9
    assert "passed_checks" in ready
    assert set(ready["checks"].keys()) == {
        "database",
        "database_schema",
        "upload_directory",
        "vector_index",
        "embeddings",
        "ai_provider",
        "ocr",
        "background_worker",
        "frontend_api",
    }
