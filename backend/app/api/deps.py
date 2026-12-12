"""Shared API helpers enforcing case lookup and case-level authorization."""

from __future__ import annotations

from typing import Iterable, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.database.models import Case, User
from app.services.auth_service import authorize_case_access


def get_case_or_404(
    db: Session,
    case_id: str,
    user: Optional[User] = None,
    allowed_case_roles: Optional[Iterable[str]] = None,
) -> Case:
    case = db.query(Case).filter(Case.id == case_id).first()
    if case is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Case '{case_id}' not found.",
        )
    if user is not None:
        authorize_case_access(db, case, user, allowed_case_roles=allowed_case_roles)
    return case
