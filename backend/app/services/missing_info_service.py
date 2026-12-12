"""Missing Information (Jane Blind Spot Engine) & Contradiction Intelligence Engine."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Set

from sqlalchemy.orm import Session

from app.database.models import (
    Document,
    DocumentPage,
    EvidenceConnection,
    EvidenceItem,
    MissingInformationRecord,
    TimelineEvent,
    User,
)
from app.database.schemas import (
    ConnectionClassification,
    ContradictionsResponse,
    GapItemSchema,
    MissingInformationResponse,
    VerificationStatus,
)
from app.services.visibility_service import filter_records_by_visibility

_REFERENCED_DOC_PATTERN = re.compile(
    r"\b(?:annexure|exhibit|report|memo|register|fsl\s+report|dna\s+report|cctv\s+footage(?:\s+log\s+report)?|cdr|inquest\s+report|post-mortem\s+report)\s*"
    r"(?:no\.?\s*[A-Za-z0-9/-]+|dated\s+[A-Za-z0-9,/\s-]+|[A-Z]{2,8}-\d+)?\s*"
    r"(?:is\s+|has\s+)?(?:not\s+been\s+supplied|not\s+supplied|not\s+enclosed|not\s+attached|awaited|missing|not\s+produced|pending|not\s+available|unavailable|not\s+uploaded)\b",
    re.IGNORECASE,
)

_EXPLICIT_MISSING_DOC_FILENAME = re.compile(
    r"\b([A-Za-z0-9_.-]+\.pdf)\b[^.]{0,80}\b(?:missing|not\s+uploaded|unavailable|not\s+attached|pending)\b",
    re.IGNORECASE,
)


def _gap_addressed_by_documents(gap: MissingInformationRecord, active_docs: List[Document], active_pages: List[DocumentPage]) -> Document | None:
    """Check whether a newly uploaded document addresses an existing open workspace gap."""
    ref = (gap.referenced_item or "").strip().lower()
    if not ref:
        return None

    # Check if a referenced PDF filename is now uploaded
    if ref.endswith(".pdf"):
        for d in active_docs:
            if d.original_filename.lower() == ref and d.id != gap.source_document_id:
                return d

    # Check if another document's extracted text or filename explicitly provides the awaited item
    ref_tokens = [t for t in re.findall(r"[a-z0-9_-]{3,}", ref) if t not in {"missing", "awaited", "pending", "unavailable", "enclosed", "attached", "not", "report", "annexure"}]
    if not ref_tokens:
        return None

    for d in active_docs:
        if d.id == gap.source_document_id:
            continue
        fname_lower = d.original_filename.lower()
        if all(tok in fname_lower for tok in ref_tokens[:2]):
            return d

    for p in active_pages:
        if p.document_id == gap.source_document_id:
            continue
        txt_lower = (p.extracted_text or "").lower()
        if all(tok in txt_lower for tok in ref_tokens) and not any(
            neg in txt_lower for neg in ("not enclosed", "awaited", "missing", "not uploaded", "unavailable")
        ):
            for d in active_docs:
                if d.id == p.document_id:
                    return d
    return None


def sync_blind_spot_gaps(db: Session, case_id: str) -> Dict[str, List[Dict[str, Any]]]:
    """Proactively detect gaps, persist them, and mark resolved gaps when new documents address them."""
    docs = (
        db.query(Document)
        .filter(Document.case_id == case_id, Document.is_deleted.is_(False))
        .all()
    )
    active_doc_ids = {d.id for d in docs}
    uploaded_names: Set[str] = {d.original_filename.lower() for d in docs}
    doc_name_map = {d.id: d.original_filename for d in docs}

    pages = (
        db.query(DocumentPage)
        .filter(DocumentPage.case_id == case_id, DocumentPage.document_id.in_(active_doc_ids))
        .all()
        if active_doc_ids
        else []
    )

    candidate_gaps: List[Dict[str, Any]] = []
    for page in pages:
        fname = doc_name_map.get(page.document_id, "unknown")
        if page.extraction_status in {"failed", "empty"}:
            candidate_gaps.append(
                {
                    "gap_type": "unreadable_page",
                    "referenced_item": f"{fname}#p{page.page_number}",
                    "description": f"Page {page.page_number} of '{fname}' yielded no readable text ({page.extraction_status}).",
                    "source_document_id": page.document_id,
                    "source_page_number": page.page_number,
                    "supporting_references": [{"document_id": page.document_id, "filename": fname, "page_number": page.page_number}],
                    "reason_for_detection": page.error_message or "Page extraction returned empty/failed status.",
                    "suggested_review_action": f"Re-scan or supply clearer image/OCR language pack for '{fname}' page {page.page_number}.",
                }
            )
        text = page.extracted_text or ""
        for match in _REFERENCED_DOC_PATTERN.finditer(text):
            ref_str = match.group(0).strip()
            candidate_gaps.append(
                {
                    "gap_type": "unavailable_referenced_record",
                    "referenced_item": ref_str[:250],
                    "description": f"Document '{fname}' (page {page.page_number}) references '{ref_str}', which is not currently available in the workspace.",
                    "source_document_id": page.document_id,
                    "source_page_number": page.page_number,
                    "supporting_references": [{"document_id": page.document_id, "filename": fname, "page_number": page.page_number}],
                    "reason_for_detection": "Text references an awaited, pending, or unattached record.",
                    "suggested_review_action": f"Check whether '{ref_str}' is available to upload into this workspace.",
                }
            )
        for match in _EXPLICIT_MISSING_DOC_FILENAME.finditer(text):
            ref_file = match.group(1)
            if ref_file.lower() not in uploaded_names:
                candidate_gaps.append(
                    {
                        "gap_type": "referenced_document_not_uploaded",
                        "referenced_item": ref_file,
                        "description": f"Referenced document '{ref_file}' (cited in '{fname}', page {page.page_number}) has not been uploaded to this workspace.",
                        "source_document_id": page.document_id,
                        "source_page_number": page.page_number,
                        "supporting_references": [{"document_id": page.document_id, "filename": fname, "page_number": page.page_number}],
                        "reason_for_detection": "Explicit PDF filename referenced as missing or pending.",
                        "suggested_review_action": f"Upload '{ref_file}' if legally obtained and verified.",
                    }
                )

    evidence_items = (
        db.query(EvidenceItem)
        .filter(EvidenceItem.case_id == case_id, EvidenceItem.document_id.in_(active_doc_ids))
        .all()
        if active_doc_ids
        else []
    )
    for ev in evidence_items:
        if not ev.is_complete:
            fname = doc_name_map.get(ev.document_id, "unknown")
            candidate_gaps.append(
                {
                    "gap_type": "incomplete_evidence_description",
                    "gap_category": "potential_gap",
                    "visibility": ev.visibility,
                    "referenced_item": ev.title[:250],
                    "description": f"Evidence item '{ev.title}' in '{fname}' (page {ev.page_number}) is marked incomplete.",
                    "source_document_id": ev.document_id,
                    "source_page_number": ev.page_number,
                    "supporting_references": [{"document_id": ev.document_id, "filename": fname, "page_number": ev.page_number}],
                    "reason_for_detection": ev.completeness_note or "Passage indicates pending or incomplete details.",
                    "suggested_review_action": f"Review '{fname}' page {ev.page_number} and check for follow-up reports.",
                }
            )

    timeline_events = (
        db.query(TimelineEvent)
        .filter(TimelineEvent.case_id == case_id, TimelineEvent.document_id.in_(active_doc_ids))
        .all()
        if active_doc_ids
        else []
    )
    for tev in timeline_events:
        if tev.date_precision == "undocumented":
            fname = doc_name_map.get(tev.document_id, "unknown")
            candidate_gaps.append(
                {
                    "gap_type": "incomplete_chronology",
                    "gap_category": "potential_gap",
                    "visibility": tev.visibility,
                    "referenced_item": f"undated_{tev.id[:8]}",
                    "description": f"Timeline event '{tev.event_type}' in '{fname}' (page {tev.page_number}) lacks an established date.",
                    "source_document_id": tev.document_id,
                    "source_page_number": tev.page_number,
                    "supporting_references": [{"document_id": tev.document_id, "filename": fname, "page_number": tev.page_number}],
                    "reason_for_detection": "Documented event description has no exact or partial date.",
                    "suggested_review_action": "Verify whether another record supplies the date for this event (hypothesis requiring clarification).",
                }
            )

    existing_records = (
        db.query(MissingInformationRecord)
        .filter(MissingInformationRecord.case_id == case_id)
        .all()
    )
    existing_by_key = {
        (r.gap_type, r.referenced_item or "", r.source_document_id or "", r.source_page_number or 0): r
        for r in existing_records
    }

    now = datetime.now(timezone.utc)
    doc_vis_map = {d.id: d.visibility for d in docs}
    for cand in candidate_gaps:
        cand.setdefault("gap_category", "documented_gap")
        if cand.get("source_document_id") and "visibility" not in cand:
            cand["visibility"] = doc_vis_map.get(cand["source_document_id"], "investigator_only")
        key = (
            cand["gap_type"],
            cand["referenced_item"] or "",
            cand["source_document_id"] or "",
            cand["source_page_number"] or 0,
        )
        if key not in existing_by_key:
            rec = MissingInformationRecord(
                case_id=case_id,
                gap_type=cand["gap_type"],
                gap_category=cand.get("gap_category", "documented_gap"),
                visibility=cand.get("visibility", "investigator_only"),
                description=cand["description"],
                referenced_item=cand["referenced_item"],
                source_document_id=cand["source_document_id"],
                source_page_number=cand["source_page_number"],
                supporting_references=cand["supporting_references"],
                reason_for_detection=cand["reason_for_detection"],
                suggested_review_action=cand["suggested_review_action"],
                suggested_question=cand["suggested_review_action"],
                review_status="OPEN",
                status="OPEN",
                created_at=now,
                updated_at=now,
            )
            db.add(rec)
            existing_by_key[key] = rec

    db.flush()

    # Reevaluate existing OPEN gaps against newly uploaded documents
    resolved_now: List[Dict[str, Any]] = []
    remaining_open: List[Dict[str, Any]] = []
    all_records = db.query(MissingInformationRecord).filter(MissingInformationRecord.case_id == case_id).all()
    for rec in all_records:
        if rec.status == "OPEN":
            resolver = _gap_addressed_by_documents(rec, docs, pages)
            if resolver is not None:
                rec.status = "RESOLVED"
                rec.review_status = "RESOLVED_BY_UPLOAD"
                rec.resolved_by_document_id = resolver.id
                rec.updated_at = now
                resolved_now.append(
                    {
                        "gap_id": rec.id,
                        "description": rec.description,
                        "resolved_by_document_id": resolver.id,
                        "resolved_by_filename": resolver.original_filename,
                    }
                )
            else:
                remaining_open.append(
                    {
                        "gap_id": rec.id,
                        "gap_type": rec.gap_type,
                        "description": rec.description,
                        "review_status": rec.review_status,
                    }
                )

    db.commit()
    return {"resolved": resolved_now, "remaining": remaining_open}


def analyze_missing_information(db: Session, case_id: str, user: Optional[User] = None) -> MissingInformationResponse:
    sync_blind_spot_gaps(db, case_id)

    docs = (
        db.query(Document)
        .filter(Document.case_id == case_id, Document.is_deleted.is_(False))
        .all()
    )
    if user is not None:
        docs = filter_records_by_visibility(db, case_id=case_id, user=user, records=docs, owner_attr="uploaded_by")
    active_doc_ids = {d.id for d in docs}
    doc_name_map = {d.id: d.original_filename for d in docs}

    pages = (
        db.query(DocumentPage)
        .filter(DocumentPage.case_id == case_id, DocumentPage.document_id.in_(active_doc_ids))
        .all()
        if active_doc_ids
        else []
    )
    referenced_unavailable: List[Dict[str, Any]] = []
    failed_or_empty_pages: List[Dict[str, Any]] = []

    for page in pages:
        fname = doc_name_map.get(page.document_id, "unknown")
        if page.extraction_status in {"failed", "empty"}:
            failed_or_empty_pages.append(
                {
                    "document_id": page.document_id,
                    "filename": fname,
                    "page_number": page.page_number,
                    "status": page.extraction_status,
                    "reason": page.error_message or "No text extracted.",
                }
            )
        text = page.extracted_text or ""
        for match in _REFERENCED_DOC_PATTERN.finditer(text):
            referenced_unavailable.append(
                {
                    "reference": match.group(0).strip(),
                    "document_id": page.document_id,
                    "filename": fname,
                    "page_number": page.page_number,
                }
            )
        for match in _EXPLICIT_MISSING_DOC_FILENAME.finditer(text):
            ref_file = match.group(1)
            if ref_file.lower() not in {d.original_filename.lower() for d in docs}:
                referenced_unavailable.append(
                    {
                        "reference": f"Referenced document '{ref_file}' is not uploaded",
                        "document_id": page.document_id,
                        "filename": fname,
                        "page_number": page.page_number,
                    }
                )

    evidence_items = (
        db.query(EvidenceItem)
        .filter(EvidenceItem.case_id == case_id, EvidenceItem.document_id.in_(active_doc_ids))
        .all()
        if active_doc_ids
        else []
    )
    incomplete_evidence: List[Dict[str, Any]] = []
    missing_source_refs: List[Dict[str, Any]] = []

    for ev in evidence_items:
        if not ev.is_complete:
            incomplete_evidence.append(
                {
                    "evidence_id": ev.id,
                    "title": ev.title,
                    "category": ev.category,
                    "document_id": ev.document_id,
                    "filename": doc_name_map.get(ev.document_id, "unknown"),
                    "page_number": ev.page_number,
                    "note": ev.completeness_note,
                }
            )
        if not ev.source_passage or ev.page_number <= 0:
            missing_source_refs.append(
                {
                    "evidence_id": ev.id,
                    "title": ev.title,
                    "reason": "Missing exact source passage or page number.",
                }
            )

    unverified_conns = (
        db.query(EvidenceConnection)
        .filter(
            EvidenceConnection.case_id == case_id,
            EvidenceConnection.verification_status == VerificationStatus.PENDING_REVIEW.value,
            EvidenceConnection.relationship_type != "DOCUMENTED_BY",
        )
        .all()
    )
    unverified_relationships = [
        {
            "connection_id": c.id,
            "relationship_type": c.relationship_type,
            "description": c.description,
            "classification": c.classification,
            "supporting_document_id": c.supporting_document_id,
            "supporting_page_number": c.supporting_page_number,
        }
        for c in unverified_conns
    ]

    gap_rows = (
        db.query(MissingInformationRecord)
        .filter(MissingInformationRecord.case_id == case_id, MissingInformationRecord.status == "OPEN")
        .order_by(MissingInformationRecord.created_at.asc())
        .all()
    )
    if user is not None:
        gap_rows = filter_records_by_visibility(db, case_id=case_id, user=user, records=gap_rows)
    gaps = [
        GapItemSchema(
            gap_id=r.id,
            gap_type=r.gap_type,
            gap_category=r.gap_category or "documented_gap",
            description=r.description,
            supporting_references=r.supporting_references or [],
            reason_for_detection=r.reason_for_detection,
            suggested_review_action=r.suggested_review_action,
            review_status=r.review_status,
            visibility=r.visibility or "investigator_only",
            updated_at=r.updated_at,
        )
        for r in gap_rows
    ]

    unanswered_questions: List[str] = []
    suggested_review_questions: List[str] = []
    if not docs:
        unanswered_questions.append("No investigation documents have been uploaded to this workspace yet.")
        suggested_review_questions.append("Which publicly available or authorized documents should be uploaded first?")
    if referenced_unavailable:
        unanswered_questions.append(
            f"{len(referenced_unavailable)} referenced record(s) or annexure(s) are not present in the uploaded workspace dataset."
        )
        suggested_review_questions.append(
            f"Is the referenced item ('{referenced_unavailable[0]['reference']}') available to upload into the workspace?"
        )
    if incomplete_evidence:
        unanswered_questions.append(
            f"{len(incomplete_evidence)} documented evidence item(s) have pending, missing, or incomplete details in the uploaded records."
        )
        suggested_review_questions.append("Are follow-up laboratory or supplementary memos available for pending items?")
    if failed_or_empty_pages:
        unanswered_questions.append(
            f"{len(failed_or_empty_pages)} document page(s) could not be read or yielded no text."
        )
        suggested_review_questions.append("Can clearer scans or OCR language packs be supplied for unreadable pages?")

    return MissingInformationResponse(
        case_id=case_id,
        gaps=gaps,
        referenced_unavailable_documents=referenced_unavailable,
        incomplete_evidence_items=incomplete_evidence,
        unverified_relationships=unverified_relationships,
        missing_source_references=missing_source_refs,
        unanswered_questions=unanswered_questions,
        suggested_review_questions=suggested_review_questions,
        failed_or_empty_pages=failed_or_empty_pages,
    )


def analyze_contradictions(db: Session, case_id: str, user: Optional[User] = None) -> ContradictionsResponse:
    docs = (
        db.query(Document)
        .filter(Document.case_id == case_id, Document.is_deleted.is_(False))
        .all()
    )
    if user is not None:
        docs = filter_records_by_visibility(db, case_id=case_id, user=user, records=docs, owner_attr="uploaded_by")
    active_doc_ids = {d.id for d in docs}
    doc_name_map = {d.id: d.original_filename for d in docs}

    timeline_events = (
        db.query(TimelineEvent)
        .filter(TimelineEvent.case_id == case_id, TimelineEvent.document_id.in_(active_doc_ids))
        .all()
        if active_doc_ids
        else []
    )
    conflicting_dates: List[Dict[str, Any]] = []
    for ev in timeline_events:
        if ev.has_date_discrepancy:
            conflicting_dates.append(
                {
                    "event_id": ev.id,
                    "event_type": ev.event_type,
                    "event_date_raw": ev.event_date_raw,
                    "event_date_normalized": ev.event_date_normalized,
                    "document_id": ev.document_id,
                    "filename": doc_name_map.get(ev.document_id, "unknown"),
                    "page_number": ev.page_number,
                    "classification": "potential_inconsistency",
                    "review_status": "requires_human_review",
                    "note": ev.discrepancy_note,
                }
            )

    potential_conns = (
        db.query(EvidenceConnection)
        .filter(
            EvidenceConnection.case_id == case_id,
            EvidenceConnection.classification == ConnectionClassification.POTENTIAL_CONTRADICTION.value,
            EvidenceConnection.verification_status != VerificationStatus.REJECTED.value,
        )
        .all()
    )
    potential_contradictions = [
        {
            "connection_id": c.id,
            "description": c.description,
            "classification": "potential_inconsistency",
            "review_status": "requires_human_review" if c.verification_status == "PENDING_REVIEW" else c.verification_status.lower(),
            "supporting_document_id": c.supporting_document_id,
            "filename": doc_name_map.get(c.supporting_document_id, "unknown"),
            "supporting_page_number": c.supporting_page_number,
            "supporting_passage": c.supporting_passage,
            "verification_status": c.verification_status,
        }
        for c in potential_conns
    ]

    witness_items = (
        db.query(EvidenceItem)
        .filter(
            EvidenceItem.case_id == case_id,
            EvidenceItem.category == "witness_statement",
            EvidenceItem.document_id.in_(active_doc_ids),
        )
        .all()
        if active_doc_ids
        else []
    )
    perspective_differences: List[Dict[str, Any]] = []
    if len(witness_items) >= 2:
        contradicted_ids = {
            c.source_evidence_id for c in potential_conns if c.source_evidence_id
        } | {
            c.target_evidence_id for c in potential_conns if c.target_evidence_id
        }
        non_conflicting = [w for w in witness_items if w.id not in contradicted_ids]
        if len(non_conflicting) >= 2:
            perspective_differences.append(
                {
                    "classification": "different_perspectives",
                    "note": (
                        f"{len(non_conflicting)} separate witness account(s) describe distinct observations "
                        "without a direct textual conflict detected."
                    ),
                    "statements": [
                        {
                            "evidence_id": w.id,
                            "title": w.title,
                            "document_id": w.document_id,
                            "filename": doc_name_map.get(w.document_id, "unknown"),
                            "page_number": w.page_number,
                        }
                        for w in non_conflicting
                    ],
                }
            )

    return ContradictionsResponse(
        case_id=case_id,
        conflicting_dates=conflicting_dates,
        potential_statement_contradictions=potential_contradictions,
        perspective_differences=perspective_differences,
    )
