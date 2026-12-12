"""Document upload, classification, download, deletion, and persistent job endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_case_or_404
from app.database.connection import get_db
from app.database.models import (
    ContradictionRecord,
    Document,
    DocumentChunk,
    DocumentPage,
    Entity,
    EvidenceConnection,
    EvidenceItem,
    IngestionJob,
    MissingInformationRecord,
    TimelineEvent,
    User,
)
from app.database.schemas import (
    DocumentClassificationUpdateRequest,
    DocumentPageResponse,
    DocumentResponse,
    DocumentStatusResponse,
    DocumentVisibilityUpdateRequest,
    IngestionJobResponse,
    JobStatus,
    UserRole,
    VisibilityClassification,
)
from app.services.auth_service import get_current_user, record_audit_log, require_roles
from app.services.document_analyzer import (
    delete_document_and_sync_index,
    process_document_pipeline,
    save_uploaded_document,
)
from app.services.evolution_engine import invalidate_case_chat_cache
from app.services.visibility_service import (
    can_view_visibility,
    filter_records_by_visibility,
    get_case_membership,
    should_serve_redacted,
)

router = APIRouter(tags=["Document Management"])


def _get_authorized_document(db: Session, document_id: str, user: User, allowed_roles=None) -> Document:
    doc = db.query(Document).filter(Document.id == document_id, Document.is_deleted.is_(False)).first()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    get_case_or_404(db, doc.case_id, user=user, allowed_case_roles=allowed_roles)
    membership = get_case_membership(db, doc.case_id, user.id)
    if not can_view_visibility(
        user=user,
        membership=membership,
        visibility=doc.visibility,
        owner_username=doc.uploaded_by,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Confidentiality level does not permit access to this document.",
        )
    return doc


def _serialize_doc(doc: Document, job_id: Optional[str] = None, duplicate_of: Optional[str] = None) -> DocumentResponse:
    return DocumentResponse(
        id=doc.id,
        case_id=doc.case_id,
        original_filename=doc.original_filename,
        content_type=doc.content_type,
        file_size_bytes=doc.file_size_bytes,
        sha256_hash=doc.sha256_hash,
        page_count=doc.page_count,
        classification=doc.classification,
        classification_verified=doc.classification_verified,
        source_url=doc.source_url,
        provenance=doc.provenance,
        visibility=doc.visibility or "investigator_only",
        has_redacted_version=bool(doc.redacted_file_path),
        current_version=doc.current_version,
        processing_status=doc.processing_status,
        processing_error=doc.processing_error,
        failed_pages=doc.failed_pages or [],
        ocr_pages=doc.ocr_pages or [],
        doc_metadata=doc.doc_metadata or {},
        uploaded_by=doc.uploaded_by,
        uploaded_at=doc.uploaded_at,
        processed_at=doc.processed_at,
        job_id=job_id,
        duplicate_of_document_id=duplicate_of,
    )


@router.post(
    "/api/cases/{case_id}/documents",
    response_model=List[DocumentResponse],
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_case_documents(
    case_id: str,
    background_tasks: BackgroundTasks,
    files: Optional[List[UploadFile]] = File(default=None),
    file: Optional[UploadFile] = File(default=None),
    source_url: Optional[str] = Form(default=None),
    provenance: str = Form(default="investigator_upload"),
    visibility: VisibilityClassification = Form(default=VisibilityClassification.INVESTIGATOR_ONLY),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INVESTIGATOR)),
):
    case = get_case_or_404(
        db,
        case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value],
    )
    uploads: List[UploadFile] = []
    if files:
        uploads.extend(files)
    if file is not None:
        uploads.append(file)

    if not uploads:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one supported document (.pdf, .txt, .jpg, .png) must be provided.",
        )

    responses: List[DocumentResponse] = []
    for upload in uploads:
        doc, job, is_duplicate = await save_uploaded_document(
            db,
            case=case,
            upload=upload,
            uploaded_by=current_user.username,
            source_url=source_url,
            provenance=provenance,
            visibility=visibility.value,
        )
        if is_duplicate:
            record_audit_log(
                db,
                action="DOCUMENT_DUPLICATE_DETECTED",
                resource_type="document",
                resource_id=doc.id,
                case_id=case.id,
                user=current_user,
                details={"filename": upload.filename, "sha256": doc.sha256_hash},
            )
            responses.append(_serialize_doc(doc, duplicate_of=doc.id))
            continue

        record_audit_log(
            db,
            action="DOCUMENT_UPLOADED",
            resource_type="document",
            resource_id=doc.id,
            case_id=case.id,
            user=current_user,
            details={
                "filename": doc.original_filename,
                "size_bytes": doc.file_size_bytes,
                "sha256": doc.sha256_hash,
                "job_id": job.id if job else None,
            },
        )
        background_tasks.add_task(process_document_pipeline, doc.id, job.id if job else None)
        responses.append(_serialize_doc(doc, job_id=job.id if job else None))

    return responses


@router.get("/api/cases/{case_id}/documents", response_model=List[DocumentResponse])
def list_case_documents(
    case_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_case_or_404(db, case_id, user=current_user)
    docs = (
        db.query(Document)
        .filter(Document.case_id == case_id, Document.is_deleted.is_(False))
        .order_by(Document.uploaded_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    visible_docs = filter_records_by_visibility(db, case_id=case_id, user=current_user, records=docs, owner_attr="uploaded_by")
    return [_serialize_doc(d) for d in visible_docs]


@router.get("/api/documents/{document_id}", response_model=DocumentResponse)
def get_document(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc = _get_authorized_document(db, document_id, current_user)
    latest_job = (
        db.query(IngestionJob)
        .filter(IngestionJob.document_id == doc.id)
        .order_by(IngestionJob.created_at.desc())
        .first()
    )
    return _serialize_doc(doc, job_id=latest_job.id if latest_job else None)


@router.patch("/api/documents/{document_id}/classification", response_model=DocumentResponse)
def update_document_classification(
    document_id: str,
    payload: DocumentClassificationUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INVESTIGATOR)),
):
    doc = _get_authorized_document(
        db,
        document_id,
        current_user,
        allowed_roles=[UserRole.INVESTIGATOR.value],
    )
    previous = doc.classification
    doc.classification = payload.classification.value
    doc.classification_verified = payload.verified
    db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).update(
        {"document_classification": payload.classification.value}
    )
    db.commit()
    db.refresh(doc)
    record_audit_log(
        db,
        action="DOCUMENT_RECLASSIFIED",
        resource_type="document",
        resource_id=doc.id,
        case_id=doc.case_id,
        user=current_user,
        details={"previous": previous, "new": doc.classification},
    )
    return _serialize_doc(doc)


@router.patch("/api/documents/{document_id}/visibility", response_model=DocumentResponse)
def update_document_visibility(
    document_id: str,
    payload: DocumentVisibilityUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INVESTIGATOR)),
):
    doc = _get_authorized_document(
        db,
        document_id,
        current_user,
        allowed_roles=[UserRole.INVESTIGATOR.value],
    )
    prev_vis = doc.visibility
    new_vis = payload.visibility.value
    doc.visibility = new_vis
    db.query(Entity).filter(Entity.document_id == doc.id).update({"visibility": new_vis})
    db.query(EvidenceItem).filter(EvidenceItem.document_id == doc.id).update({"visibility": new_vis})
    db.query(TimelineEvent).filter(TimelineEvent.document_id == doc.id).update({"visibility": new_vis})
    db.query(EvidenceConnection).filter(EvidenceConnection.supporting_document_id == doc.id).update({"visibility": new_vis})
    db.query(ContradictionRecord).filter(ContradictionRecord.source_a_doc_id == doc.id).update({"visibility": new_vis})
    db.query(MissingInformationRecord).filter(MissingInformationRecord.source_document_id == doc.id).update({"visibility": new_vis})
    db.commit()
    db.refresh(doc)
    invalidate_case_chat_cache(db, doc.case_id)
    record_audit_log(
        db,
        action="DOCUMENT_VISIBILITY_UPDATED",
        resource_type="document",
        resource_id=doc.id,
        case_id=doc.case_id,
        user=current_user,
        details={"previous": prev_vis, "new": new_vis, "reason": payload.reason},
    )
    return _serialize_doc(doc)


@router.post("/api/documents/{document_id}/redacted", response_model=DocumentResponse)
async def upload_redacted_version(
    document_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INVESTIGATOR)),
):
    doc = _get_authorized_document(
        db,
        document_id,
        current_user,
        allowed_roles=[UserRole.INVESTIGATOR.value],
    )
    payload = await file.read()
    if not payload.startswith(b"%PDF-"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Redacted version must be a valid PDF.")
    target_dir = Path(doc.file_path).parent
    redacted_path = target_dir / f"{doc.id}_redacted.pdf"
    redacted_path.write_bytes(payload)
    doc.redacted_file_path = str(redacted_path)
    db.commit()
    db.refresh(doc)
    record_audit_log(
        db,
        action="DOCUMENT_REDACTED_UPLOADED",
        resource_type="document",
        resource_id=doc.id,
        case_id=doc.case_id,
        user=current_user,
    )
    return _serialize_doc(doc)


@router.get("/api/documents/{document_id}/pages/{page_number}", response_model=DocumentPageResponse)
def get_document_page(
    document_id: str,
    page_number: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc = _get_authorized_document(db, document_id, current_user)
    membership = get_case_membership(db, doc.case_id, current_user.id)
    serve_redacted = should_serve_redacted(current_user, membership, doc)

    page = (
        db.query(DocumentPage)
        .filter(DocumentPage.document_id == document_id, DocumentPage.page_number == page_number)
        .first()
    )
    if page is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Page {page_number} not found for document '{document_id}'.",
        )
    if serve_redacted:
        redacted_text = "Redacted copy active. Restricted page text is withheld for your role."
        if doc.redacted_file_path and Path(doc.redacted_file_path).is_file():
            try:
                from pypdf import PdfReader

                reader = PdfReader(doc.redacted_file_path)
                if 1 <= page_number <= len(reader.pages):
                    redacted_text = (reader.pages[page_number - 1].extract_text() or "").strip() or redacted_text
            except Exception:
                pass
        return DocumentPageResponse(
            id=page.id,
            case_id=page.case_id,
            document_id=page.document_id,
            page_number=page.page_number,
            printed_page_label=page.printed_page_label,
            extracted_text=redacted_text,
            extraction_method="redacted_pdf",
            ocr_confidence=None,
            char_count=len(redacted_text),
            ocr_applied=False,
            extraction_status="success",
            error_message=None,
        )
    return page


@router.get("/api/documents/{document_id}/download")
def download_document(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc = _get_authorized_document(db, document_id, current_user)
    membership = get_case_membership(db, doc.case_id, current_user.id)
    serve_redacted = should_serve_redacted(current_user, membership, doc)
    path = Path(doc.redacted_file_path if serve_redacted and doc.redacted_file_path else doc.file_path)
    if not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Original file missing on disk.")
    out_name = f"REDACTED_{doc.original_filename}" if serve_redacted else doc.original_filename
    return FileResponse(
        path=str(path),
        media_type=doc.content_type,
        filename=out_name,
    )


@router.delete("/api/documents/{document_id}", status_code=status.HTTP_200_OK)
def delete_document(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INVESTIGATOR)),
):
    doc = _get_authorized_document(
        db,
        document_id,
        current_user,
        allowed_roles=[UserRole.INVESTIGATOR.value],
    )
    delete_document_and_sync_index(db, doc)
    record_audit_log(
        db,
        action="DOCUMENT_DELETED",
        resource_type="document",
        resource_id=doc.id,
        case_id=doc.case_id,
        user=current_user,
        details={"filename": doc.original_filename},
    )
    return {"status": "deleted", "document_id": doc.id}


@router.get("/api/documents/{document_id}/status", response_model=DocumentStatusResponse)
def get_document_status(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc = _get_authorized_document(db, document_id, current_user)
    latest_job = (
        db.query(IngestionJob)
        .filter(IngestionJob.document_id == doc.id)
        .order_by(IngestionJob.created_at.desc())
        .first()
    )
    return DocumentStatusResponse(
        document_id=doc.id,
        case_id=doc.case_id,
        original_filename=doc.original_filename,
        classification=doc.classification,
        processing_status=doc.processing_status,
        page_count=doc.page_count,
        ocr_pages=doc.ocr_pages or [],
        failed_pages=doc.failed_pages or [],
        processing_error=doc.processing_error,
        processed_at=doc.processed_at,
        job_id=latest_job.id if latest_job else None,
    )


@router.get("/api/jobs/{job_id}", response_model=IngestionJobResponse)
def get_job_status(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = db.query(IngestionJob).filter(IngestionJob.id == job_id).first()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    get_case_or_404(db, job.case_id, user=current_user)
    return job


@router.post("/api/jobs/{job_id}/retry", response_model=IngestionJobResponse)
def retry_job(
    job_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INVESTIGATOR)),
):
    job = db.query(IngestionJob).filter(IngestionJob.id == job_id).first()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    get_case_or_404(
        db,
        job.case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value],
    )
    job.status = JobStatus.QUEUED.value
    job.current_stage = JobStatus.QUEUED.value
    job.progress_pct = 0
    job.error_message = None
    job.cancel_requested = False
    job.retry_count += 1
    job.completed_at = None
    db.commit()
    db.refresh(job)

    background_tasks.add_task(process_document_pipeline, job.document_id, job.id)
    return job


@router.post("/api/jobs/{job_id}/cancel", response_model=IngestionJobResponse)
def cancel_job(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INVESTIGATOR)),
):
    job = db.query(IngestionJob).filter(IngestionJob.id == job_id).first()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    get_case_or_404(
        db,
        job.case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value],
    )
    job.cancel_requested = True
    if job.status == JobStatus.QUEUED.value:
        job.status = JobStatus.CANCELLED.value
        job.current_stage = JobStatus.CANCELLED.value
    db.commit()
    db.refresh(job)
    return job
