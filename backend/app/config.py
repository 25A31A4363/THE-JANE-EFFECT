"""Central configuration for The Jane Effect V2.0 backend."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated, List, Optional

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables / .env."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        populate_by_name=True,
    )

    app_name: str = "The Jane Effect"
    app_version: str = "3.0.0"
    environment: str = Field(
        default="development",
        validation_alias=AliasChoices("APP_ENV", "ENVIRONMENT"),
    )
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    debug: bool = False

    # Auth & Security
    max_investigators: int = Field(
        default=5,
        validation_alias=AliasChoices("MAX_INVESTIGATORS"),
    )
    require_investigator_approval: bool = Field(
        default=True,
        validation_alias=AliasChoices("REQUIRE_INVESTIGATOR_APPROVAL"),
    )
    jwt_secret_key: str = Field(
        default_factory=lambda: os.environ.get("JWT_SECRET")
        or os.environ.get(
            "JWT_SECRET_KEY",
            "dev-only-ephemeral-secret-change-in-production-0123456789abcdef",
        ),
        validation_alias=AliasChoices("JWT_SECRET", "JWT_SECRET_KEY"),
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 480
    refresh_token_expire_days: int = 7
    rate_limit_requests_per_minute: int = 180

    # CORS
    cors_origins: Annotated[List[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://localhost:5173",
            "http://127.0.0.1:3000",
            "http://127.0.0.1:5173",
            "https://the-jane-effect.netlify.app",
        ]
    )

    # Database (PostgreSQL in production, SQLite fallback locally)
    database_url: str = f"sqlite:///{(BACKEND_ROOT / 'app' / 'storage' / 'jane_effect.db').as_posix()}"

    # Storage & Vector Store
    storage_uploads_dir: Path = Field(
        default=BACKEND_ROOT / "app" / "storage" / "uploads",
        validation_alias=AliasChoices("UPLOAD_DIRECTORY", "STORAGE_UPLOADS_DIR"),
    )
    storage_processed_dir: Path = Field(
        default=BACKEND_ROOT / "app" / "storage" / "processed",
        validation_alias=AliasChoices("PROCESSED_DIRECTORY", "STORAGE_PROCESSED_DIR"),
    )
    chroma_persist_directory: Path = Field(
        default=BACKEND_ROOT / "app" / "storage" / "processed" / "chroma",
        validation_alias=AliasChoices("VECTOR_STORE_PATH", "CHROMA_PERSIST_DIRECTORY"),
    )
    max_upload_size_mb: int = Field(
        default=50,
        validation_alias=AliasChoices("MAX_UPLOAD_MB", "MAX_UPLOAD_SIZE_MB"),
    )
    allowed_upload_extensions: List[str] = Field(
        default_factory=lambda: [".pdf", ".txt", ".jpg", ".jpeg", ".png"]
    )

    # Document Processing & OCR
    tesseract_cmd: Optional[str] = None
    ocr_languages: str = "eng"
    ocr_min_text_chars: int = 40
    ocr_dpi: int = 250
    chunk_size_chars: int = 1000
    chunk_overlap_chars: int = 180

    # Embeddings & Hybrid Retrieval
    embedding_provider: str = "auto"  # auto | sentence_transformers | hash | openai
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    max_retrieval_results: int = 12
    max_agent_iterations: int = 4
    max_context_chars: int = 14000

    # AI Provider Engine (provider-independent, local-first)
    llm_provider: str = Field(
        default="ollama",
        validation_alias=AliasChoices("AI_PROVIDER", "LLM_PROVIDER"),
    )
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"
    ollama_fallback_model: str = "qwen2.5:3b"
    gemini_api_key: Optional[str] = None
    gemini_model: str = "gemini-2.5-flash"
    openai_api_key: Optional[str] = None
    openai_base_url: Optional[str] = None
    openai_model: str = Field(
        default="gpt-4o-mini",
        validation_alias=AliasChoices("OPENAI_MODEL", "LLM_MODEL"),
    )
    allow_cloud_processing: bool = False
    ai_timeout_seconds: float = 120.0
    ai_max_retries: int = 2

    # Optional Redis URL (falls back to lightweight local worker when unset)
    redis_url: Optional[str] = None
    max_concurrent_jobs: int = 2

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_database_url(cls, value):
        if isinstance(value, str):
            raw = value.strip()
            if raw.startswith("postgres://"):
                return "postgresql+psycopg://" + raw[len("postgres://") :]
            if raw.startswith("postgresql://"):
                return "postgresql+psycopg://" + raw[len("postgresql://") :]
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value):
        if isinstance(value, str):
            raw = value.strip()
            if raw.startswith("["):
                import json
                return json.loads(raw)
            return [item.strip() for item in raw.split(",") if item.strip()]
        return value

    @field_validator("storage_uploads_dir", "storage_processed_dir", "chroma_persist_directory", mode="before")
    @classmethod
    def _resolve_path(cls, value):
        path = Path(value)
        if not path.is_absolute():
            path = (BACKEND_ROOT / path).resolve()
        return path

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    def validate_startup(self) -> None:
        self.ensure_directories()
        if self.environment.lower() == "production" and "dev-only-ephemeral-secret" in self.jwt_secret_key:
            raise RuntimeError(
                "Insecure default JWT_SECRET detected in production. Set a strong JWT_SECRET environment variable."
            )

    def ensure_directories(self) -> None:
        self.storage_uploads_dir.mkdir(parents=True, exist_ok=True)
        self.storage_processed_dir.mkdir(parents=True, exist_ok=True)
        self.chroma_persist_directory.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings
