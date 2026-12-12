"""Case management and case-membership REST endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_case_or_404
from app.database.connection import get_db
from app.database.models import (
    Case,
    CaseMembership,
    Document,
    Entity,
    EvidenceConnection,
    EvidenceItem,
    TimelineEvent,
    User,
)
from app.database.schemas import (
    AssistantState,
    CaseCreateRequest,
    CaseMemberAddRequest,
    CaseResponse,
    CaseStatus,
    CaseStatusUpdateRequest,
    PublicCaseSummaryResponse,
    UserRole,
)
from app.services.auth_service import (
    get_current_user,
    get_optional_current_user,
    record_audit_log,
    require_roles,
)
from app.services.state_service import set_assistant_state
from app.services.visibility_service import (
    assert_case_investigator_limit,
    can_view_visibility,
    filter_records_by_visibility,
    get_case_membership,
)

router = APIRouter(prefix="/api/cases", tags=["Case Management"])


class CaseVisibilityUpdateRequest(BaseModel):
    is_public: Optional[bool] = None
    public_summary: Optional[str] = Field(default=None, max_length=3000)
    max_investigators: Optional[int] = Field(default=None, ge=1, le=100)


def _serialize_case(db: Session, case: Case, user: Optional[User] = None) -> CaseResponse:
    docs = (
        db.query(Document)
        .filter(Document.case_id == case.id, Document.is_deleted.is_(False))
        .all()
    )
    if user is not None:
        docs = filter_records_by_visibility(db, case_id=case.id, user=user, records=docs, owner_attr="uploaded_by")
        entities = filter_records_by_visibility(
            db, case_id=case.id, user=user, records=db.query(Entity).filter(Entity.case_id == case.id).all()
        )
        evidence = filter_records_by_visibility(
            db, case_id=case.id, user=user, records=db.query(EvidenceItem).filter(EvidenceItem.case_id == case.id).all()
        )
        timeline = filter_records_by_visibility(
            db, case_id=case.id, user=user, records=db.query(TimelineEvent).filter(TimelineEvent.case_id == case.id).all()
        )
        connections = filter_records_by_visibility(
            db,
            case_id=case.id,
            user=user,
            records=db.query(EvidenceConnection)
            .filter(EvidenceConnection.case_id == case.id, EvidenceConnection.relationship_type != "DOCUMENTED_BY")
            .all(),
        )
        membership = get_case_membership(db, case.id, user.id)
        show_members = membership is not None and membership.case_role in {
            UserRole.INVESTIGATOR.value,
            UserRole.ANALYST.value,
            UserRole.ADMIN.value,
        }
    else:
        entities = []
        evidence = []
        timeline = []
        connections = []
        show_members = False

    assigned_inv: List[str] = []
    if show_members:
        rows = (
            db.query(User.username)
            .join(CaseMembership, CaseMembership.user_id == User.id)
            .filter(CaseMembership.case_id == case.id, CaseMembership.case_role == UserRole.INVESTIGATOR.value)
            .all()
        )
        assigned_inv = [r[0] for r in rows]

    pdf_count = sum(1 for d in docs if (d.original_filename or "").lower().endswith(".pdf"))

    return CaseResponse(
        id=case.id,
        title=case.title,
        description=case.description,
        country=case.country,
        state=case.state,
        district=case.district,
        incident_date=case.incident_date,
        status=CaseStatus(case.status),
        is_public=case.is_public,
        public_summary=case.public_summary,
        max_investigators=case.max_investigators,
        created_by=case.created_by,
        created_at=case.created_at,
        updated_at=case.updated_at,
        status_updated_by=case.status_updated_by,
        status_updated_at=case.status_updated_at,
        status_reason=case.status_reason,
        document_count=len(docs),
        evidence_count=len(evidence),
        entity_count=len(entities),
        timeline_event_count=len(timeline),
        connection_count=len(connections),
        assigned_investigators=assigned_inv,
        available_reports_count=pdf_count,
    )


@router.post("", response_model=CaseResponse, status_code=status.HTTP_201_CREATED)
def create_case(
    payload: CaseCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INVESTIGATOR, UserRole.ADMIN)),
):
    case = Case(
        title=payload.title,
        description=payload.description,
        country=payload.country,
        state=payload.state,
        district=payload.district,
        incident_date=payload.incident_date,
        status=CaseStatus.CREATED.value,
        is_public=payload.is_public,
        public_summary=payload.public_summary,
        max_investigators=payload.max_investigators,
        created_by=current_user.id,
    )
    db.add(case)
    db.flush()

    db.add(
        CaseMembership(
            case_id=case.id,
            user_id=current_user.id,
            case_role=current_user.role,
            can_view_restricted=True,
            granted_by=current_user.username,
        )
    )
    db.commit()
    db.refresh(case)

    set_assistant_state(db, case.id, AssistantState.IDLE, "Case created. Upload documents to begin analysis.")
    record_audit_log(
        db,
        action="CASE_CREATED",
        resource_type="case",
        resource_id=case.id,
        case_id=case.id,
        user=current_user,
        details={"title": case.title, "is_public": case.is_public},
    )
    return _serialize_case(db, case, user=current_user)


@router.get("/discover", response_model=List[PublicCaseSummaryResponse])
def discover_cases(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """Case discovery endpoint for Start Investigation."""
    if current_user is None:
        cases = (
            db.query(Case)
            .filter(Case.is_public.is_(True))
            .order_by(Case.updated_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
        member_ids: set[str] = set()
    else:
        member_ids = {
            m.case_id
            for m in db.query(CaseMembership.case_id).filter(CaseMembership.user_id == current_user.id).all()
        }
        cases = (
            db.query(Case)
            .filter((Case.is_public.is_(True)) | (Case.id.in_(member_ids) if member_ids else False))
            .order_by(Case.updated_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )

    out: List[PublicCaseSummaryResponse] = []
    for c in cases:
        is_member = c.id in member_ids
        docs = (
            db.query(Document)
            .filter(Document.case_id == c.id, Document.is_deleted.is_(False))
            .all()
        )
        if is_member and current_user is not None:
            visible_docs = filter_records_by_visibility(db, case_id=c.id, user=current_user, records=docs, owner_attr="uploaded_by")
        else:
            visible_docs = [
                d for d in docs if can_view_visibility(user=None, membership=None, visibility=d.visibility)
            ]
        approved_pdfs = sum(1 for d in visible_docs if (d.original_filename or "").lower().endswith(".pdf"))
        safe_desc = (
            c.description
            if (is_member and current_user is not None)
            else (c.public_summary or "Approved public case summary. Authenticate with case access for investigation records.")
        )
        out.append(
            PublicCaseSummaryResponse(
                id=c.id,
                case_number=f"CASE-{c.id[:8].upper()}",
                title=c.title,
                approved_description=safe_desc,
                country=c.country,
                state=c.state,
                district=c.district,
                status=CaseStatus(c.status),
                created_at=c.created_at,
                updated_at=c.updated_at,
                authorized_document_count=len(visible_docs),
                available_reports_count=approved_pdfs,
                requires_authentication=not is_member,
                is_member=is_member,
            )
        )
    return out


@router.get("", response_model=List[CaseResponse])
def list_cases(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    member_case_ids = [
        m.case_id
        for m in db.query(CaseMembership.case_id).filter(CaseMembership.user_id == current_user.id).all()
    ]
    if not member_case_ids:
        return []
    cases = (
        db.query(Case)
        .filter(Case.id.in_(member_case_ids))
        .order_by(Case.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [_serialize_case(db, c, user=current_user) for c in cases]


@router.get("/{case_id}", response_model=CaseResponse)
def get_case(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    case = get_case_or_404(db, case_id, user=current_user)
    return _serialize_case(db, case, user=current_user)


@router.patch("/{case_id}/visibility", response_model=CaseResponse)
def update_case_visibility(
    case_id: str,
    payload: CaseVisibilityUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INVESTIGATOR)),
):
    case = get_case_or_404(
        db,
        case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value],
    )
    if payload.is_public is not None:
        case.is_public = payload.is_public
    if payload.public_summary is not None:
        case.public_summary = payload.public_summary
    if payload.max_investigators is not None:
        case.max_investigators = payload.max_investigators
    db.commit()
    db.refresh(case)
    record_audit_log(
        db,
        action="CASE_VISIBILITY_UPDATED",
        resource_type="case",
        resource_id=case.id,
        case_id=case.id,
        user=current_user,
        details={"is_public": case.is_public, "max_investigators": case.max_investigators},
    )
    return _serialize_case(db, case, user=current_user)


@router.post("/{case_id}/members", status_code=status.HTTP_201_CREATED)
def add_case_member(
    case_id: str,
    payload: CaseMemberAddRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INVESTIGATOR, UserRole.ADMIN)),
):
    if current_user.role == UserRole.ADMIN.value:
        case = get_case_or_404(db, case_id)
    else:
        case = get_case_or_404(
            db,
            case_id,
            user=current_user,
            allowed_case_roles=[UserRole.INVESTIGATOR.value],
        )
    target_user = db.query(User).filter(User.username == payload.username).first()
    if target_user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target user not found.")
    if payload.case_role == UserRole.INVESTIGATOR:
        if target_user.role != UserRole.INVESTIGATOR.value or target_user.approval_status != "approved":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only approved investigators can be assigned as case investigators.",
            )
        assert_case_investigator_limit(db, case, adding_user_id=target_user.id)

    existing = (
        db.query(CaseMembership)
        .filter(CaseMembership.case_id == case.id, CaseMembership.user_id == target_user.id)
        .first()
    )
    if existing is not None:
        existing.case_role = payload.case_role.value
        existing.can_view_restricted = payload.can_view_restricted
        existing.granted_by = current_user.username
    else:
        db.add(
            CaseMembership(
                case_id=case.id,
                user_id=target_user.id,
                case_role=payload.case_role.value,
                can_view_restricted=payload.can_view_restricted,
                granted_by=current_user.username,
            )
        )
    db.commit()
    record_audit_log(
        db,
        action="CASE_MEMBER_GRANTED",
        resource_type="case_membership",
        resource_id=target_user.id,
        case_id=case.id,
        user=current_user,
        details={
            "member_username": target_user.username,
            "case_role": payload.case_role.value,
            "can_view_restricted": payload.can_view_restricted,
        },
    )
    return {
        "case_id": case.id,
        "username": target_user.username,
        "case_role": payload.case_role.value,
        "can_view_restricted": payload.can_view_restricted,
    }


@router.patch("/{case_id}/status", response_model=CaseResponse)
def update_case_status(
    case_id: str,
    payload: CaseStatusUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INVESTIGATOR)),
):
    case = get_case_or_404(
        db,
        case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value],
    )
    previous_status = case.status
    case.status = payload.status.value
    case.status_updated_by = current_user.username
    case.status_updated_at = datetime.now(timezone.utc)
    case.status_reason = payload.reason
    db.commit()
    db.refresh(case)

    if payload.status == CaseStatus.SOLVED_CONFIRMED_BY_INVESTIGATOR:
        set_assistant_state(
            db,
            case.id,
            AssistantState.CASE_SOLVED,
            "The investigator has marked this case as solved.",
        )
    elif payload.status == CaseStatus.CLOSED_BY_INVESTIGATOR:
        set_assistant_state(
            db,
            case.id,
            AssistantState.CASE_CLOSED,
            "The investigator has marked this case as closed.",
        )

    record_audit_log(
        db,
        action="CASE_STATUS_UPDATED",
        resource_type="case",
        resource_id=case.id,
        case_id=case.id,
        user=current_user,
        details={
            "previous_status": previous_status,
            "new_status": payload.status.value,
            "reason": payload.reason,
        },
    )
    return _serialize_case(db, case, user=current_user)
