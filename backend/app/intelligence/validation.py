"""Engine 5: JaneTruthGate — deterministic & claim-level evidence verification."""

from __future__ import annotations

import re
import uuid
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy.orm import Session

from app.database.models import Document, DocumentPage, InvestigatorSubmission
from app.database.schemas import (
    AnswerClaimSchema,
    Citation,
    ClaimVerificationStatus,
    GroundingReport,
)
from app.intelligence.grounding import (
    INSUFFICIENT_EVIDENCE_MESSAGE,
    evaluate_grounding,
)
from app.services.citation_service import CITATION_PATTERN


_ATTRIBUTION_WORDS = (
    "alleged", "allegation", "witness", "deposed", "testified",
    "stated", "claimed", "unverified", "purported", "reportedly", "court",
)


def _quoted_spans_exist(sentence: str, source_texts: List[str]) -> bool:
    quotes = [q.strip() for q in re.findall(r'"([^"]{12,})"', sentence or "")]
    if not quotes:
        return True
    normalized_sources = [" ".join(s.lower().split()) for s in source_texts]
    for q in quotes:
        norm_q = " ".join(q.lower().split())
        if not any(norm_q in src for src in normalized_sources):
            return False
    return True


def _source_requires_attribution(source_texts: List[str]) -> bool:
    joined = " ".join(source_texts).lower()
    return any(w in joined for w in ("alleged", "allegation", "witness", "deposed", "testified", "unverified", "purported"))


def _claim_preserves_attribution(sentence: str) -> bool:
    lower = (sentence or "").lower()
    return any(w in lower for w in _ATTRIBUTION_WORDS)


def _classify_claim(sentence: str) -> Tuple[str, str]:
    lower = (sentence or "").lower()
    if any(k in lower for k in ("court", "judgment", "bench", "magistrate", "order")):
        return "judicial_finding", ClaimVerificationStatus.SUPPORTED_BY_RECORD.value
    if any(k in lower for k in ("witness", "deposed", "testified", "stated", "alleged", "complainant")):
        return "attributed_statement", ClaimVerificationStatus.ATTRIBUTED_STATEMENT.value
    if any(k in lower for k in ("conflict", "inconsisten", "discrepanc", "contradict")):
        return "conflicting_records", ClaimVerificationStatus.CONFLICTING_RECORDS.value
    return "documented_fact", ClaimVerificationStatus.SUPPORTED_BY_RECORD.value


def _verify_stored_sources(
    db: Optional[Session],
    case_id: Optional[str],
    retrieved_chunks: List[Dict[str, Any]],
    include_other_cases: bool = False,
) -> Set[Tuple[str, int]]:
    """Verify source existence, case ownership, document version, and valid page number in SQL."""
    if db is None or not case_id:
        return {
            (str(c.get("original_filename", "")).strip(), int(c.get("page_number", 1)))
            for c in retrieved_chunks
        }

    doc_ids = {str(c.get("document_id", "")) for c in retrieved_chunks if c.get("document_id") and not str(c.get("document_id", "")).startswith("sub:")}
    sub_ids = {str(c.get("submission_id", "")) for c in retrieved_chunks if c.get("submission_id")}
    if not doc_ids and not sub_ids:
        return set()

    valid_docs = {}
    valid_pages = {}
    if doc_ids:
        doc_query = db.query(Document).filter(Document.id.in_(doc_ids), Document.is_deleted.is_(False))
        if not include_other_cases:
            doc_query = doc_query.filter(Document.case_id == case_id)
        valid_docs = {d.id: d for d in doc_query.all()}
        valid_pages = {
            (p.document_id, p.page_number): p
            for p in db.query(DocumentPage).filter(DocumentPage.document_id.in_(valid_docs.keys())).all()
        } if valid_docs else {}

    valid_subs = set()
    if sub_ids:
        sub_query = db.query(InvestigatorSubmission.id).filter(InvestigatorSubmission.id.in_(sub_ids))
        if not include_other_cases:
            sub_query = sub_query.filter(InvestigatorSubmission.case_id == case_id)
        valid_subs = {r[0] for r in sub_query.all()}

    verified_refs: Set[Tuple[str, int]] = set()
    for chunk in retrieved_chunks:
        sid = str(chunk.get("submission_id", ""))
        if sid and sid in valid_subs and chunk.get("extraction_method") == "investigator_submission":
            verified_refs.add((str(chunk.get("original_filename", "")).strip(), int(chunk.get("page_number", 1))))
            continue
        did = str(chunk.get("document_id", ""))
        pnum = int(chunk.get("page_number", 1))
        doc = valid_docs.get(did)
        if doc is None:
            continue
        expected_ver = int(chunk.get("document_version", doc.current_version))
        if expected_ver != doc.current_version:
            continue
        page_row = valid_pages.get((did, pnum))
        if page_row is None or not page_row.extracted_text:
            continue
        verified_refs.add((doc.original_filename, pnum))
    return verified_refs


