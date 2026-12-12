"""Rule-based, source-anchored evidence relationship rules.

Prohibits:
- Linking entities/evidence solely because they appear in the same document.
- Inferring guilt, motive, or criminal involvement from proximity or coincidence.
Every proposed relationship must reference an explicit textual link and passage,
and is marked for investigator review unless explicitly court/document verified.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Set

from app.database.models import EvidenceItem
from app.database.schemas import ConnectionClassification, VerificationStatus

_NEGATION_WORDS = {"not", "no", "never", "denied", "denies", "absent", "neither", "without"}
_FORENSIC_CATEGORIES = {"biological", "dna", "medical"}
_RECOVERY_CATEGORIES = {"physical", "biological", "dna", "digital", "cctv"}


@dataclass
class ProposedConnection:
    source_evidence_id: str
    target_evidence_id: str
    relationship_type: str
    description: str
    supporting_document_id: str
    supporting_page_number: int
    supporting_passage: str
    classification: ConnectionClassification
    verification_status: VerificationStatus = VerificationStatus.PENDING_REVIEW
    suggested_by_ai: bool = True


def _significant_terms(text: str) -> Set[str]:
    stop = {
        "the", "and", "for", "with", "from", "that", "this", "was", "were",
        "recovered", "found", "report", "evidence", "statement", "documented",
        "examination", "forensic", "sample", "exhibit", "room", "area",
    }
    return {
        tok
        for tok in re.findall(r"[A-Za-z0-9_-]{4,}", (text or "").lower())
        if tok not in stop
    }


def _classify_from_passage(passage: str, epistemic_status: str) -> ConnectionClassification:
    lower = (passage or "").lower()
    if epistemic_status == "judicial_finding" or any(k in lower for k in ("court held", "court observed", "judgment", "bench")):
        return ConnectionClassification.COURT_ESTABLISHED
    if epistemic_status == "witness_statement" or any(k in lower for k in ("witness stated", "deposed", "pw-", "testified")):
        return ConnectionClassification.WITNESS_REPORTED
    if epistemic_status in {"investigative_finding", "expert_opinion"} or any(
        k in lower for k in ("seizure memo", "investigating officer", "fsl", "cfsl", "autopsy", "post-mortem")
    ):
        return ConnectionClassification.INVESTIGATOR_REPORTED
    if epistemic_status == "directly_documented_fact":
        return ConnectionClassification.EXPLICITLY_DOCUMENTED
    return ConnectionClassification.UNVERIFIED


def _normalize_location(loc: Optional[str]) -> str:
    if not loc:
        return ""
    return re.sub(r"\s+", " ", loc.strip().lower())


def derive_evidence_connections(items: List[EvidenceItem]) -> List[ProposedConnection]:
    """Identify explicit textual connections between documented evidence items.

    Requires shared explicit exhibit/location/reference tokens in the passage itself,
    never merely co-occurrence within the same document.
    """
    proposals: List[ProposedConnection] = []
    seen_pairs: Set[tuple] = set()

    for i, src in enumerate(items):
        src_loc = _normalize_location(src.recovery_location)
        src_terms = _significant_terms(f"{src.title} {src.description}")

        for j, tgt in enumerate(items):
            if i == j:
                continue
            pair_key = (src.id, tgt.id)
            reverse_key = (tgt.id, src.id)
            if pair_key in seen_pairs:
                continue

            tgt_passage_lower = (tgt.source_passage or "").lower()
            tgt_loc = _normalize_location(tgt.recovery_location)
            tgt_terms = _significant_terms(f"{tgt.title} {tgt.description}")

            # Rule 1: Recovery location -> Forensic/medical examination referencing that location
            if (
                src.category in _RECOVERY_CATEGORIES
                and tgt.category in _FORENSIC_CATEGORIES
                and src_loc
                and (src_loc in tgt_passage_lower or (tgt_loc and src_loc == tgt_loc))
            ):
                seen_pairs.add(pair_key)
                proposals.append(
                    ProposedConnection(
                        source_evidence_id=src.id,
                        target_evidence_id=tgt.id,
                        relationship_type="RECOVERY_TO_FORENSIC_EXAMINATION",
                        description=(
                            f"Documented forensic/medical item '{tgt.title}' references "
                            f"location '{src.recovery_location}' associated with '{src.title}'."
                        ),
                        supporting_document_id=tgt.document_id,
                        supporting_page_number=tgt.page_number,
                        supporting_passage=tgt.source_passage,
                        classification=_classify_from_passage(tgt.source_passage, tgt.epistemic_status),
                    )
                )
                continue

            # Rule 2: Witness statement / documentary / judicial record explicitly citing an exhibit or recovery location
            if (
                (src.category in {"witness_statement", "documentary"} or src.epistemic_status == "judicial_finding")
                and tgt.category not in {"witness_statement"}
                and (
                    (tgt.recovery_location and _normalize_location(tgt.recovery_location) in (src.source_passage or "").lower())
                    or len(src_terms & tgt_terms) >= 2
                )
            ):
                # Require at least one explicit shared anchor term beyond generic words
                shared = src_terms & tgt_terms
                if tgt.recovery_location and _normalize_location(tgt.recovery_location) in (src.source_passage or "").lower():
                    anchor_desc = f"explicitly references location '{tgt.recovery_location}'"
                elif len(shared) >= 2:
                    anchor_desc = f"explicitly references shared documented terms ({', '.join(sorted(shared)[:3])})"
                else:
                    continue

                seen_pairs.add(pair_key)
                proposals.append(
                    ProposedConnection(
                        source_evidence_id=src.id,
                        target_evidence_id=tgt.id,
                        relationship_type="STATEMENT_REFERENCES_EVIDENCE",
                        description=f"'{src.title}' {anchor_desc} linked to '{tgt.title}'.",
                        supporting_document_id=src.document_id,
                        supporting_page_number=src.page_number,
                        supporting_passage=src.source_passage,
                        classification=_classify_from_passage(src.source_passage, src.epistemic_status),
                    )
                )
                continue

            # Rule 3: Potential contradiction between two statements/records with shared anchors and opposite polarity
            if i < j and reverse_key not in seen_pairs:
                shared = src_terms & tgt_terms
                if len(shared) >= 2:
                    src_words = set(re.findall(r"[a-z]+", (src.source_passage or "").lower()))
                    tgt_words = set(re.findall(r"[a-z]+", (tgt.source_passage or "").lower()))
                    src_neg = bool(src_words & _NEGATION_WORDS)
                    tgt_neg = bool(tgt_words & _NEGATION_WORDS)
                    # Also check conflicting HH:MM timestamps on same shared subject
                    src_times = set(re.findall(r"\b\d{1,2}:\d{2}\b", src.source_passage or ""))
                    tgt_times = set(re.findall(r"\b\d{1,2}:\d{2}\b", tgt.source_passage or ""))
                    has_time_conflict = bool(src_times and tgt_times and src_times != tgt_times)

                    if (src_neg != tgt_neg) or has_time_conflict:
                        seen_pairs.add(pair_key)
                        proposals.append(
                            ProposedConnection(
                                source_evidence_id=src.id,
                                target_evidence_id=tgt.id,
                                relationship_type="POTENTIAL_CONTRADICTION",
                                description=(
                                    f"Potential discrepancy between '{src.title}' and '{tgt.title}' "
                                    f"regarding shared terms ({', '.join(sorted(shared)[:3])}). Requires investigator review."
                                ),
                                supporting_document_id=tgt.document_id,
                                supporting_page_number=tgt.page_number,
                                supporting_passage=f"[A] {src.source_passage[:220]} || [B] {tgt.source_passage[:220]}",
                                classification=ConnectionClassification.POTENTIAL_CONTRADICTION,
                            )
                        )

    return proposals
