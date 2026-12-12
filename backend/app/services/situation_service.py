"""Investigator information submissions, Situation Analysis, auditable revisions, and engine sync."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.database.models import (
    Case,
    ContradictionRecord,
    Document,
    Entity,
    EvidenceConnection,
    EvidenceItem,
    InvestigatorSubmission,
    RecordRevision,
    TimelineEvent,
    User,
)
from app.services.connection_engine import rebuild_case_connections
from app.services.entity_extractor import extract_entities_from_page
from app.services.evidence_extractor import extract_evidence_from_page
from app.services.evolution_engine import invalidate_case_chat_cache
from app.services.missing_info_service import sync_blind_spot_gaps
from app.services.timeline_builder import (
    extract_timeline_events_from_page,
    flag_timeline_date_discrepancies,
    parse_documented_date,
)

_TIME_FINDER = re.compile(r"\b(?:[01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d)?\s*(?:AM|PM|am|pm|hrs|hours)?\b")


def _token_set(text: str) -> set[str]:
    stop = {"the", "and", "that", "this", "with", "from", "were", "was", "have", "been", "stated", "reported"}
    return {t for t in re.findall(r"[a-z0-9_-]{3,}", (text or "").lower()) if t not in stop}


def analyze_situation_against_records(
    db: Session,
    *,
    case_id: str,
    submission: InvestigatorSubmission,
) -> Dict[str, Any]:
    """Compare an investigator submission against authorized case records and return neutral analysis."""
    sub_tokens = _token_set(f"{submission.title} {submission.content}")
    sub_times = set(_TIME_FINDER.findall(submission.content or ""))
    if submission.event_time_raw:
        sub_times.add(submission.event_time_raw.strip())
    _, sub_date_norm, _ = parse_documented_date(
        f"{submission.event_date_raw or ''} {submission.content or ''}"
    )

    docs = {
        d.id: d.original_filename
        for d in db.query(Document).filter(Document.case_id == case_id, Document.is_deleted.is_(False)).all()
    }
    evidence_items = db.query(EvidenceItem).filter(EvidenceItem.case_id == case_id).all()
    events = db.query(TimelineEvent).filter(TimelineEvent.case_id == case_id).all()

    comparisons: List[Dict[str, Any]] = []
    follow_ups: List[str] = []

    for ev in evidence_items:
        ev_tokens = _token_set(f"{ev.title} {ev.description} {ev.source_passage}")
        overlap = sub_tokens & ev_tokens
        if len(overlap) < 2:
            continue
        ev_times = set(_TIME_FINDER.findall(ev.source_passage or ""))
        classification = "Consistent"
        explanation = "Submitted information shares common entities/topics with documented record."
        missing_clarification = None

        if sub_times and ev_times and sub_times.isdisjoint(ev_times):
            classification = "Potential inconsistency"
            explanation = (
                f"Submitted time ({', '.join(sorted(sub_times))}) differs from time documented in "
                f"'{docs.get(ev.document_id, 'document')}' ({', '.join(sorted(ev_times))})."
            )
            missing_clarification = "Confirm whether the discrepancy reflects two distinct events or an observational estimation difference."
        elif any(neg in submission.content.lower() for neg in ("not ", "never ", "denied", "did not")) != any(
            neg in (ev.source_passage or "").lower() for neg in ("not ", "never ", "denied", "did not")
        ):
            classification = "Conflicting documented statements"
            explanation = "Negation polarity differs between investigator submission and documentary passage."
            missing_clarification = "Obtain corroborating witness or forensic documentation clarifying both accounts."

        comparisons.append(
            {
                "statement_a": submission.content,
                "source_a": f"Investigator submission ({submission.author_username})",
                "statement_b": ev.source_passage,
                "source_b": f"{docs.get(ev.document_id, ev.document_id)} (Page {ev.page_number})",
                "classification": classification,
                "explanation": explanation,
                "missing_clarification": missing_clarification,
                "verification_state": submission.verification_status,
            }
        )

    if sub_date_norm:
        for tev in events:
            if tev.event_date_normalized and tev.event_date_normalized != sub_date_norm:
                tev_tokens = _token_set(tev.description)
                if len(sub_tokens & tev_tokens) >= 2:
                    comparisons.append(
                        {
                            "statement_a": submission.content,
                            "source_a": f"Investigator submission ({submission.author_username})",
                            "statement_b": tev.description,
                            "source_b": f"{docs.get(tev.document_id, tev.document_id)} (Page {tev.page_number})",
                            "classification": "Potential inconsistency",
                            "explanation": f"Date '{sub_date_norm}' differs from recorded timeline date '{tev.event_date_normalized}'.",
                            "missing_clarification": "Verify which source document records the primary event date versus reporting date.",
                            "verification_state": submission.verification_status,
                        }
                    )

    if not comparisons:
        follow_ups.extend(
            [
                "Which document or witness account in the case record relates directly to this situation?",
                "What exact date, time, or physical source reference supports this observation?",
                "Is this situation awaiting laboratory, CCTV, or judicial confirmation?",
            ]
        )
    else:
        follow_ups.extend(
            [
                "Which event requires further examination first to resolve the time/date discrepancy?",
                "Is there another primary document or statement that could clarify both records?",
                "Should this submission remain investigator-only or be shared with analysts for review?",
            ]
        )

    overall_classification = (
        comparisons[0]["classification"]
        if comparisons
        else ("Insufficient context" if not submission.source_reference else "Requires investigator review")
    )
    return {
        "classification": overall_classification,
        "comparisons": comparisons[:8],
        "follow_up_questions": follow_ups,
    }


def process_submission_through_engines(
    db: Session,
    *,
    case: Case,
    submission: InvestigatorSubmission,
) -> InvestigatorSubmission:
    """Propagate investigator-submitted observation/situation across Observation, Timeline, Connection, Contradiction & Blind Spot."""
    analysis = analyze_situation_against_records(db, case_id=case.id, submission=submission)
    submission.analysis_result = analysis

    if submission.linked_document_id:
        # Link extracted observations only if anchored cleanly; keep epistemic_status strictly attributed
        entities = extract_entities_from_page(submission.content, 1)
        for ent in entities:
            db.add(
                Entity(
                    case_id=case.id,
                    document_id=submission.linked_document_id,
                    page_number=1,
                    category=ent.category,
                    subcategory=ent.subcategory,
                    name=ent.name,
                    epistemic_status="investigative_finding",
                    is_ambiguous=ent.is_ambiguous,
                    ambiguity_note=ent.ambiguity_note,
                    source_passage=f"[Investigator Submission by {submission.author_username}] {submission.content[:400]}",
                    visibility=submission.visibility,
                    attributes={"submission_id": submission.id, "attributed_to": submission.author_username},
                )
            )
        timeline_recs = extract_timeline_events_from_page(
            f"{submission.event_date_raw or ''} {submission.event_time_raw or ''} {submission.content}",
            1,
        )
        for tev in timeline_recs:
            db.add(
                TimelineEvent(
                    case_id=case.id,
                    document_id=submission.linked_document_id,
                    page_number=1,
                    event_type=tev.event_type,
                    event_category=tev.event_category,
                    description=f"[Investigator Submission: {submission.title}] {tev.description}",
                    event_date_raw=submission.event_date_raw or tev.event_date_raw,
                    event_time_raw=submission.event_time_raw or tev.event_time_raw,
                    event_date_normalized=tev.event_date_normalized,
                    date_precision=tev.date_precision,
                    epistemic_status="investigative_finding",
                    visibility=submission.visibility,
                )
            )
    else:
        # Also extract evidence items when linked doc exists; skip creating fake doc references
        pass

    db.commit()
    flag_timeline_date_discrepancies(db, case.id)
    rebuild_case_connections(db, case.id)
    sync_blind_spot_gaps(db, case.id)
    invalidate_case_chat_cache(db, case.id)
    db.refresh(submission)
    return submission


def revise_submission(
    db: Session,
    *,
    submission: InvestigatorSubmission,
    actor: User,
    title: Optional[str],
    content: Optional[str],
    event_date_raw: Optional[str],
    event_time_raw: Optional[str],
    source_reference: Optional[str],
    visibility: Optional[str],
    reason: str,
) -> InvestigatorSubmission:
    prev_snapshot = {
        "revision_number": submission.revision_number,
        "title": submission.title,
        "content": submission.content,
        "event_date_raw": submission.event_date_raw,
        "event_time_raw": submission.event_time_raw,
        "source_reference": submission.source_reference,
        "visibility": submission.visibility,
        "revised_at": datetime.now(timezone.utc).isoformat(),
        "revised_by": actor.username,
        "reason": reason,
    }
    history = list(submission.revision_history or [])
    history.append(prev_snapshot)

    if title is not None:
        submission.title = title
    if content is not None:
        submission.content = content
    if event_date_raw is not None:
        submission.event_date_raw = event_date_raw
    if event_time_raw is not None:
        submission.event_time_raw = event_time_raw
    if source_reference is not None:
        submission.source_reference = source_reference
    if visibility is not None:
        submission.visibility = visibility

    submission.revision_number = (submission.revision_number or 1) + 1
    submission.revision_history = history

    new_snapshot = {
        "title": submission.title,
        "content": submission.content,
        "visibility": submission.visibility,
        "revision_number": submission.revision_number,
    }
    db.add(
        RecordRevision(
            case_id=submission.case_id,
            target_type="investigator_submission",
            target_id=submission.id,
            previous_data=prev_snapshot,
            new_data=new_snapshot,
            reason=reason,
            revised_by=actor.username,
        )
    )
    case = db.query(Case).filter(Case.id == submission.case_id).first()
    if case is not None:
        submission.analysis_result = analyze_situation_against_records(db, case_id=case.id, submission=submission)
    db.commit()
    if case is not None:
        invalidate_case_chat_cache(db, case.id)
    db.refresh(submission)
    return submission
