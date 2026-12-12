"""Investigation analysis, contradiction review, case reports, and audit endpoints."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_case_or_404
from app.database.connection import get_db
from app.database.models import (
    AuditLog,
    Case,
    ContradictionRecord,
    Document,
    Entity,
    EvidenceConnection,
    EvidenceEvolutionReport,
    EvidenceItem,
    InvestigatorNote,
    InvestigatorSubmission,
    ReviewAction,
    TimelineEvent,
    User,
)
from app.database.schemas import (
    CaseStatus,
    ContradictionsResponse,
    EvidenceEvolutionResponse,
    InvestigationSummaryResponse,
    InvestigatorSubmissionCreateRequest,
    InvestigatorSubmissionResponse,
    InvestigatorSubmissionRevisionRequest,
    MissingInformationResponse,
    ReviewDecisionRequest,
    UserRole,
    VerificationStatus,
)
from app.services.auth_service import get_current_user, record_audit_log, require_roles
from app.services.connection_engine import rebuild_case_connections
from app.services.missing_info_service import (
    analyze_contradictions,
    analyze_missing_information,
)
from app.services.situation_service import process_submission_through_engines, revise_submission
from app.services.timeline_builder import flag_timeline_date_discrepancies
from app.services.visibility_service import (
    filter_records_by_visibility,
    get_case_membership,
    should_serve_redacted,
)

router = APIRouter(tags=["Investigation Analysis & Reporting"])


@router.get("/api/cases/{case_id}/missing-information", response_model=MissingInformationResponse)
def get_missing_information(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_case_or_404(
        db,
        case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value, UserRole.ANALYST.value, UserRole.ADMIN.value],
    )
    return analyze_missing_information(db, case_id, user=current_user)


@router.get("/api/cases/{case_id}/contradictions", response_model=ContradictionsResponse)
def get_contradictions(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_case_or_404(
        db,
        case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value, UserRole.ANALYST.value, UserRole.ADMIN.value],
    )
    return analyze_contradictions(db, case_id, user=current_user)


@router.post("/api/contradictions/{contradiction_id}/review")
def review_contradiction(
    contradiction_id: str,
    payload: ReviewDecisionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INVESTIGATOR)),
):
    rec = db.query(ContradictionRecord).filter(ContradictionRecord.id == contradiction_id).first()
    if rec is None:
        conn = (
            db.query(EvidenceConnection)
            .filter(EvidenceConnection.id == contradiction_id)
            .first()
        )
        if conn is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contradiction record not found.")
        get_case_or_404(
            db,
            conn.case_id,
            user=current_user,
            allowed_case_roles=[UserRole.INVESTIGATOR.value],
        )
        prev = conn.verification_status
        conn.verification_status = payload.decision.value
        conn.verified_by = current_user.username
        conn.verified_at = datetime.now(timezone.utc)
        conn.verification_note = payload.note
        db.add(
            ReviewAction(
                case_id=conn.case_id,
                target_type="contradiction",
                target_id=conn.id,
                previous_status=prev,
                new_status=payload.decision.value,
                reviewer_id=current_user.id,
                reviewer_username=current_user.username,
                note=payload.note,
            )
        )
        db.commit()
        return {"id": conn.id, "review_status": conn.verification_status, "reviewed_by": current_user.username}

    get_case_or_404(
        db,
        rec.case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value],
    )
    prev = rec.review_status
    rec.review_status = payload.decision.value
    rec.reviewed_by = current_user.username
    rec.reviewed_at = datetime.now(timezone.utc)
    rec.review_note = payload.note
    db.add(
        ReviewAction(
            case_id=rec.case_id,
            target_type="contradiction",
            target_id=rec.id,
            previous_status=prev,
            new_status=payload.decision.value,
            reviewer_id=current_user.id,
            reviewer_username=current_user.username,
            note=payload.note,
        )
    )
    db.commit()
    return {"id": rec.id, "review_status": rec.review_status, "reviewed_by": current_user.username}


@router.get("/api/cases/{case_id}/summary", response_model=InvestigationSummaryResponse)
def get_investigation_summary(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    case = get_case_or_404(db, case_id, user=current_user)
    docs = filter_records_by_visibility(
        db,
        case_id=case_id,
        user=current_user,
        records=db.query(Document).filter(Document.case_id == case_id, Document.is_deleted.is_(False)).all(),
        owner_attr="uploaded_by",
    )
    entities = filter_records_by_visibility(
        db, case_id=case_id, user=current_user, records=db.query(Entity).filter(Entity.case_id == case_id).all()
    )
    evidence = filter_records_by_visibility(
        db, case_id=case_id, user=current_user, records=db.query(EvidenceItem).filter(EvidenceItem.case_id == case_id).all()
    )
    timeline_count = len(
        filter_records_by_visibility(
            db, case_id=case_id, user=current_user, records=db.query(TimelineEvent).filter(TimelineEvent.case_id == case_id).all()
        )
    )
    connections = filter_records_by_visibility(
        db,
        case_id=case_id,
        user=current_user,
        records=db.query(EvidenceConnection)
        .filter(
            EvidenceConnection.case_id == case_id,
            EvidenceConnection.relationship_type != "DOCUMENTED_BY",
        )
        .all(),
    )

    missing = analyze_missing_information(db, case_id, user=current_user)
    contradictions = analyze_contradictions(db, case_id, user=current_user)

    total_pages = sum(d.page_count or 0 for d in docs)
    ocr_pages = sum(len(d.ocr_pages or []) for d in docs)
    entities_by_cat = dict(Counter(e.category for e in entities))
    evidence_by_cat = dict(Counter(ev.category for ev in evidence))
    verified_conns = sum(1 for c in connections if c.verification_status == VerificationStatus.VERIFIED.value)
    pending_conns = sum(1 for c in connections if c.verification_status == VerificationStatus.PENDING_REVIEW.value)

    missing_count = (
        len(missing.referenced_unavailable_documents)
        + len(missing.incomplete_evidence_items)
        + len(missing.failed_or_empty_pages)
    )
    contradiction_count = (
        len(contradictions.conflicting_dates)
        + len(contradictions.potential_statement_contradictions)
    )

    return InvestigationSummaryResponse(
        case_id=case.id,
        case_title=case.title,
        case_status=CaseStatus(case.status),
        documents_processed=sum(1 for d in docs if d.processing_status in {"COMPLETED", "COMPLETED_WITH_WARNINGS"}),
        total_pages=total_pages,
        ocr_pages=ocr_pages,
        entities_by_category=entities_by_cat,
        evidence_by_category=evidence_by_cat,
        timeline_events=timeline_count,
        connections_total=len(connections),
        connections_verified=verified_conns,
        connections_pending_review=pending_conns,
        missing_information_count=missing_count,
        contradiction_count=contradiction_count,
    )


@router.post("/api/cases/{case_id}/analysis")
def run_case_analysis(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INVESTIGATOR)),
):
    get_case_or_404(
        db,
        case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value],
    )
    flag_timeline_date_discrepancies(db, case_id)
    new_links = rebuild_case_connections(db, case_id)
    missing = analyze_missing_information(db, case_id)
    contradictions = analyze_contradictions(db, case_id)
    record_audit_log(
        db,
        action="CASE_ANALYSIS_EXECUTED",
        resource_type="case",
        resource_id=case_id,
        case_id=case_id,
        user=current_user,
        details={"new_connections": new_links},
    )
    return {
        "case_id": case_id,
        "new_connections_created": new_links,
        "missing_information": missing.model_dump(),
        "contradictions": contradictions.model_dump(),
    }


@router.get("/api/cases/{case_id}/reports")
def list_original_pdf_reports(
    case_id: str,
    classification: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Original uploaded PDF repository replacing synthetic generated reports."""
    get_case_or_404(db, case_id, user=current_user)
    membership = get_case_membership(db, case_id, current_user.id)
    query = db.query(Document).filter(Document.case_id == case_id, Document.is_deleted.is_(False))
    if classification:
        query = query.filter(Document.classification == classification)
    docs = query.order_by(Document.uploaded_at.desc()).all()
    visible_docs = [
        d
        for d in filter_records_by_visibility(db, case_id=case_id, user=current_user, records=docs, owner_attr="uploaded_by")
        if (d.original_filename or "").lower().endswith(".pdf")
    ]
    return [
        {
            "document_id": d.id,
            "case_id": d.case_id,
            "original_filename": d.original_filename,
            "title": d.original_filename.rsplit(".", 1)[0].replace("_", " "),
            "classification": d.classification,
            "upload_date": d.uploaded_at,
            "uploaded_by": (
                d.uploaded_by
                if membership and membership.case_role in {UserRole.INVESTIGATOR.value, UserRole.ANALYST.value}
                else None
            ),
            "page_count": d.page_count,
            "processing_status": d.processing_status,
            "document_version": d.current_version,
            "visibility": d.visibility,
            "serves_redacted": should_serve_redacted(current_user, membership, d),
            "download_endpoint": f"/api/documents/{d.id}/download",
        }
        for d in visible_docs
    ]


@router.post("/api/cases/{case_id}/submissions", response_model=InvestigatorSubmissionResponse, status_code=status.HTTP_201_CREATED)
def submit_investigation_information(
    case_id: str,
    payload: InvestigatorSubmissionCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INVESTIGATOR)),
):
    case = get_case_or_404(db, case_id, user=current_user, allowed_case_roles=[UserRole.INVESTIGATOR.value])
    submission = InvestigatorSubmission(
        case_id=case.id,
        author_id=current_user.id,
        author_username=current_user.username,
        submission_type=payload.submission_type,
        title=payload.title,
        content=payload.content,
        event_date_raw=payload.event_date_raw,
        event_time_raw=payload.event_time_raw,
        source_reference=payload.source_reference,
        linked_document_id=payload.linked_document_id,
        epistemic_status="investigator_submission",
        verification_status="PENDING_REVIEW",
        visibility=payload.visibility.value,
    )
    db.add(submission)
    db.commit()
    db.refresh(submission)
    processed = process_submission_through_engines(db, case=case, submission=submission)
    record_audit_log(
        db,
        action="INVESTIGATOR_SUBMISSION_CREATED",
        resource_type="investigator_submission",
        resource_id=processed.id,
        case_id=case.id,
        user=current_user,
        details={"submission_type": processed.submission_type, "visibility": processed.visibility},
    )
    return processed


@router.get("/api/cases/{case_id}/submissions", response_model=list[InvestigatorSubmissionResponse])
def list_investigation_submissions(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_case_or_404(
        db,
        case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value, UserRole.ANALYST.value, UserRole.ADMIN.value],
    )
    rows = (
        db.query(InvestigatorSubmission)
        .filter(InvestigatorSubmission.case_id == case_id)
        .order_by(InvestigatorSubmission.created_at.desc())
        .all()
    )
    return filter_records_by_visibility(db, case_id=case_id, user=current_user, records=rows, owner_attr="author_username")


@router.patch("/api/submissions/{submission_id}", response_model=InvestigatorSubmissionResponse)
def update_investigation_submission(
    submission_id: str,
    payload: InvestigatorSubmissionRevisionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INVESTIGATOR)),
):
    sub = db.query(InvestigatorSubmission).filter(InvestigatorSubmission.id == submission_id).first()
    if sub is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found.")
    get_case_or_404(db, sub.case_id, user=current_user, allowed_case_roles=[UserRole.INVESTIGATOR.value])
    updated = revise_submission(
        db,
        submission=sub,
        actor=current_user,
        title=payload.title,
        content=payload.content,
        event_date_raw=payload.event_date_raw,
        event_time_raw=payload.event_time_raw,
        source_reference=payload.source_reference,
        visibility=payload.visibility.value if payload.visibility is not None else None,
        reason=payload.reason,
    )
    record_audit_log(
        db,
        action="INVESTIGATOR_SUBMISSION_REVISED",
        resource_type="investigator_submission",
        resource_id=updated.id,
        case_id=updated.case_id,
        user=current_user,
        details={"revision": updated.revision_number, "reason": payload.reason},
    )
    return updated


@router.get("/api/cases/{case_id}/report")
def get_case_report(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    case = get_case_or_404(db, case_id, user=current_user)
    summary = get_investigation_summary(case_id, db=db, current_user=current_user)
    docs = filter_records_by_visibility(
        db,
        case_id=case_id,
        user=current_user,
        records=db.query(Document).filter(Document.case_id == case_id, Document.is_deleted.is_(False)).all(),
        owner_attr="uploaded_by",
    )
    notes = filter_records_by_visibility(
        db,
        case_id=case_id,
        user=current_user,
        records=db.query(InvestigatorNote).filter(InvestigatorNote.case_id == case_id).all(),
        owner_attr="author_username",
    )
    missing = analyze_missing_information(db, case_id, user=current_user)
    contradictions = analyze_contradictions(db, case_id, user=current_user)

    return {
        "case": {
            "id": case.id,
            "title": case.title,
            "description": case.description,
            "country": case.country,
            "state": case.state,
            "district": case.district,
            "incident_date": case.incident_date,
            "workspace_status": case.status,
        },
        "summary": summary.model_dump(),
        "document_inventory": [
            {
                "id": d.id,
                "filename": d.original_filename,
                "classification": d.classification,
                "classification_verified": d.classification_verified,
                "provenance": d.provenance,
                "source_url": d.source_url,
                "processing_status": d.processing_status,
                "page_count": d.page_count,
                "failed_pages": d.failed_pages or [],
            }
            for d in docs
        ],
        "investigator_notes": [
            {
                "id": n.id,
                "title": n.title,
                "content": n.content,
                "note_origin": n.note_origin,
                "author": n.author_username,
                "created_at": n.created_at,
            }
            for n in notes
        ],
        "missing_information": missing.model_dump(),
        "contradictions": contradictions.model_dump(),
        "disclaimer": (
            "This report is generated by an investigation-support prototype from uploaded workspace documents. "
            "It is not officially endorsed by CBI, police authorities, or courts, and does not determine guilt."
        ),
    }


@router.get("/api/cases/{case_id}/evolution", response_model=list[EvidenceEvolutionResponse])
def get_case_evolution_reports(
    case_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_case_or_404(db, case_id, user=current_user)
    return (
        db.query(EvidenceEvolutionReport)
        .filter(EvidenceEvolutionReport.case_id == case_id)
        .order_by(EvidenceEvolutionReport.created_at.desc())
        .limit(limit)
        .all()
    )


@router.get("/api/cases/{case_id}/audit")
def get_case_audit_logs(
    case_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_case_or_404(db, case_id, user=current_user)
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.case_id == case_id)
        .order_by(AuditLog.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [
        {
            "id": log.id,
            "action": log.action,
            "username": log.username,
            "resource_type": log.resource_type,
            "resource_id": log.resource_id,
            "request_id": log.request_id,
            "details": log.details,
            "created_at": log.created_at,
        }
        for log in logs
    ]