def validate_and_sanitize_claims(
    raw_answer: str,
    retrieved_chunks: List[Dict[str, Any]],
    citations: List[Citation] | None = None,
    strip_unverified: bool = True,
    db: Optional[Session] = None,
    case_id: Optional[str] = None,
    include_other_cases: bool = False,
) -> Tuple[str, GroundingReport, List[AnswerClaimSchema], str]:
    """JaneTruthGate: Verify every factual claim against retrieved passages and stored records."""
    if not retrieved_chunks or not (raw_answer or "").strip():
        return (
            INSUFFICIENT_EVIDENCE_MESSAGE,
            GroundingReport(
                supported_claims=0,
                total_claims=0,
                grounding_score=1.0,
                unverified_claims=[],
                insufficient_evidence=True,
            ),
            [],
            ClaimVerificationStatus.INSUFFICIENT_INFORMATION.value.lower(),
        )

    if raw_answer.strip() == INSUFFICIENT_EVIDENCE_MESSAGE:
        return (
            INSUFFICIENT_EVIDENCE_MESSAGE,
            GroundingReport(
                supported_claims=0,
                total_claims=0,
                grounding_score=1.0,
                unverified_claims=[],
                insufficient_evidence=True,
            ),
            [],
            ClaimVerificationStatus.INSUFFICIENT_INFORMATION.value.lower(),
        )

    verified_refs = _verify_stored_sources(db, case_id, retrieved_chunks, include_other_cases=include_other_cases)
    verified_chunks = [
        c for c in retrieved_chunks
        if (str(c.get("original_filename", "")).strip(), int(c.get("page_number", 1))) in verified_refs
    ]
    if not verified_chunks and db is None:
        verified_chunks = retrieved_chunks

    citation_lookup: Dict[Tuple[str, int], List[str]] = {}
    for cit in citations or []:
        citation_lookup.setdefault((cit.filename, cit.page_number), []).append(cit.source_id or cit.document_id)

    chunk_texts_by_ref: Dict[Tuple[str, int], List[str]] = {}
    for chunk in verified_chunks:
        key = (str(chunk.get("original_filename", "")).strip(), int(chunk.get("page_number", 1)))
        chunk_texts_by_ref.setdefault(key, []).append(str(chunk.get("text", "")))

    evaluation = evaluate_grounding(raw_answer, verified_chunks)
    prohibited_set = set(evaluation.prohibited_conclusions)
    kept_sentences: List[str] = []
    claims: List[AnswerClaimSchema] = []
    rejected_or_unverified: List[str] = list(evaluation.unverified_claims)

    for idx, check in enumerate(evaluation.claim_checks, start=1):
        if check.sentence in prohibited_set:
            rejected_or_unverified.append(check.sentence)
            continue
        if check.supported:
            ref_texts: List[str] = []
            for fname, pnum in check.cited_refs:
                ref_texts.extend(chunk_texts_by_ref.get((fname, pnum), []))

            # Deterministic check: any quoted passage in the claim must exist verbatim in stored text
            if ref_texts and not _quoted_spans_exist(check.sentence, ref_texts):
                rejected_or_unverified.append(check.sentence)
                continue

            final_sentence = check.sentence
            cls_name, ver_status = _classify_claim(final_sentence)
            # Preserve attribution/uncertainty if source is an allegation/witness statement
            if ref_texts and _source_requires_attribution(ref_texts) and not _claim_preserves_attribution(final_sentence):
                cls_name = "attributed_statement"
                ver_status = ClaimVerificationStatus.ATTRIBUTED_STATEMENT.value
                final_sentence = f"According to the cited record (attributed statement/allegation): {final_sentence}"

            kept_sentences.append(final_sentence)
            source_ids: List[str] = []
            for fname, pnum in check.cited_refs:
                source_ids.extend(citation_lookup.get((fname, pnum), []))
            if not source_ids:
                source_ids = [f"{fname}#p{pnum}" for fname, pnum in check.cited_refs]
            claims.append(
                AnswerClaimSchema(
                    claim_id=f"claim_{idx:03d}_{uuid.uuid4().hex[:6]}",
                    text=CITATION_PATTERN.sub("", final_sentence).strip(),
                    classification=cls_name,
                    verification_status=ver_status,
                    source_ids=list(dict.fromkeys(source_ids)),
                )
            )
        elif not strip_unverified:
            kept_sentences.append(f"[UNVERIFIED] {check.sentence}")

    if not kept_sentences:
        return (
            INSUFFICIENT_EVIDENCE_MESSAGE,
            GroundingReport(
                supported_claims=0,
                total_claims=evaluation.total_claims,
                grounding_score=0.0,
                unverified_claims=rejected_or_unverified,
                insufficient_evidence=True,
            ),
            [],
            ClaimVerificationStatus.INSUFFICIENT_INFORMATION.value.lower(),
        )

    sanitized = "\n".join(kept_sentences)
    final_eval = evaluate_grounding(sanitized, verified_chunks)
    overall_status = (
        ClaimVerificationStatus.SUPPORTED_BY_RECORD.value.lower()
        if not rejected_or_unverified
        else ClaimVerificationStatus.PARTIALLY_SUPPORTED.value.lower()
    )
    return (
        sanitized,
        GroundingReport(
            supported_claims=final_eval.supported_claims,
            total_claims=final_eval.total_claims,
            grounding_score=final_eval.grounding_score,
            unverified_claims=rejected_or_unverified,
            insufficient_evidence=False,
        ),
        claims,
        overall_status,
    )


def validate_and_sanitize_answer(
    raw_answer: str,
    retrieved_chunks: List[Dict[str, Any]],
    strip_unverified: bool = True,
) -> Tuple[str, GroundingReport]:
    """Backward-compatible wrapper returning (sanitized_answer, grounding_report)."""
    sanitized, report, _claims, _status = validate_and_sanitize_claims(
        raw_answer, retrieved_chunks, citations=None, strip_unverified=strip_unverified
    )
    return sanitized, report
