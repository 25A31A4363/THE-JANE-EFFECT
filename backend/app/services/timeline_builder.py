"""Chronological investigation timeline builder with strict date precision preservation."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from app.database.models import TimelineEvent
from app.services.citation_service import split_sentences_safe
from app.services.entity_extractor import classify_epistemic_status

_EVENT_TYPE_RULES: List[Tuple[str, re.Pattern[str]]] = [
    ("judicial_decision", re.compile(r"\b(court\s+(?:held|ordered|directed|observed|dismissed|granted)|judgment|verdict|bail\s+(?:granted|rejected))\b", re.IGNORECASE)),
    ("court_proceeding", re.compile(r"\b(hearing|court\s+proceeding|charge\s+framed|chargesheet\s+filed|produced\s+before\s+(?:the\s+)?magistrate|remand)\b", re.IGNORECASE)),
    ("arrest", re.compile(r"\b(arrested|taken\s+into\s+custody|apprehended|detained)\b", re.IGNORECASE)),
    ("forensic_examination", re.compile(r"\b(post-mortem|autopsy|forensic\s+examination|dna\s+(?:examination|profiling|analysis)|fsl\s+examined|cfsl)\b", re.IGNORECASE)),
    ("statement_recorded", re.compile(r"\b(statement\s+(?:was\s+)?recorded|deposed|testified|examined\s+under\s+section|witness\b.*\bstated)\b", re.IGNORECASE)),
    ("evidence_discovery", re.compile(r"\b(seized|seizure\s+memo|recovered|discovered|collected\s+from|inquest\s+conducted)\b", re.IGNORECASE)),
    ("incident_report", re.compile(r"\b(fir\s+(?:was\s+)?(?:registered|recorded|lodged)|incident\s+reported|found\s+dead|body\s+was\s+found|incident\s+occurred)\b", re.IGNORECASE)),
]

_ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_DMY_DATE = re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b")
_TEXT_DMY = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(January|February|March|April|May|June|July|August|September|October|November|December),?\s+(\d{4})\b",
    re.IGNORECASE,
)
_TEXT_MDY = re.compile(
    r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b",
    re.IGNORECASE,
)
_MONTH_YEAR = re.compile(
    r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{4})\b",
    re.IGNORECASE,
)
_YEAR_ONLY = re.compile(r"\b(?:in|year)\s+((?:19|20)\d{2})\b", re.IGNORECASE)

_MONTH_MAP = {
    "january": 1, "february": 2, "march": 3, "april": 4,
    "may": 5, "june": 6, "july": 7, "august": 8,
    "september": 9, "october": 10, "november": 11, "december": 12,
}


_TIME_PATTERN = re.compile(
    r"\b(?:[01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d)?\s*(?:AM|PM|am|pm|hrs|hours)?\b",
)


@dataclass
class ExtractedTimelineEvent:
    event_type: str
    event_category: str
    description: str
    event_date_raw: Optional[str]
    event_time_raw: Optional[str]
    event_date_normalized: Optional[str]
    date_precision: str  # exact_date | month_year | year_only | undocumented
    page_number: int
    epistemic_status: str
    related_people: List[str] = field(default_factory=list)
    related_evidence: List[str] = field(default_factory=list)


def _classify_event_category(event_type: str, sentence: str) -> str:
    lower = (sentence or "").lower()
    if any(k in lower for k in ("published", "publication date", "article dated")):
        return "document_publication_date"
    if any(k in lower for k in ("date of report", "report dated", "prepared on", "submitted on")):
        return "document_creation_date"
    if event_type in {"judicial_decision", "court_proceeding"}:
        return "judicial_proceeding_date"
    if event_type == "statement_recorded":
        return "statement_date"
    if event_type == "incident_report":
        return "incident_date"
    return "investigation_date"


def parse_documented_date(text: str) -> Tuple[Optional[str], Optional[str], str]:
    """Parse a date from text while strictly preserving documented precision (never inventing dates)."""
    m = _ISO_DATE.search(text)
    if m:
        try:
            dt = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            return m.group(0), dt.strftime("%Y-%m-%d"), "exact_date"
        except ValueError:
            pass

    m = _DMY_DATE.search(text)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            dt = datetime(y, mo, d)
            return m.group(0), dt.strftime("%Y-%m-%d"), "exact_date"
        except ValueError:
            pass

    m = _TEXT_DMY.search(text)
    if m:
        d, mo_name, y = int(m.group(1)), m.group(2).lower(), int(m.group(3))
        try:
            dt = datetime(y, _MONTH_MAP[mo_name], d)
            return m.group(0), dt.strftime("%Y-%m-%d"), "exact_date"
        except ValueError:
            pass

    m = _TEXT_MDY.search(text)
    if m:
        mo_name, d, y = m.group(1).lower(), int(m.group(2)), int(m.group(3))
        try:
            dt = datetime(y, _MONTH_MAP[mo_name], d)
            return m.group(0), dt.strftime("%Y-%m-%d"), "exact_date"
        except ValueError:
            pass

    m = _MONTH_YEAR.search(text)
    if m:
        mo_num = _MONTH_MAP[m.group(1).lower()]
        return m.group(0), f"{int(m.group(2)):04d}-{mo_num:02d}", "month_year"

    m = _YEAR_ONLY.search(text)
    if m:
        return m.group(1), m.group(1), "year_only"

    return None, None, "undocumented"


def extract_timeline_events_from_page(
    text: str,
    page_number: int,
    known_people: Optional[List[str]] = None,
    known_evidence: Optional[List[str]] = None,
) -> List[ExtractedTimelineEvent]:
    if not text or not text.strip():
        return []

    people_list = known_people or []
    evidence_list = known_evidence or []
    events: List[ExtractedTimelineEvent] = []
    sentences = [s for s in split_sentences_safe(text) if len(s) >= 15]

    for sentence in sentences:
        raw_date, norm_date, precision = parse_documented_date(sentence)
        time_match = _TIME_PATTERN.search(sentence)
        raw_time = time_match.group(0).strip() if time_match else None

        event_type: Optional[str] = None
        for etype, pattern in _EVENT_TYPE_RULES:
            if pattern.search(sentence):
                event_type = etype
                break
        if not event_type:
            if norm_date is not None or raw_time is not None:
                event_type = "documented_event"
            else:
                continue

        event_cat = _classify_event_category(event_type, sentence)
        related_p = [p for p in people_list if p.lower() in sentence.lower()][:10]
        related_e = [e for e in evidence_list if any(w in sentence.lower() for w in e.lower().split()[:2])][:10]

        events.append(
            ExtractedTimelineEvent(
                event_type=event_type,
                event_category=event_cat,
                description=sentence,
                event_date_raw=raw_date,
                event_time_raw=raw_time,
                event_date_normalized=norm_date,
                date_precision=precision,
                page_number=page_number,
                epistemic_status=classify_epistemic_status(sentence),
                related_people=related_p,
                related_evidence=related_e,
            )
        )
    return events


def flag_timeline_date_discrepancies(db: Session, case_id: str) -> None:
    """Flag events of the same event_type that report conflicting exact dates across documents."""
    events = (
        db.query(TimelineEvent)
        .filter(TimelineEvent.case_id == case_id)
        .all()
    )
    by_type = {}
    for ev in events:
        ev.has_date_discrepancy = False
        ev.discrepancy_note = None
        if ev.date_precision == "exact_date" and ev.event_date_normalized:
            by_type.setdefault(ev.event_type, []).append(ev)

    for etype, group in by_type.items():
        distinct_dates = sorted({ev.event_date_normalized for ev in group if ev.event_date_normalized})
        if len(distinct_dates) > 1 and etype in {"incident_report", "arrest"}:
            note = (
                f"Multiple distinct dates recorded for '{etype}': {', '.join(distinct_dates)}. "
                "Requires investigator review to verify whether these refer to different occurrences or conflicting accounts."
            )
            for ev in group:
                ev.has_date_discrepancy = True
                ev.discrepancy_note = note
    db.commit()


def get_sorted_timeline(db: Session, case_id: str) -> List[TimelineEvent]:
    events = db.query(TimelineEvent).filter(TimelineEvent.case_id == case_id).all()
    # Sort documented dates chronologically first, undocumented dates at the end
    return sorted(
        events,
        key=lambda e: (
            0 if e.event_date_normalized else 1,
            e.event_date_normalized or "9999-99-99",
            e.page_number,
        ),
    )
