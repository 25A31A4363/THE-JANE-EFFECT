"""SQLAlchemy database engine, session management, and default role seeding."""

from __future__ import annotations

from typing import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def _build_engine(database_url: str):
    connect_args = {}
    if database_url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
    engine_obj = create_engine(
        database_url,
        connect_args=connect_args,
        pool_pre_ping=True,
        future=True,
    )
    if database_url.startswith("sqlite"):
        @event.listens_for(engine_obj, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.close()
    return engine_obj


settings = get_settings()
engine = _build_engine(settings.database_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)

_DEFAULT_ROLES = [
    ("admin", "Administrator managing approvals, invitations, limits, and audit access", [
        "admin:users", "admin:limits", "admin:audit", "case:assign",
    ]),
    ("investigator", "Authorized investigator managing assigned cases, uploads, and reviews", [
        "case:create", "case:read", "case:update_status", "document:upload", "document:delete",
        "evidence:review", "connection:verify", "submission:write", "note:write", "chat:query", "share:manage",
    ]),
    ("analyst", "Read-only analytical user viewing authorized observations, graphs, timelines, and gaps", [
        "case:read", "evidence:read", "chat:query_readonly",
    ]),
    ("viewer", "Read-only observer viewing approved case summaries and shared PDF reports", [
        "case:read_summary", "report:view_shared",
    ]),
]


def seed_default_roles(db: Session) -> None:
    from app.database.models import Role
    for name, desc, perms in _DEFAULT_ROLES:
        existing = db.query(Role).filter(Role.name == name).first()
        if existing is None:
            db.add(Role(name=name, description=desc, permissions=perms))
    db.commit()


def ensure_fts5_table(target_engine=None) -> bool:
    """Create SQLite FTS5 virtual table for fast keyword retrieval when running on SQLite."""
    from sqlalchemy import text

    eng = target_engine or engine
    if not str(eng.url).startswith("sqlite"):
        return False
    try:
        with eng.begin() as conn:
            conn.execute(
                text(
                    "CREATE VIRTUAL TABLE IF NOT EXISTS document_chunks_fts "
                    "USING fts5(chunk_id UNINDEXED, case_id UNINDEXED, document_id UNINDEXED, "
                    "document_classification UNINDEXED, content)"
                )
            )
        return True
    except Exception:
        return False


def init_db() -> None:
    """Create tables if missing, ensure FTS5 index, and seed default RBAC roles."""
    from app.database import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    ensure_fts5_table(engine)
    db = SessionLocal()
    try:
        seed_default_roles(db)
    finally:
        db.close()


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
