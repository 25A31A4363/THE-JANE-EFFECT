"""Evidence, entities, timeline, investigator notes, bookmarks, and human review endpoints."""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_case_or_404
from app.database.connection import get_db
from app.database.models import (
    Bookmark,
    Entity,
    EvidenceItem,
    InvestigatorNote,
    RecordRevision,
    ReviewAction,
    User,
)
from app.database.schemas import (
    BookmarkCreateRequest,
    BookmarkResponse,
    EntityResponse,
    EvidenceItemResponse,
    InvestigatorNoteCreateRequest,
    InvestigatorNoteResponse,
    RecordCorrectionRequest,
    ReviewDecisionRequest,
    TimelineEventResponse,
    UserRole,
)
from app.services.auth_service import get_current_user, record_audit_log, require_roles
from app.services.connection_engine import rebuild_case_connections
from app.services.evolution_engine import invalidate_case_chat_cache
from app.services.timeline_builder import get_sorted_timeline
from app.services.visibility_service import can_view_visibility, filter_records_by_visibility, get_case_membership

router = APIRouter(tags=["Evidence, Workspace & Timeline"])


@router.get("/api/cases/{case_id}/evidence", response_model=List[EvidenceItemResponse])
def list_case_evidence(
    case_id: str,
    category: Optional[str] = Query(default=None),
    epistemic_status: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_case_or_404(
        db,
        case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value, UserRole.ANALYST.value, UserRole.ADMIN.value],
    )
    query = db.query(EvidenceItem).filter(EvidenceItem.case_id == case_id)
    if category:
        query = query.filter(EvidenceItem.category == category)
    if epistemic_status:
        query = query.filter(EvidenceItem.epistemic_status == epistemic_status)
    items = (
        query.order_by(EvidenceItem.page_number.asc(), EvidenceItem.created_at.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return filter_records_by_visibility(db, case_id=case_id, user=current_user, records=items)


@router.get("/api/evidence/{evidence_id}", response_model=EvidenceItemResponse)
def get_evidence_item(
    evidence_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    item = db.query(EvidenceItem).filter(EvidenceItem.id == evidence_id).first()
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence item not found.")
    get_case_or_404(
        db,
        item.case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value, UserRole.ANALYST.value, UserRole.ADMIN.value],
    )
    membership = get_case_membership(db, item.case_id, current_user.id)
    if not can_view_visibility(user=current_user, membership=membership, visibility=item.visibility):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Confidentiality restriction prevents access.")
    return item


@router.post("/api/evidence/{evidence_id}/review", response_model=EvidenceItemResponse)
def review_evidence_item(
    evidence_id: str,
    payload: ReviewDecisionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INVESTIGATOR)),
):
    item = db.query(EvidenceItem).filter(EvidenceItem.id == evidence_id).first()
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence item not found.")
    get_case_or_404(
        db,
        item.case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value],
    )
    prev = item.review_status
    item.review_status = payload.decision.value
    db.add(
        ReviewAction(
            case_id=item.case_id,
            target_type="evidence_item",
            target_id=item.id,
            previous_status=prev,
            new_status=payload.decision.value,
            reviewer_id=current_user.id,
            reviewer_username=current_user.username,
            note=payload.note,
        )
    )
    db.commit()
    db.refresh(item)
    record_audit_log(
        db,
        action="EVIDENCE_REVIEWED",
        resource_type="evidence_item",
        resource_id=item.id,
        case_id=item.case_id,
        user=current_user,
        details={"previous": prev, "new": item.review_status},
    )
    return item


@router.get("/api/cases/{case_id}/entities", response_model=List[EntityResponse])
def list_case_entities(
    case_id: str,
    category: Optional[str] = Query(default=None),
    subcategory: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_case_or_404(
        db,
        case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value, UserRole.ANALYST.value, UserRole.ADMIN.value],
    )
    query = db.query(Entity).filter(Entity.case_id == case_id)
    if category:
        query = query.filter(Entity.category == category.upper())
    if subcategory:
        query = query.filter(Entity.subcategory == subcategory)
    entities = (
        query.order_by(Entity.category.asc(), Entity.page_number.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return filter_records_by_visibility(db, case_id=case_id, user=current_user, records=entities)


@router.patch("/api/entities/{entity_id}/correct", response_model=EntityResponse)
def correct_entity_record(
    entity_id: str,
    payload: RecordCorrectionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INVESTIGATOR)),
):
    ent = db.query(Entity).filter(Entity.id == entity_id).first()
    if ent is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entity not found.")
    get_case_or_404(db, ent.case_id, user=current_user, allowed_case_roles=[UserRole.INVESTIGATOR.value])
    prev = {
        "category": ent.category,
        "subcategory": ent.subcategory,
        "epistemic_status": ent.epistemic_status,
        "visibility": ent.visibility,
    }
    if payload.category is not None:
        ent.category = payload.category
    if payload.subcategory is not None:
        ent.subcategory = payload.subcategory
    if payload.epistemic_status is not None:
        ent.epistemic_status = payload.epistemic_status
    if payload.visibility is not None:
        ent.visibility = payload.visibility.value
    ent.review_status = "VERIFIED"
    db.add(
        RecordRevision(
            case_id=ent.case_id,
            target_type="entity",
            target_id=ent.id,
            previous_data=prev,
            new_data={
                "category": ent.category,
                "subcategory": ent.subcategory,
                "epistemic_status": ent.epistemic_status,
                "visibility": ent.visibility,
            },
            reason=payload.reason,
            revised_by=current_user.username,
        )
    )
    db.commit()
    rebuild_case_connections(db, ent.case_id)
    invalidate_case_chat_cache(db, ent.case_id)
    db.refresh(ent)
    return ent


