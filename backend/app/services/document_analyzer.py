"""Document ingestion, validation, duplicate detection, persistent job tracking, and extraction pipeline."""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.connection import SessionLocal
from app.database.models import (
    Case,
    Document,
    DocumentChunk,
    DocumentPage,
    DocumentVersion,
    Entity,
    EntityMention,
    EvidenceItem,
    IngestionJob,
    MissingInformationRecord,
    Statement,
    TimelineEvent,
)
from app.database.schemas import AssistantState, CaseStatus, JobStatus
from app.services.connection_engine import rebuild_case_connections
from app.services.document_classifier import classify_document
from app.services.entity_extractor import extract_entities_from_page
from app.services.evidence_extractor import extract_evidence_from_page
from app.services.evolution_engine import (
    capture_case_snapshot,
    compute_and_record_evolution,
    invalidate_case_chat_cache,
)
from app.services.pdf_processor import (
    CorruptedOrEncryptedDocumentError,
    extract_document_pages,
)
from app.services.retrieval_service import (
    delete_document_chunks_from_index,
    index_chunks,
)
from app.services.state_service import set_assistant_state
from app.services.timeline_builder import (
    extract_timeline_events_from_page,
    flag_timeline_date_discrepancies,
)


def sanitize_filename(raw_name: str) -> str:
    base = Path(raw_name or "document.pdf").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned or "document.pdf"


def chunk_page_text(text: str, chunk_size: int, overlap: int) -> List[str]:
    clean = (text or "").strip()
    if not clean:
        return []
    if len(clean) <= chunk_size:
        return [clean]

    chunks: List[str] = []
    start = 0
    step = max(1, chunk_size - overlap)
    while start < len(clean):
        end = min(len(clean), start + chunk_size)
        if end < len(clean):
            boundary = max(clean.rfind(". ", start, end), clean.rfind("\n", start, end))
            if boundary > start + int(chunk_size * 0.5):
                end = boundary + 1
        snippet = clean[start:end].strip()
        if snippet:
            chunks.append(snippet)
        if end >= len(clean):
            break
        start += step
    return chunks


def _validate_file_signature(ext: str, payload: bytes) -> None:
    if ext == ".pdf" and not payload.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid PDF file header. Uploaded file does not start with %PDF-.",
        )
    if ext == ".png" and not payload.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid PNG file signature.",
        )
    if ext in {".jpg", ".jpeg"} and not payload.startswith(b"\xff\xd8\xff"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JPEG file signature.",
        )


def _update_job(
    db: Session,
    job: Optional[IngestionJob],
    *,
    job_status: JobStatus,
    progress_pct: int,
    stage: str,
    error_message: Optional[str] = None,
) -> bool:
    """Update persistent job status; returns False if cancellation was requested."""
    if job is None:
        return True
    db.refresh(job)
    if job.cancel_requested:
        job.status = JobStatus.CANCELLED.value
        job.current_stage = "CANCELLED"
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        return False
    job.status = job_status.value
    job.progress_pct = progress_pct
    job.current_stage = stage
    if error_message is not None:
        job.error_message = error_message
    if job_status in {JobStatus.COMPLETED, JobStatus.COMPLETED_WITH_WARNINGS, JobStatus.FAILED, JobStatus.CANCELLED}:
        job.completed_at = datetime.now(timezone.utc)
    db.commit()
    return True


async def save_uploaded_document(
    db: Session,
    *,
    case: Case,
    upload: UploadFile,
    uploaded_by: str,
    source_url: Optional[str] = None,
    provenance: str = "investigator_upload",
    visibility: str = "investigator_only",
) -> Tuple[Document, Optional[IngestionJob], bool]:
    """Validate upload, detect duplicates, store file/version, and create persistent IngestionJob.

    Returns (document, job_or_none_if_duplicate, is_duplicate).
    """
    settings = get_settings()
    safe_original = Path(upload.filename or "").name
    if not safe_original:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file must include a filename.",
        )

    ext = Path(safe_original).suffix.lower()
    if ext not in settings.allowed_upload_extensions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file extension '{ext}'. Allowed: {settings.allowed_upload_extensions}",
        )

    payload = await upload.read()
    size_bytes = len(payload)
    if size_bytes == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    if size_bytes > settings.max_upload_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {settings.max_upload_size_mb} MB.",
        )

    _validate_file_signature(ext, payload)

    sha256_hash = hashlib.sha256(payload).hexdigest()

    # Duplicate upload detection within the same case (hash-based deduplication)
    existing_doc = (
        db.query(Document)
        .filter(
            Document.case_id == case.id,
            Document.sha256_hash == sha256_hash,
            Document.is_deleted.is_(False),
        )
        .first()
    )
    if existing_doc is not None:
        return existing_doc, None, True

    doc_id = str(uuid.uuid4())
    safe_name = sanitize_filename(safe_original)
    stored_filename = f"{doc_id}_{safe_name}"

    case_upload_dir = (settings.storage_uploads_dir / case.id).resolve()
    case_upload_dir.mkdir(parents=True, exist_ok=True)
    target_path = (case_upload_dir / stored_filename).resolve()
    if case_upload_dir not in target_path.parents:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid upload path.")

    target_path.write_bytes(payload)

    content_type = upload.content_type or (
        "application/pdf" if ext == ".pdf" else "text/plain" if ext == ".txt" else f"image/{ext.lstrip('.')}"
    )

    doc = Document(
        id=doc_id,
        case_id=case.id,
        original_filename=safe_original,
        stored_filename=stored_filename,
        file_path=str(target_path),
        content_type=content_type,
        file_size_bytes=size_bytes,
        sha256_hash=sha256_hash,
        source_url=source_url,
        provenance=provenance,
        visibility=visibility,
        current_version=1,
        processing_status=JobStatus.QUEUED.value,
        uploaded_by=uploaded_by,
    )
    db.add(doc)
    db.flush()

    db.add(
        DocumentVersion(
            document_id=doc.id,
            version_number=1,
            sha256_hash=sha256_hash,
            file_path=str(target_path),
            file_size_bytes=size_bytes,
            uploaded_by=uploaded_by,
        )
    )

    job = IngestionJob(
        case_id=case.id,
        document_id=doc.id,
        status=JobStatus.QUEUED.value,
        progress_pct=0,
        current_stage=JobStatus.QUEUED.value,
    )
    db.add(job)

    if case.status == CaseStatus.CREATED.value:
        case.status = CaseStatus.DOCUMENTS_UPLOADED.value

    db.commit()
    db.refresh(doc)
    db.refresh(job)
    return doc, job, False


def delete_document_and_sync_index(db: Session, doc: Document) -> None:
    """Controlled document deletion: removes vector/FTS entries, invalidates cache, and removes derived records."""
    delete_document_chunks_from_index(doc.id, db=db)
    db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete()
    db.query(DocumentPage).filter(DocumentPage.document_id == doc.id).delete()
    db.query(EntityMention).filter(EntityMention.document_id == doc.id).delete()
    db.query(Entity).filter(Entity.document_id == doc.id).delete()
    db.query(EvidenceItem).filter(EvidenceItem.document_id == doc.id).delete()
    db.query(Statement).filter(Statement.document_id == doc.id).delete()
    db.query(TimelineEvent).filter(TimelineEvent.document_id == doc.id).delete()
    db.query(MissingInformationRecord).filter(MissingInformationRecord.source_document_id == doc.id).delete()
    doc.is_deleted = True
    doc.deleted_at = datetime.now(timezone.utc)
    db.commit()
    invalidate_case_chat_cache(db, doc.case_id)


def process_document_pipeline(
    document_id: str,
    job_id: Optional[str] = None,
    session_factory: Optional[Callable[[], Session]] = None,
) -> None:
    """Idempotent background ingestion worker with granular state updates and job recovery."""
    settings = get_settings()
    factory = session_factory or SessionLocal
    db = factory()
    job: Optional[IngestionJob] = None
    try:
        doc = db.query(Document).filter(Document.id == document_id).first()
        if doc is None or doc.is_deleted:
            return
        case = db.query(Case).filter(Case.id == doc.case_id).first()
        if case is None:
            return

        if job_id:
            job = db.query(IngestionJob).filter(IngestionJob.id == job_id).first()
        if job is None:
            job = (
                db.query(IngestionJob)
                .filter(IngestionJob.document_id == doc.id)
                .order_by(IngestionJob.created_at.desc())
                .first()
            )

        if not _update_job(db, job, job_status=JobStatus.VALIDATING, progress_pct=10, stage="VALIDATING"):
            doc.processing_status = JobStatus.CANCELLED.value
            db.commit()
            return

        doc.processing_status = "PROCESSING"
        if case.status in {CaseStatus.CREATED.value, CaseStatus.DOCUMENTS_UPLOADED.value}:
            case.status = CaseStatus.PROCESSING.value
        db.commit()

        set_assistant_state(db, case.id, AssistantState.READING, "Reading the uploaded investigation documents...")
        before_snapshot = capture_case_snapshot(db, case.id)

        # Idempotent cleanup prior to extraction (prevents duplicates on job retry)
        delete_document_chunks_from_index(doc.id, db=db)
        db.query(DocumentPage).filter(DocumentPage.document_id == doc.id).delete()
        db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete()
        db.query(EntityMention).filter(EntityMention.document_id == doc.id).delete()
        db.query(Entity).filter(Entity.document_id == doc.id).delete()
        db.query(EvidenceItem).filter(EvidenceItem.document_id == doc.id).delete()
        db.query(Statement).filter(Statement.document_id == doc.id).delete()
        db.query(TimelineEvent).filter(TimelineEvent.document_id == doc.id).delete()
        db.commit()

        if not _update_job(db, job, job_status=JobStatus.EXTRACTING, progress_pct=25, stage="EXTRACTING"):
            doc.processing_status = JobStatus.CANCELLED.value
            db.commit()
            return

        extracted = extract_document_pages(Path(doc.file_path))
        if extracted.ocr_pages:
            set_assistant_state(db, case.id, AssistantState.OBSERVING, "Running OCR on scanned document pages...")
            if not _update_job(db, job, job_status=JobStatus.OCR_PROCESSING, progress_pct=45, stage="OCR_PROCESSING"):
                doc.processing_status = JobStatus.CANCELLED.value
                db.commit()
                return

        doc.page_count = extracted.page_count
        doc.doc_metadata = extracted.metadata
        doc.ocr_pages = extracted.ocr_pages
        doc.failed_pages = extracted.failed_pages

        # Classify document if not manually verified by an investigator
        sample_text = "\n".join(p.text for p in extracted.pages[:3] if p.text)
        if not doc.classification_verified:
            doc_class, class_rationale = classify_document(doc.original_filename, sample_text)
            doc.classification = doc_class
            doc.doc_metadata = {**(doc.doc_metadata or {}), "classification_rationale": class_rationale}

        if not _update_job(db, job, job_status=JobStatus.CHUNKING, progress_pct=55, stage="CHUNKING"):
            doc.processing_status = JobStatus.CANCELLED.value
            db.commit()
            return

        chunks_to_index: List[DocumentChunk] = []
        set_assistant_state(db, case.id, AssistantState.ANALYZING, "Extracting documented evidence...")

        for page in extracted.pages:
            db.add(
                DocumentPage(
                    document_id=doc.id,
                    case_id=case.id,
                    page_number=page.page_number,
                    printed_page_label=page.printed_page_label,
                    extracted_text=page.text,
                    extraction_method=page.extraction_method,
                    ocr_confidence=page.ocr_confidence,
                    char_count=len(page.text),
                    ocr_applied=page.ocr_applied,
                    extraction_status=page.extraction_status,
                    error_message=page.error_message,
                )
            )

            if not page.text.strip():
                continue

            page_chunks = chunk_page_text(
                page.text,
                settings.chunk_size_chars,
                settings.chunk_overlap_chars,
            )
            for c_idx, chunk_text in enumerate(page_chunks):
                chunk_obj = DocumentChunk(
                    id=f"{doc.id}_p{page.page_number}_c{c_idx}",
                    case_id=case.id,
                    document_id=doc.id,
                    original_filename=doc.original_filename,
                    document_classification=doc.classification,
                    page_number=page.page_number,
                    chunk_index=c_idx,
                    text=chunk_text,
                    extraction_method=page.extraction_method,
                )
                db.add(chunk_obj)
                chunks_to_index.append(chunk_obj)

        db.commit()

        if not _update_job(db, job, job_status=JobStatus.EMBEDDING, progress_pct=70, stage="EMBEDDING"):
            doc.processing_status = JobStatus.CANCELLED.value
            db.commit()
            return

        if chunks_to_index:
            if not _update_job(db, job, job_status=JobStatus.INDEXING, progress_pct=80, stage="INDEXING"):
                doc.processing_status = JobStatus.CANCELLED.value
                db.commit()
                return
            index_chunks(chunks_to_index, db=db)

        if not _update_job(db, job, job_status=JobStatus.ANALYZING, progress_pct=90, stage="ANALYZING"):
            doc.processing_status = JobStatus.CANCELLED.value
            db.commit()
            return

        for page in extracted.pages:
            if not page.text.strip():
                continue
            entities = extract_entities_from_page(page.text, page.page_number)
            person_names = [e.name for e in entities if e.category == "PERSON"]
            for ent in entities:
                ent_row = Entity(
                    case_id=case.id,
                    document_id=doc.id,
                    page_number=ent.page_number,
                    category=ent.category,
                    subcategory=ent.subcategory,
                    name=ent.name,
                    epistemic_status=ent.epistemic_status,
                    is_ambiguous=ent.is_ambiguous,
                    ambiguity_note=ent.ambiguity_note,
                    source_passage=ent.source_passage,
                    visibility=doc.visibility,
                    attributes=ent.attributes,
                )
                db.add(ent_row)
                db.flush()
                db.add(
                    EntityMention(
                        entity_id=ent_row.id,
                        case_id=case.id,
                        document_id=doc.id,
                        page_number=ent.page_number,
                        mention_text=ent.name,
                        context_passage=ent.source_passage,
                    )
                )

            evidence_records = extract_evidence_from_page(page.text, page.page_number)
            evidence_titles = [ev.title for ev in evidence_records]
            for ev in evidence_records:
                db.add(
                    EvidenceItem(
                        case_id=case.id,
                        document_id=doc.id,
                        page_number=ev.page_number,
                        category=ev.category,
                        title=ev.title,
                        description=ev.description,
                        recovery_location=ev.recovery_location,
                        epistemic_status=ev.epistemic_status,
                        source_passage=ev.source_passage,
                        is_complete=ev.is_complete,
                        completeness_note=ev.completeness_note,
                        visibility=doc.visibility,
                    )
                )
                if ev.category == "witness_statement":
                    db.add(
                        Statement(
                            case_id=case.id,
                            document_id=doc.id,
                            page_number=ev.page_number,
                            speaker_role="witness",
                            statement_text=ev.source_passage,
                            epistemic_status=ev.epistemic_status,
                        )
                    )

            timeline_records = extract_timeline_events_from_page(
                page.text,
                page.page_number,
                known_people=person_names,
                known_evidence=evidence_titles,
            )
            for tev in timeline_records:
                db.add(
                    TimelineEvent(
                        case_id=case.id,
                        document_id=doc.id,
                        page_number=tev.page_number,
                        event_type=tev.event_type,
                        event_category=tev.event_category,
                        description=tev.description,
                        event_date_raw=tev.event_date_raw,
                        event_time_raw=tev.event_time_raw,
                        event_date_normalized=tev.event_date_normalized,
                        date_precision=tev.date_precision,
                        related_people=tev.related_people,
                        related_evidence=tev.related_evidence,
                        epistemic_status=tev.epistemic_status,
                        visibility=doc.visibility,
                    )
                )

        db.commit()

        set_assistant_state(db, case.id, AssistantState.CONNECTING_CLUES, "Checking documented evidence relationships...")
        flag_timeline_date_discrepancies(db, case.id)
        rebuild_case_connections(db, case.id)
        compute_and_record_evolution(db, case_id=case.id, trigger_doc=doc, before=before_snapshot)

        processed_case_dir = settings.storage_processed_dir / case.id
        processed_case_dir.mkdir(parents=True, exist_ok=True)
        summary_path = processed_case_dir / f"{doc.id}.json"
        summary_path.write_text(
            json.dumps(
                {
                    "document_id": doc.id,
                    "case_id": case.id,
                    "original_filename": doc.original_filename,
                    "classification": doc.classification,
                    "sha256_hash": doc.sha256_hash,
                    "page_count": extracted.page_count,
                    "ocr_pages": extracted.ocr_pages,
                    "failed_pages": extracted.failed_pages,
                    "chunk_count": len(chunks_to_index),
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        final_status = (
            JobStatus.COMPLETED_WITH_WARNINGS if extracted.failed_pages else JobStatus.COMPLETED
        )
        doc.processing_status = final_status.value
        doc.processed_at = datetime.now(timezone.utc)

        if case.status in {CaseStatus.CREATED.value, CaseStatus.DOCUMENTS_UPLOADED.value, CaseStatus.PROCESSING.value}:
            case.status = CaseStatus.UNDER_REVIEW.value
        db.commit()

        _update_job(db, job, job_status=final_status, progress_pct=100, stage=final_status.value)
        set_assistant_state(db, case.id, AssistantState.IDLE, "Document analysis complete. Awaiting investigator instructions.")
    except CorruptedOrEncryptedDocumentError as exc:
        db.rollback()
        doc = db.query(Document).filter(Document.id == document_id).first()
        if doc is not None:
            doc.processing_status = JobStatus.FAILED.value
            doc.processing_error = str(exc)
            db.commit()
            _update_job(db, job, job_status=JobStatus.FAILED, progress_pct=100, stage="FAILED", error_message=str(exc))
            set_assistant_state(db, doc.case_id, AssistantState.ERROR, str(exc))
    except Exception as exc:
        db.rollback()
        doc = db.query(Document).filter(Document.id == document_id).first()
        if doc is not None:
            doc.processing_status = JobStatus.FAILED.value
            doc.processing_error = str(exc)
            db.commit()
            _update_job(db, job, job_status=JobStatus.FAILED, progress_pct=100, stage="FAILED", error_message=str(exc))
            set_assistant_state(db, doc.case_id, AssistantState.ERROR, f"Document processing failed: {exc}")
    finally:
        db.close()
