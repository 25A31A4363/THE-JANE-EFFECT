"""Signature Feature: Live Evidence Evolution Engine (incremental case intelligence)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.database.models import (
    CachedChatAnswer,
    Document,
    Entity,
    EvidenceConnection,
    EvidenceEvolutionReport,
    EvidenceItem,
    TimelineEvent,
)
from app.services.missing_info_service import (
    analyze_contradictions,
    sync_blind_spot_gaps,
)


@dataclass
class CaseSnapshot:
    doc_ids: set[str]
    entity_ids: set[str]
    evidence_ids: set[str]
    event_ids: set[str]
    connection_ids: set[str]


def capture_case_snapshot(db: Session, case_id: str) -> CaseSnapshot:
    return CaseSnapshot(
        doc_ids={
            d.id for d in db.query(Document.id).filter(Document.case_id == case_id, Document.is_deleted.is_(False)).all()
        },
        entity_ids={e.id for e in db.query(Entity.id).filter(Entity.case_id == case_id).all()},
        evidence_ids={ev.id for ev in db.query(EvidenceItem.id).filter(EvidenceItem.case_id == case_id).all()},
        event_ids={t.id for t in db.query(TimelineEvent.id).filter(TimelineEvent.case_id == case_id).all()},
        connection_ids={c.id for c in db.query(EvidenceConnection.id).filter(EvidenceConnection.case_id == case_id).all()},
    )


def invalidate_case_chat_cache(db: Session, case_id: str) -> None:
    db.query(CachedChatAnswer).filter(
        CachedChatAnswer.case_id == case_id,
        CachedChatAnswer.is_valid.is_(True),
    ).update({"is_valid": False})
    db.commit()


def compute_and_record_evolution(
    db: Session,
    *,
    case_id: str,
    trigger_doc: Document,
    before: CaseSnapshot,
) -> EvidenceEvolutionReport:
    """Compute incremental delta after document ingestion, reevaluate gaps, and invalidate cache."""
    gap_delta = sync_blind_spot_gaps(db, case_id)
    contradictions = analyze_contradictions(db, case_id)

    new_entities = db.query(Entity).filter(Entity.case_id == case_id, ~Entity.id.in_(before.entity_ids) if before.entity_ids else True).all()
    new_evidence = db.query(EvidenceItem).filter(EvidenceItem.case_id == case_id, ~EvidenceItem.id.in_(before.evidence_ids) if before.evidence_ids else True).all()
    new_events = db.query(TimelineEvent).filter(TimelineEvent.case_id == case_id, ~TimelineEvent.id.in_(before.event_ids) if before.event_ids else True).all()
    new_conns = (
        db.query(EvidenceConnection)
        .filter(
            EvidenceConnection.case_id == case_id,
            EvidenceConnection.relationship_type != "DOCUMENTED_BY",
            ~EvidenceConnection.id.in_(before.connection_ids) if before.connection_ids else True,
        )
        .all()
    )

    new_inconsistencies: List[Dict[str, Any]] = []
    for c in new_conns:
        if c.classification == "POTENTIAL_CONTRADICTION":
            new_inconsistencies.append(
                {
                    "connection_id": c.id,
                    "description": c.description,
                    "supporting_document_id": c.supporting_document_id,
                    "supporting_page_number": c.supporting_page_number,
                }
            )
    for dt_conflict in contradictions.conflicting_dates:
        if dt_conflict.get("document_id") == trigger_doc.id:
            new_inconsistencies.append(dt_conflict)

    supporting_sources = [
        {
            "document_id": trigger_doc.id,
            "document_version": trigger_doc.current_version,
            "filename": trigger_doc.original_filename,
            "classification": trigger_doc.classification,
            "page_count": trigger_doc.page_count,
        }
    ]

    report = EvidenceEvolutionReport(
        case_id=case_id,
        trigger_document_id=trigger_doc.id,
        trigger_filename=trigger_doc.original_filename,
        newly_available_documents=supporting_sources,
        newly_extracted_observations={
            "entities_added": len(new_entities),
            "evidence_items_added": len(new_evidence),
            "timeline_events_added": len(new_events),
        },
        newly_supported_relationships=[
            {
                "connection_id": c.id,
                "relationship_type": c.relationship_type,
                "description": c.description,
                "classification": c.classification,
                "supporting_document_id": c.supporting_document_id,
                "supporting_page_number": c.supporting_page_number,
            }
            for c in new_conns
        ],
        newly_detected_inconsistencies=new_inconsistencies,
        resolved_workspace_gaps=gap_delta["resolved"],
        remaining_workspace_gaps=gap_delta["remaining"],
        processing_warnings=trigger_doc.failed_pages or [],
        supporting_sources=supporting_sources,
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    invalidate_case_chat_cache(db, case_id)
    return report
