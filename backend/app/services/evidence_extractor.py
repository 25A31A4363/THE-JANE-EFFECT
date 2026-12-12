"""Structured evidence item extraction preserving source passages and completeness."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

from app.services.citation_service import split_sentences_safe
from app.services.entity_extractor import classify_epistemic_status

_EVIDENCE_RULES: List[Tuple[str, re.Pattern[str]]] = [
    ("dna", re.compile(r"\b(dna\s+(?:profile|report|sample|swab|analysis|match|test)|str\s+profiling|genetic\s+profile)\b", re.IGNORECASE)),
    ("biological", re.compile(r"\b(blood\s+stains?|biological\s+(?:sample|swab|evidence)|seminal|hair\s+strands?|nail\s+scrapings?|viscera|swabs?)\b", re.IGNORECASE)),
    ("medical", re.compile(r"\b(post-mortem|autopsy|inquest|injury\s+report|medical\s+examination|toxicology|cause\s+of\s+death|mlc)\b", re.IGNORECASE)),
    ("cctv", re.compile(r"\b(cctv|surveillance\s+footage|camera\s+footage|dvr|video\s+recording)\b", re.IGNORECASE)),
    ("communication", re.compile(r"\b(call\s+detail\s+records?|cdr|phone\s+records?|mobile\s+tower|whatsapp|sms|text\s+messages?)\b", re.IGNORECASE)),
    ("digital", re.compile(r"\b(digital\s+evidence|hard\s+drive|laptop|mobile\s+phone|sim\s+card|metadata|forensic\s+imaging)\b", re.IGNORECASE)),
    ("witness_statement", re.compile(r"\b(witness\s+statement|statement\s+of\s+(?:pw-\d+|witness)|deposed\s+that|testified\s+that|section\s+161|section\s+164)\b", re.IGNORECASE)),
    ("physical", re.compile(r"\b(seized|recovered|exhibit\s+[a-z0-9-]+|weapon|clothing|footwear|fingerprint|slippers?|bedsheet|spectacles)\b", re.IGNORECASE)),
    ("documentary", re.compile(r"\b(fir\b|seizure\s+memo|chargesheet|court\s+order|judgment|register|duty\s+roster|case\s+diary|panchnama)\b", re.IGNORECASE)),
]

_RECOVERY_LOC_PATTERN = re.compile(
    r"\b(?:recovered|seized|collected|found|obtained)\s+(?:from|at|inside|near)\s+(?:the\s+)?([A-Za-z0-9][A-Za-z0-9\s,'-]{3,70}?)(?=[.;,\n]|$|\s+(?:on|at|by|and\s+sent|for\s+forensic))",
    re.IGNORECASE,
)

_INCOMPLETE_MARKERS = re.compile(
    r"\b(awaited|pending|missing|not\s+available|not\s+enclosed|not\s+produced|corrupted|unreadable|damaged|incomplete|not\s+submitted)\b",
    re.IGNORECASE,
)


@dataclass
class ExtractedEvidenceRecord:
    category: str
    title: str
    description: str
    recovery_location: Optional[str]
    epistemic_status: str
    source_passage: str
    page_number: int
    is_complete: bool
    completeness_note: Optional[str]


def extract_evidence_from_page(text: str, page_number: int) -> List[ExtractedEvidenceRecord]:
    """Extract documented evidence items from a single page with exact passage attribution."""
    if not text or not text.strip():
        return []

    records: List[ExtractedEvidenceRecord] = []
    seen_titles = set()
    sentences = [s for s in split_sentences_safe(text) if len(s) >= 15]

    for sentence in sentences:
        matched_category: Optional[str] = None
        matched_keyword: str = ""
        for category, pattern in _EVIDENCE_RULES:
            m = pattern.search(sentence)
            if m:
                matched_category = category
                matched_keyword = m.group(1)
                break

        if not matched_category:
            continue

        loc_match = _RECOVERY_LOC_PATTERN.search(sentence)
        recovery_location = (
            re.sub(r"\s+", " ", loc_match.group(1).strip(" .,;:\"'"))
            if loc_match
            else None
        )

        incomplete_match = _INCOMPLETE_MARKERS.search(sentence)
        is_complete = incomplete_match is None
        completeness_note = (
            f"Document indicates '{incomplete_match.group(1)}' — requires follow-up."
            if incomplete_match
            else None
        )

        clean_kw = re.sub(r"\s+", " ", matched_keyword).strip().title()
        title = f"{matched_category.replace('_', ' ').title()}: {clean_kw} (p.{page_number})"
        dedup_key = (matched_category, sentence[:80].lower())
        if dedup_key in seen_titles:
            continue
        seen_titles.add(dedup_key)

        records.append(
            ExtractedEvidenceRecord(
                category=matched_category,
                title=title[:240],
                description=sentence,
                recovery_location=recovery_location,
                epistemic_status=classify_epistemic_status(sentence),
                source_passage=sentence,
                page_number=page_number,
                is_complete=is_complete,
                completeness_note=completeness_note,
            )
        )

    return records
