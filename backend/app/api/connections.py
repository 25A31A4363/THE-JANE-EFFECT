"""Evidence connections, knowledge graph visualization, path queries, and human review endpoints."""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_case_or_404
from app.database.connection import get_db
from app.database.models import EvidenceConnection, ReviewAction, User
from app.database.schemas import (
    ConnectionVerifyRequest,
    EvidenceConnectionResponse,
    EvidenceGraphResponse,
    GraphPathRequest,
    GraphPathResponse,
    ReviewDecisionRequest,
    UserRole,
)
from app.services.auth_service import get_current_user, record_audit_log, require_roles
from app.services.connection_engine import (
    build_case_graph,
    explain_connection,
    find_evidence_path,
    verify_connection,
)
from app.services.visibility_service import filter_records_by_visibility

router = APIRouter(tags=["Evidence Connections & Knowledge Graph"])


@router.get("/api/cases/{case_id}/connections", response_model=List[EvidenceConnectionResponse])
def list_connections(
    case_id: str,
    verification_status: Optional[str] = Query(default=None),
    classification: Optional[str] = Query(default=None),
    include_provenance: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_case_or_404(
        db,
        case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value, UserRole.ANALYST.value, UserRole.ADMIN.value],
    )
    query = db.query(EvidenceConnection).filter(EvidenceConnection.case_id == case_id)
    if not include_provenance:
        query = query.filter(EvidenceConnection.relationship_type != "DOCUMENTED_BY")
    if verification_status:
        query = query.filter(EvidenceConnection.verification_status == verification_status)
    if classification:
        query = query.filter(EvidenceConnection.classification == classification)
    rows = query.order_by(EvidenceConnection.created_at.asc()).all()
    return filter_records_by_visibility(db, case_id=case_id, user=current_user, records=rows)


@router.get("/api/cases/{case_id}/graph", response_model=EvidenceGraphResponse)
def get_evidence_graph(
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
    return build_case_graph(db, case_id, user=current_user)


@router.get("/api/cases/{case_id}/connections/{connection_id}/explain")
def explain_evidence_connection(
    case_id: str,
    connection_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_case_or_404(
        db,
        case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value, UserRole.ANALYST.value, UserRole.ADMIN.value],
    )
    return explain_connection(db, case_id, connection_id)


@router.post("/api/cases/{case_id}/graph/path", response_model=GraphPathResponse)
def query_evidence_graph_path(
    case_id: str,
    payload: GraphPathRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_case_or_404(
        db,
        case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value, UserRole.ANALYST.value, UserRole.ADMIN.value],
    )
    return find_evidence_path(
        db,
        case_id=case_id,
        source_node_id=payload.source_node_id,
        target_node_id=payload.target_node_id,
        max_depth=payload.max_depth,
        user=current_user,
    )


@router.post(
    "/api/cases/{case_id}/connections/{connection_id}/verify",
    response_model=EvidenceConnectionResponse,
)
def verify_evidence_connection(
    case_id: str,
    connection_id: str,
    payload: ConnectionVerifyRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INVESTIGATOR)),
):
    get_case_or_404(
        db,
        case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value],
    )
    prev_row = (
        db.query(EvidenceConnection)
        .filter(EvidenceConnection.id == connection_id, EvidenceConnection.case_id == case_id)
        .first()
    )
    prev_status = prev_row.verification_status if prev_row else "UNKNOWN"
    updated = verify_connection(
        db,
        case_id=case_id,
        connection_id=connection_id,
        decision=payload.decision,
        classification=payload.classification,
        note=payload.note,
        user=current_user,
    )
    db.add(
        ReviewAction(
            case_id=case_id,
            target_type="relationship",
            target_id=updated.id,
            previous_status=prev_status,
            new_status=updated.verification_status,
            reviewer_id=current_user.id,
            reviewer_username=current_user.username,
            note=payload.note,
        )
    )
    db.commit()
    record_audit_log(
        db,
        action="CONNECTION_VERIFIED",
        resource_type="evidence_connection",
        resource_id=updated.id,
        case_id=case_id,
        user=current_user,
        details={
            "decision": updated.verification_status,
            "classification": updated.classification,
        },
    )
    return updated


@router.post("/api/relationships/{relationship_id}/review", response_model=EvidenceConnectionResponse)
def review_relationship(
    relationship_id: str,
    payload: ReviewDecisionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.INVESTIGATOR)),
):
    conn = db.query(EvidenceConnection).filter(EvidenceConnection.id == relationship_id).first()
    if conn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Relationship not found.")
    get_case_or_404(
        db,
        conn.case_id,
        user=current_user,
        allowed_case_roles=[UserRole.INVESTIGATOR.value],
    )
    prev = conn.verification_status
    updated = verify_connection(
        db,
        case_id=conn.case_id,
        connection_id=conn.id,
        decision=payload.decision,
        classification=None,
        note=payload.note,
        user=current_user,
    )
    db.add(
        ReviewAction(
            case_id=conn.case_id,
            target_type="relationship",
            target_id=conn.id,
            previous_status=prev,
            new_status=updated.verification_status,
            reviewer_id=current_user.id,
            reviewer_username=current_user.username,
            note=payload.note,
        )
    )
    db.commit()
    record_audit_log(
        db,
        action="RELATIONSHIP_REVIEWED",
        resource_type="relationship",
        resource_id=updated.id,
        case_id=conn.case_id,
        user=current_user,
        details={"previous": prev, "new": updated.verification_status},
    )
    return updated
