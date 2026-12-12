"""Specialized modular investigation agents (controlled tools, not uncontrolled agents)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.database.models import Document, Entity, EvidenceConnection, EvidenceItem
from app.database.schemas import (
    AnswerClaimSchema,
    Citation,
    ContradictionsResponse,
    GroundingReport,
    MissingInformationResponse,
)
from app.intelligence.validation import validate_and_sanitize_claims
from app.services.connection_engine import build_case_graph
from app.services.missing_info_service import (
    analyze_contradictions,
    analyze_missing_information,
)
from app.services.retrieval_service import retrieve_relevant_chunks
from app.services.timeline_builder import get_sorted_timeline


class DocumentIntelligenceAgent:
    """Retrieves document inventory, classifications, and unreadable-page diagnostics."""

    def inspect_inventory(self, db: Session, case_id: str) -> Dict[str, Any]:
        docs = (
            db.query(Document)
            .filter(Document.case_id == case_id, Document.is_deleted.is_(False))
            .all()
        )
        return {
            "document_count": len(docs),
            "documents": [
                {
                    "id": d.id,
                    "filename": d.original_filename,
                    "classification": d.classification,
                    "status": d.processing_status,
                    "page_count": d.page_count,
                    "failed_pages": d.failed_pages or [],
                    "ocr_pages": d.ocr_pages or [],
                }
                for d in docs
            ],
        }


class EvidenceIntelligenceAgent:
    """Queries documented evidence items without fabricating missing descriptions."""

    def search_evidence(
        self,
        db: Session,
        case_id: str,
        category: Optional[str] = None,
    ) -> List[EvidenceItem]:
        query = db.query(EvidenceItem).filter(EvidenceItem.case_id == case_id)
        if category:
            query = query.filter(EvidenceItem.category == category)
        return query.order_by(EvidenceItem.page_number.asc()).all()


class EntityIntelligenceAgent:
    """Queries extracted people, locations, and dates preserving identity ambiguity."""

    def search_entities(
        self,
        db: Session,
        case_id: str,
        category: Optional[str] = None,
    ) -> List[Entity]:
        query = db.query(Entity).filter(Entity.case_id == case_id)
        if category:
            query = query.filter(Entity.category == category.upper())
        return query.order_by(Entity.page_number.asc()).all()


class ConnectionIntelligenceAgent:
    """Inspects documented evidence relationships and graph paths."""

    def get_connections(self, db: Session, case_id: str) -> List[Dict[str, Any]]:
        conns = (
            db.query(EvidenceConnection)
            .filter(
                EvidenceConnection.case_id == case_id,
                EvidenceConnection.relationship_type != "DOCUMENTED_BY",
            )
            .all()
        )
        return [
            {
                "id": c.id,
                "relationship_type": c.relationship_type,
                "description": c.description,
                "classification": c.classification,
                "verification_status": c.verification_status,
                "supporting_document_id": c.supporting_document_id,
                "supporting_page_number": c.supporting_page_number,
                "supporting_passage": c.supporting_passage,
            }
            for c in conns
        ]

    def get_graph_summary(self, db: Session, case_id: str) -> Dict[str, Any]:
        g = build_case_graph(db, case_id)
        return {"node_count": g.node_count, "edge_count": g.edge_count}


class TimelineIntelligenceAgent:
    """Provides chronological documented events preserving date precision."""

    def get_timeline(self, db: Session, case_id: str) -> List[Dict[str, Any]]:
        events = get_sorted_timeline(db, case_id)
        return [
            {
                "id": ev.id,
                "event_type": ev.event_type,
                "description": ev.description,
                "event_date_raw": ev.event_date_raw,
                "date_precision": ev.date_precision,
                "document_id": ev.document_id,
                "page_number": ev.page_number,
                "has_date_discrepancy": ev.has_date_discrepancy,
            }
            for ev in events
        ]


class ContradictionIntelligenceAgent:
    """Compares records neutrally for potential inconsistencies without adjudicating truth."""

    def inspect(self, db: Session, case_id: str) -> ContradictionsResponse:
        return analyze_contradictions(db, case_id)


class InvestigationGapAgent:
    """Identifies missing referenced documents, incomplete items, and neutral review questions."""

    def inspect(self, db: Session, case_id: str) -> MissingInformationResponse:
        return analyze_missing_information(db, case_id)


class EvidenceVerificationAgent:
    """Validates citations, passage support, case ownership, document version, and claim grounding."""

    def verify_answer(
        self,
        raw_answer: str,
        retrieved_chunks: List[Dict[str, Any]],
        citations: List[Citation],
        db: Optional[Session] = None,
        case_id: Optional[str] = None,
        include_other_cases: bool = False,
    ) -> tuple[str, GroundingReport, List[AnswerClaimSchema], str]:
        return validate_and_sanitize_claims(
            raw_answer,
            retrieved_chunks,
            citations=citations,
            db=db,
            case_id=case_id,
            include_other_cases=include_other_cases,
        )

    def retrieve_evidence(
        self,
        db: Session,
        *,
        case_id: str,
        query: str,
        top_k: int = 6,
        include_other_cases: bool = False,
        document_classification: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        return retrieve_relevant_chunks(
            db,
            case_id=case_id,
            query=query,
            top_k=top_k,
            include_other_cases=include_other_cases,
            document_classification=document_classification,
        )
