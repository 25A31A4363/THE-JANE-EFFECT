"""Structured entity extraction (People, Locations, Dates) with epistemic status and ambiguity preservation."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from app.database.schemas import EpistemicStatus
from app.services.citation_service import split_sentences_safe

_DATE_PATTERNS = [
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
    re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b"),
    re.compile(
        r"\b\d{1,2}(?:st|nd|rd|th)?\s+"
        r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
        r"(?:,\s*\d{4}|\s+\d{4})\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December)"
        r"\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December)"
        r"\s+\d{4}\b",
        re.IGNORECASE,
    ),
]

_NAME_CAPTURE = r"((?:[A-Z]\.\s*)*[A-Z][A-Za-z]+(?:\s+(?:[A-Z]\.\s*)*[A-Z][A-Za-z]+){0,3})"

_PERSON_ROLE_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("victim", re.compile(rf"\b(?i:victim|deceased)\s+(?:(?i:named|identified\s+as)\s+)?{_NAME_CAPTURE}")),
    ("accused", re.compile(rf"\b(?i:accused|suspect|arrested\s+person)\s+(?:(?i:named)\s+)?{_NAME_CAPTURE}")),
    ("witness", re.compile(rf"\b(?i:witness|PW-\d+|complainant|informant)\s+{_NAME_CAPTURE}")),
    ("investigating_officer", re.compile(rf"\b(?i:Investigating\s+Officer|IO|Inspector|SI|DSP|SP)\s+{_NAME_CAPTURE}")),
    ("medical_professional", re.compile(rf"\b(?i:Dr\.|Doctor)\s+{_NAME_CAPTURE}")),
    ("forensic_expert", re.compile(rf"\b(?i:Forensic\s+Expert|Chemical\s+Examiner|Serologist|DNA\s+Analyst)\s+{_NAME_CAPTURE}")),
]

_NAMED_HONORIFIC_PATTERN = re.compile(
    rf"\b((?:Dr\.|Mr\.|Ms\.|Mrs\.|Shri|Smt\.|Justice|Inspector)\s+(?:[A-Z]\.\s*)*[A-Z][a-z]+(?:\s+[A-Z][a-z]+){{0,2}})\b"
)

_LOCATION_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("hospital", re.compile(r"\b([A-Z][A-Za-z0-9.\s&-]{2,60}?(?:Medical College|Hospital|Clinic|Morgue|Mortuary))\b")),
    ("laboratory", re.compile(r"\b([A-Z][A-Za-z0-9.\s&-]{2,60}?(?:Forensic Science Laboratory|CFSL|FSL|Laboratory|Lab))\b")),
    ("police_station", re.compile(r"\b([A-Z][A-Za-z0-9.\s&-]{2,50}?(?:Police Station|Thana|PS))\b")),
    ("court", re.compile(r"\b((?:High Court|Supreme Court|Sessions Court|District Court|Magistrate Court)(?:\s+of\s+[A-Z][A-Za-z\s]+)?)\b")),
]

_ORGANIZATION_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("law_enforcement", re.compile(r"\b(Central Bureau of Investigation|CBI|Special Investigation Team|SIT|Kolkata Police|West Bengal Police|[A-Z][A-Za-z\s]{2,40}Police Station)\b")),
    ("forensic_institution", re.compile(r"\b(Central Forensic Science Laboratory|CFSL|State Forensic Science Laboratory|FSL)\b")),
    ("medical_institution", re.compile(r"\b([A-Z][A-Za-z0-9.\s&-]{2,60}?(?:Medical College|Hospital))\b")),
    ("judicial_body", re.compile(r"\b((?:High Court|Supreme Court|Sessions Court|District Court|Magistrate Court)(?:\s+of\s+[A-Z][A-Za-z\s]+)?)\b")),
]

_LOCATION_PATTERNS_EXTRA: List[Tuple[str, re.Pattern[str]]] = [
    ("hospital", re.compile(r"\b([A-Z][A-Za-z0-9.\s&-]{2,60}?(?:Medical College|Hospital|Clinic|Morgue|Mortuary))\b")),
    ("laboratory", re.compile(r"\b([A-Z][A-Za-z0-9.\s&-]{2,60}?(?:Forensic Science Laboratory|CFSL|FSL|Laboratory|Lab))\b")),
    ("police_station", re.compile(r"\b([A-Z][A-Za-z0-9.\s&-]{2,50}?(?:Police Station|Thana|PS))\b")),
    ("court", re.compile(r"\b((?:High Court|Supreme Court|Sessions Court|District Court|Magistrate Court)(?:\s+of\s+[A-Z][A-Za-z\s]+)?)\b")),
    (
        "evidence_recovery_location",
        re.compile(
            r"\b(?:recovered|seized|collected|found)\s+(?:from|at|near)\s+(?:the\s+)?([A-Za-z0-9][A-Za-z0-9\s,'-]{3,70}?)(?=[.;\n]|$|\s+(?:on|at|by|during|in\s+presence))",
            re.IGNORECASE,
        ),
    ),
    (
        "incident_location",
        re.compile(
            r"\b(?:incident\s+(?:occurred|took\s+place)|crime\s+scene)\s+(?:at|in|inside)\s+(?:the\s+)?([A-Za-z0-9][A-Za-z0-9\s,'-]{3,70}?)(?=[.;\n]|$|\s+(?:on|at|during))",
            re.IGNORECASE,
        ),
    ),
]


@dataclass
class ExtractedEntityRecord:
    category: str  # PERSON | LOCATION | DATE
    subcategory: str
    name: str
    epistemic_status: str
    is_ambiguous: bool
    ambiguity_note: Optional[str]
    source_passage: str
    page_number: int
    attributes: Dict[str, Any] = field(default_factory=dict)


def classify_epistemic_status(text: str) -> str:
    lower = (text or "").lower()
    if any(k in lower for k in ("court held", "court observed", "court directed", "judgment", "judicial", "bench", "magistrate ordered")):
        return EpistemicStatus.JUDICIAL_FINDING.value
    if any(k in lower for k in ("post-mortem", "autopsy", "forensic", "fsl", "cfsl", "dna", "pathologist", "expert opined", "medical report")):
        return EpistemicStatus.EXPERT_OPINION.value
    if any(k in lower for k in ("seizure memo", "panchnama", "inquest", "investigating officer", "chargesheet", "investigation revealed")):
        return EpistemicStatus.INVESTIGATIVE_FINDING.value
    if any(k in lower for k in ("witness", "deposed", "testified", "stated that", "statement under", "pw-")):
        return EpistemicStatus.WITNESS_STATEMENT.value
    if any(k in lower for k in ("alleged", "allegation", "complainant claimed", "accused of", "purportedly")):
        return EpistemicStatus.ALLEGATION.value
    if any(k in lower for k in ("unverified", "unconfirmed", "rumour", "unclear")):
        return EpistemicStatus.UNVERIFIED_INFORMATION.value
    return EpistemicStatus.DIRECTLY_DOCUMENTED_FACT.value


def _clean_entity_name(raw: str) -> str:
    return re.sub(r"\s+", " ", raw.strip(" .,;:\"'()[]"))


def _check_name_ambiguity(name: str, all_names: List[str]) -> Tuple[bool, Optional[str]]:
    tokens = [t for t in re.split(r"\s+", name) if t and not t.endswith(".")]
    if len(tokens) <= 1:
        return True, "Single-token or partial name; do not merge with other individuals without confirmation."
    surname = tokens[-1].lower()
    for other in all_names:
        if other == name:
            continue
        other_tokens = [t for t in re.split(r"\s+", other) if t]
        if other_tokens and other_tokens[-1].lower() == surname:
            return (
                True,
                f"Shares surname '{tokens[-1]}' with '{other}'; kept separate to avoid false identity merging.",
            )
    return False, None


def extract_entities_from_page(text: str, page_number: int) -> List[ExtractedEntityRecord]:
    """Extract People, Locations, and Dates from a single page without merging ambiguous identities."""
    if not text or not text.strip():
        return []

    records: List[ExtractedEntityRecord] = []
    sentences = split_sentences_safe(text)

    raw_people: List[Tuple[str, str, str, str]] = []  # (subcat, name, epistemic, passage)
    seen_exact_page_keys = set()

    for sentence in sentences:
        epistemic = classify_epistemic_status(sentence)

        for subcat, pattern in _PERSON_ROLE_PATTERNS:
            for match in pattern.finditer(sentence):
                name = _clean_entity_name(match.group(1))
                if len(name) >= 3 and name.lower() not in {"unknown", "none", "not named"}:
                    key = ("PERSON", subcat, name, page_number)
                    if key not in seen_exact_page_keys:
                        seen_exact_page_keys.add(key)
                        raw_people.append((subcat, name, epistemic, sentence))

        for match in _NAMED_HONORIFIC_PATTERN.finditer(sentence):
            name = _clean_entity_name(match.group(1))
            if len(name) >= 4:
                subcat = "medical_professional" if name.startswith("Dr.") else "other_individual"
                if any(name in existing_name for _, existing_name, _, _ in raw_people):
                    continue
                key = ("PERSON", subcat, name, page_number)
                if key not in seen_exact_page_keys:
                    seen_exact_page_keys.add(key)
                    raw_people.append((subcat, name, epistemic, sentence))

        for subcat, pattern in _LOCATION_PATTERNS:
            for match in pattern.finditer(sentence):
                loc = _clean_entity_name(match.group(1))
                if len(loc) >= 4:
                    key = ("LOCATION", subcat, loc, page_number)
                    if key not in seen_exact_page_keys:
                        seen_exact_page_keys.add(key)
                        records.append(
                            ExtractedEntityRecord(
                                category="LOCATION",
                                subcategory=subcat,
                                name=loc,
                                epistemic_status=epistemic,
                                is_ambiguous=False,
                                ambiguity_note=None,
                                source_passage=sentence,
                                page_number=page_number,
                            )
                        )

        for subcat, pattern in _ORGANIZATION_PATTERNS:
            for match in pattern.finditer(sentence):
                org = _clean_entity_name(match.group(1))
                if len(org) >= 3:
                    key = ("ORGANIZATION", subcat, org, page_number)
                    if key not in seen_exact_page_keys:
                        seen_exact_page_keys.add(key)
                        records.append(
                            ExtractedEntityRecord(
                                category="ORGANIZATION",
                                subcategory=subcat,
                                name=org,
                                epistemic_status=epistemic,
                                is_ambiguous=False,
                                ambiguity_note=None,
                                source_passage=sentence,
                                page_number=page_number,
                            )
                        )

        for pattern in _DATE_PATTERNS:
            for match in pattern.finditer(sentence):
                date_str = _clean_entity_name(match.group(0))
                key = ("DATE", "documented_date", date_str, page_number)
                if key not in seen_exact_page_keys:
                    seen_exact_page_keys.add(key)
                    records.append(
                        ExtractedEntityRecord(
                            category="DATE",
                            subcategory="documented_date",
                            name=date_str,
                            epistemic_status=epistemic,
                            is_ambiguous=False,
                            ambiguity_note=None,
                            source_passage=sentence,
                            page_number=page_number,
                        )
                    )

    all_person_names = [name for _, name, _, _ in raw_people]
    for subcat, name, epistemic, passage in raw_people:
        ambiguous, note = _check_name_ambiguity(name, all_person_names)
        records.append(
            ExtractedEntityRecord(
                category="PERSON",
                subcategory=subcat,
                name=name,
                epistemic_status=epistemic,
                is_ambiguous=ambiguous,
                ambiguity_note=note,
                source_passage=passage,
                page_number=page_number,
            )
        )

    return records