@router.patch("/api/evidence/{evidence_id}/correct", response_model=EvidenceItemResponse)
def correct_evidence_record(
    evidence_id: str,
    payload: RecordCorrectionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INVESTIGATOR)),
):
    ev = db.query(EvidenceItem).filter(EvidenceItem.id == evidence_id).first()
    if ev is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence item not found.")
    get_case_or_404(db, ev.case_id, user=current_user, allowed_case_roles=[UserRole.INVESTIGATOR.value])
    prev = {
        "category": ev.category,
        "epistemic_status": ev.epistemic_status,
        "visibility": ev.visibility,
        "description": ev.description,
    }
    if payload.category is not None:
        ev.category = payload.category
    if payload.epistemic_status is not None:
        ev.epistemic_status = payload.epistemic_status
    if payload.visibility is not None:
        ev.visibility = payload.visibility.value
    if payload.description is not None:
        ev.description = payload.description
    ev.review_status = "VERIFIED"
    db.add(
        RecordRevision(
            case_id=ev.case_id,
            target_type="evidence_item",
            target_id=ev.id,
            previous_data=prev,
            new_data={
                "category": ev.category,
                "epistemic_status": ev.epistemic_status,
                "visibility": ev.visibility,
                "description": ev.description,
            },
            reason=payload.reason,
            revised_by=current_user.username,
        )
    )
    db.commit()
    rebuild_case_connections(db, ev.case_id)
    invalidate_case_chat_cache(db, ev.case_id)
    db.refresh(ev)
    return ev


@router.get("/api/cases/{case_id}/timeline", response_model=List[TimelineEventResponse])
def get_case_timeline(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_case_or_404(db, case_id, user=current_user)
    events = get_sorted_timeline(db, case_id)
    return filter_records_by_visibility(db, case_id=case_id, user=current_user, records=events)


@router.post(
    "/api/cases/{case_id}/notes",
    response_model=InvestigatorNoteResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_investigator_note(
    case_id: str,
    payload: InvestigatorNoteCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INVESTIGATOR)),
):
    get_case_or_404(
        db,
        case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value],
    )
    note = InvestigatorNote(
        case_id=case_id,
        author_id=current_user.id,
        author_username=current_user.username,
        title=payload.title,
        content=payload.content,
        note_origin="INVESTIGATOR_CREATED_NOTE",
        linked_document_id=payload.linked_document_id,
        linked_evidence_id=payload.linked_evidence_id,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    record_audit_log(
        db,
        action="INVESTIGATOR_NOTE_CREATED",
        resource_type="investigator_note",
        resource_id=note.id,
        case_id=case_id,
        user=current_user,
    )
    return note


@router.get("/api/cases/{case_id}/notes", response_model=List[InvestigatorNoteResponse])
def list_investigator_notes(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INVESTIGATOR, UserRole.ANALYST, UserRole.ADMIN)),
):
    get_case_or_404(
        db,
        case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value, UserRole.ANALYST.value, UserRole.ADMIN.value],
    )
    notes = (
        db.query(InvestigatorNote)
        .filter(InvestigatorNote.case_id == case_id)
        .order_by(InvestigatorNote.created_at.desc())
        .all()
    )
    return filter_records_by_visibility(db, case_id=case_id, user=current_user, records=notes, owner_attr="author_username")


@router.post(
    "/api/cases/{case_id}/bookmarks",
    response_model=BookmarkResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_bookmark(
    case_id: str,
    payload: BookmarkCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_case_or_404(db, case_id, user=current_user)
    bm = Bookmark(
        case_id=case_id,
        user_id=current_user.id,
        target_type=payload.target_type,
        target_id=payload.target_id,
        label=payload.label,
        note=payload.note,
    )
    db.add(bm)
    db.commit()
    db.refresh(bm)
    return bm


@router.get("/api/cases/{case_id}/bookmarks", response_model=List[BookmarkResponse])
def list_bookmarks(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_case_or_404(db, case_id, user=current_user)
    return (
        db.query(Bookmark)
        .filter(Bookmark.case_id == case_id, Bookmark.user_id == current_user.id)
        .order_by(Bookmark.created_at.desc())
        .all()
    )
