"""Hybrid and semantic search endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_case_or_404
from app.database.connection import get_db
from app.database.models import User
from app.database.schemas import SearchHit, SearchRequest, SearchResponse, UserRole
from app.services.auth_service import get_current_user
from app.services.retrieval_service import retrieve_relevant_chunks
from app.services.visibility_service import get_authorized_document_ids

router = APIRouter(prefix="/api/cases/{case_id}", tags=["Case Search"])


@router.post("/search", response_model=SearchResponse)
def hybrid_search_case(
    case_id: str,
    payload: SearchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_case_or_404(
        db,
        case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value, UserRole.ANALYST.value, UserRole.ADMIN.value],
    )
    allowed_docs = get_authorized_document_ids(db, case_id, current_user)
    hits = retrieve_relevant_chunks(
        db,
        case_id=case_id,
        query=payload.query,
        top_k=payload.top_k,
        include_other_cases=payload.include_other_cases,
        document_id_filter=payload.document_id,
        document_classification=payload.document_classification,
        semantic_only=False,
        allowed_document_ids=allowed_docs,
    )
    return SearchResponse(
        case_id=case_id,
        query=payload.query,
        total_hits=len(hits),
        hits=[SearchHit(**h) for h in hits],
    )


@router.post("/search/semantic", response_model=SearchResponse)
def semantic_search_case(
    case_id: str,
    payload: SearchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_case_or_404(
        db,
        case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value, UserRole.ANALYST.value, UserRole.ADMIN.value],
    )
    allowed_docs = get_authorized_document_ids(db, case_id, current_user)
    hits = retrieve_relevant_chunks(
        db,
        case_id=case_id,
        query=payload.query,
        top_k=payload.top_k,
        include_other_cases=payload.include_other_cases,
        document_id_filter=payload.document_id,
        document_classification=payload.document_classification,
        semantic_only=True,
        allowed_document_ids=allowed_docs,
    )
    return SearchResponse(
        case_id=case_id,
        query=payload.query,
        total_hits=len(hits),
        hits=[SearchHit(**h) for h in hits],
    )
