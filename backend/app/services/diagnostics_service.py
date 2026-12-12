"""Self-diagnostic readiness checker covering all 9 operational subsystems."""

from __future__ import annotations

from typing import Any, Dict, List

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.models import IngestionJob
from app.services.ai_provider import get_ai_status
from app.services.ocr_service import resolve_tesseract_executable
from app.services.retrieval_service import check_local_embedding_model, vector_store_health

_REQUIRED_TABLES = {
    "users", "cases", "case_memberships", "documents", "document_pages",
    "document_chunks", "ingestion_jobs", "entities", "evidence_items",
    "events", "relationships", "missing_information", "evidence_evolution_reports",
    "conversations", "messages", "answer_claims", "citations", "audit_logs",
}


def run_system_diagnostics(db: Session) -> Dict[str, Any]:
    """Verify DB, schema, upload permissions, vector index, embeddings, Ollama, OCR, jobs, and CORS."""
    settings = get_settings()
    checks: Dict[str, Dict[str, Any]] = {}
    actionable_errors: List[str] = []
    degraded_reasons: List[str] = []

    # 1. Database connectivity
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = {
            "ok": True,
            "backend": "postgresql" if "postgresql" in settings.database_url else "sqlite",
        }
    except Exception as exc:
        checks["database"] = {"ok": False, "error": str(exc)}
        actionable_errors.append(f"Database unavailable: {exc}")

    # 2. Database schema readiness
    try:
        inspector = inspect(db.get_bind())
        tables = set(inspector.get_table_names())
        missing_tables = sorted(_REQUIRED_TABLES - tables)
        checks["database_schema"] = {"ok": len(missing_tables) == 0, "missing_tables": missing_tables}
        if missing_tables:
            actionable_errors.append(
                f"Database schema incomplete (missing: {', '.join(missing_tables)}). Run: alembic upgrade head"
            )
    except Exception as exc:
        checks["database_schema"] = {"ok": False, "error": str(exc)}
        actionable_errors.append(f"Database schema check failed: {exc}")

    # 3. Upload directory permissions
    try:
        settings.ensure_directories()
        probe_file = settings.storage_uploads_dir / ".write_probe"
        probe_file.write_text("ok", encoding="utf-8")
        probe_file.unlink(missing_ok=True)
        checks["upload_directory"] = {"ok": True, "path": str(settings.storage_uploads_dir)}
    except Exception as exc:
        checks["upload_directory"] = {"ok": False, "error": str(exc)}
        actionable_errors.append(f"Upload directory not writable: {exc}")

    # 4. Vector index availability
    vstore = vector_store_health()
    checks["vector_index"] = {"ok": bool(vstore.get("available")), **vstore}
    if not vstore.get("available"):
        degraded_reasons.append(
            "Vector index unavailable: Using keyword retrieval where supported; semantic search is degraded."
        )

    # 5. Embedding model availability (verifies local model cache when sentence_transformers/auto configured)
    emb_ok = True
    emb_backend = settings.embedding_provider
    emb_detail = ""
    if settings.embedding_provider in {"sentence_transformers", "auto"}:
        loaded_ok, info = check_local_embedding_model()
        if loaded_ok:
            emb_backend = info
        elif settings.embedding_provider == "sentence_transformers":
            emb_ok = False
            degraded_reasons.append(
                f"Configured SentenceTransformer '{settings.embedding_model}' unavailable ({info}); falling back to hash embeddings."
            )
        else:
            emb_backend = "hash_fallback"
            emb_detail = f"Local HF cache missing for '{settings.embedding_model}'; using offline hash embeddings."
    checks["embeddings"] = {
        "ok": emb_ok,
        "provider": emb_backend,
        "model": settings.embedding_model,
        **({"note": emb_detail} if emb_detail else {}),
    }

    # 6. AI provider / Ollama connectivity & model availability
    ai = get_ai_status()
    checks["ai_provider"] = {"ok": ai.available, **ai.model_dump()}
    if not ai.available:
        degraded_reasons.append(
            f"{ai.active_provider.title()} unavailable: Start {ai.active_provider} or continue in retrieval-only mode."
        )

    # 7. OCR availability
    tess = resolve_tesseract_executable(settings.tesseract_cmd)
    checks["ocr"] = {
        "ok": tess is not None,
        "executable": tess,
        "languages": settings.ocr_languages,
        **({"install_hint": "Run in elevated terminal: winget install --id UB-Mannheim.TesseractOCR -e"} if tess is None else {}),
    }
    if tess is None:
        degraded_reasons.append(
            "OCR unavailable (Tesseract binary missing on host): Native PDF extraction works; scanned image PDFs require Tesseract OCR (`winget install --id UB-Mannheim.TesseractOCR -e`)."
        )

    # 8. Background job worker status
    try:
        queued = db.query(IngestionJob).filter(IngestionJob.status.in_(["QUEUED", "PROCESSING", "EXTRACTING"])).count()
        checks["background_worker"] = {
            "ok": True,
            "mode": "redis" if settings.redis_url else "local_fastapi_worker",
            "active_jobs": queued,
        }
    except Exception as exc:
        checks["background_worker"] = {"ok": False, "error": str(exc)}
        actionable_errors.append(f"Background job worker check failed: {exc}")

    # 9. Frontend CORS configuration
    cors_ok = len(settings.cors_origins) > 0
    checks["frontend_api"] = {"ok": cors_ok, "cors_origins": settings.cors_origins}
    if not cors_ok:
        degraded_reasons.append("CORS origins list is empty.")

    passed_checks = sum(1 for c in checks.values() if c.get("ok"))
    total_checks = len(checks)

    overall_status = (
        "unavailable" if actionable_errors
        else "degraded" if degraded_reasons or passed_checks < total_checks
        else "ready"
    )
    return {
        "status": overall_status,
        "passed_checks": passed_checks,
        "total_checks": total_checks,
        "checks": checks,
        "errors": actionable_errors,
        "warnings": degraded_reasons,
    }
