"""Record-level confidentiality, role-based visibility filtering, and investigator capacity guards."""

from __future__ import annotations

from typing import Iterable, List, Optional, Set, TypeVar

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.models import Case, CaseMembership, Document, SystemSetting, User
from app.database.schemas import UserRole, VisibilityClassification

T = TypeVar("T")

_VIEWER_VISIBILITIES: Set[str] = {
    VisibilityClassification.PUBLIC.value,
    VisibilityClassification.SHARED_WITH_VIEWERS.value,
}

_ANALYST_VISIBILITIES: Set[str] = {
    VisibilityClassification.PUBLIC.value,
    VisibilityClassification.SHARED_WITH_VIEWERS.value,
    VisibilityClassification.SHARED_WITH_ANALYSTS.value,
}

_INVESTIGATOR_VISIBILITIES: Set[str] = {
    VisibilityClassification.PUBLIC.value,
    VisibilityClassification.SHARED_WITH_VIEWERS.value,
    VisibilityClassification.SHARED_WITH_ANALYSTS.value,
    VisibilityClassification.INVESTIGATOR_ONLY.value,
}


def get_case_membership(db: Session, case_id: str, user_id: str) -> Optional[CaseMembership]:
    return (
        db.query(CaseMembership)
        .filter(CaseMembership.case_id == case_id, CaseMembership.user_id == user_id)
        .first()
    )


def get_effective_case_role(user: User, membership: Optional[CaseMembership]) -> str:
    if membership is not None:
        return membership.case_role
    return user.role


def can_view_visibility(
    *,
    user: Optional[User],
    membership: Optional[CaseMembership],
    visibility: str,
    owner_username: Optional[str] = None,
) -> bool:
    vis = (visibility or VisibilityClassification.INVESTIGATOR_ONLY.value).lower()
    if vis == VisibilityClassification.PUBLIC.value:
        return True
    if user is None:
        return False
    if membership is None:
        return False

    eff_role = get_effective_case_role(user, membership)
    if vis == VisibilityClassification.RESTRICTED.value:
        if owner_username and owner_username == user.username:
            return True
        return bool(membership.can_view_restricted)

    if eff_role == UserRole.VIEWER.value:
        return vis in _VIEWER_VISIBILITIES
    if eff_role == UserRole.ANALYST.value:
        return vis in _ANALYST_VISIBILITIES
    if eff_role in {UserRole.INVESTIGATOR.value, UserRole.ADMIN.value}:
        return vis in _INVESTIGATOR_VISIBILITIES
    return False


def filter_records_by_visibility(
    db: Session,
    *,
    case_id: str,
    user: User,
    records: Iterable[T],
    owner_attr: str = "uploaded_by",
) -> List[T]:
    membership = get_case_membership(db, case_id, user.id)
    out: List[T] = []
    for rec in records:
        vis = getattr(rec, "visibility", VisibilityClassification.INVESTIGATOR_ONLY.value)
        owner = getattr(rec, owner_attr, None) or getattr(rec, "author_username", None)
        if can_view_visibility(user=user, membership=membership, visibility=vis, owner_username=owner):
            out.append(rec)
    return out


def get_authorized_document_ids(db: Session, case_id: str, user: User) -> Set[str]:
    docs = (
        db.query(Document)
        .filter(Document.case_id == case_id, Document.is_deleted.is_(False))
        .all()
    )
    return {d.id for d in filter_records_by_visibility(db, case_id=case_id, user=user, records=docs, owner_attr="uploaded_by")}


def should_serve_redacted(user: User, membership: Optional[CaseMembership], doc: Document) -> bool:
    """Viewers and analysts receive redacted copy when present and doc is not public/unrestricted."""
    if not doc.redacted_file_path:
        return False
    eff_role = get_effective_case_role(user, membership)
    if eff_role in {UserRole.VIEWER.value, UserRole.ANALYST.value}:
        return doc.visibility != VisibilityClassification.PUBLIC.value
    return False


def get_max_investigators_limit(db: Session) -> int:
    row = db.query(SystemSetting).filter(SystemSetting.key == "max_investigators").first()
    if row is not None:
        try:
            return max(1, int(row.value))
        except ValueError:
            pass
    return max(1, get_settings().max_investigators)


def count_active_investigators(db: Session) -> int:
    return (
        db.query(User)
        .filter(
            User.role == UserRole.INVESTIGATOR.value,
            User.is_active.is_(True),
            User.approval_status == "approved",
        )
        .count()
    )


def acquire_capacity_write_lock(db: Session) -> None:
    """Acquire an immediate database write lock on SQLite to prevent concurrent capacity races."""
    bind = db.get_bind()
    if bind is not None and str(bind.url).startswith("sqlite"):
        try:
            db.execute(text("BEGIN IMMEDIATE"))
        except Exception:
            # Already inside an active transaction in this session
            pass


def assert_investigator_capacity_available(db: Session, *, exclude_user_id: Optional[str] = None) -> None:
    acquire_capacity_write_lock(db)
    limit = get_max_investigators_limit(db)
    query = db.query(User).filter(
        User.role == UserRole.INVESTIGATOR.value,
        User.is_active.is_(True),
        User.approval_status == "approved",
    )
    if exclude_user_id:
        query = query.filter(User.id != exclude_user_id)
    current = query.count()
    if current >= limit:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Investigator capacity limit reached ({current}/{limit}). "
                "Administrator approval or limit adjustment is required before adding another investigator."
            ),
        )


def assert_case_investigator_limit(db: Session, case: Case, *, adding_user_id: str) -> None:
    if case.max_investigators is None:
        return
    current = (
        db.query(CaseMembership)
        .filter(
            CaseMembership.case_id == case.id,
            CaseMembership.case_role == UserRole.INVESTIGATOR.value,
            CaseMembership.user_id != adding_user_id,
        )
        .count()
    )
    if current >= case.max_investigators:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Case investigator limit reached ({current}/{case.max_investigators}).",
        )
