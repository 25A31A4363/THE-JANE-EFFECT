"""Document classification service preserving original source type distinctions."""

from __future__ import annotations

import re
from typing import Tuple

from app.database.schemas import DocumentClassification


def classify_document(filename: str, text_sample: str) -> Tuple[str, str]:
    """Classify a document conservatively without confusing secondary reports with primary records.

    Returns (classification_value, rationale).
    """
    fname = (filename or "").lower()
    sample = (text_sample or "")[:6000].lower()

    # Check explicit primary document markers before secondary news/court summaries
    if any(k in sample for k in ("in the high court", "supreme court of india", "sessions court", "judgment", "coram:")):
        if "order" in fname or "order dated" in sample[:600]:
            return DocumentClassification.COURT_ORDER.value, "Contains court order heading/markers."
        return DocumentClassification.COURT_JUDGMENT.value, "Contains judicial judgment markers."

    if any(k in sample for k in ("news", "correspondent", "reported by", "press trust", "times of", "newspaper")) or "news" in fname:
        return DocumentClassification.NEWS_ARTICLE.value, "Appears to be a news or media report (secondary source)."

    if re.search(r"\b(first\s+information\s+report|f\.i\.r\.|fir\s+no\.?)\b", sample[:1500]) or "fir" in fname:
        return DocumentClassification.FIR.value, "Contains First Information Report markers."

    if any(k in sample[:1500] for k in ("chargesheet", "charge sheet", "final report under section 173")):
        return DocumentClassification.CHARGESHEET.value, "Contains chargesheet markers."

    if any(k in sample[:1500] for k in ("post-mortem", "autopsy report", "medical examination report", "mlc report")):
        return DocumentClassification.MEDICAL_REPORT.value, "Contains medical/post-mortem examination markers."

    if any(k in sample[:1500] for k in ("forensic science laboratory", "cfsl", "fsl report", "dna profiling", "serology")):
        return DocumentClassification.FORENSIC_REPORT.value, "Contains forensic laboratory examination markers."

    if any(k in sample[:1500] for k in ("statement under section 161", "statement under section 164", "witness statement", "deposition of pw")):
        return DocumentClassification.WITNESS_STATEMENT.value, "Contains recorded witness statement markers."

    if any(k in sample[:1500] for k in ("seizure memo", "inquest report", "panchnama", "investigation report", "case diary")):
        return DocumentClassification.INVESTIGATION_REPORT.value, "Contains investigative/seizure report markers."

    if "order" in sample[:600]:
        return DocumentClassification.COURT_ORDER.value, "Contains court order markers."

    if sample.strip():
        return DocumentClassification.SUPPORTING_DOCUMENT.value, "General supporting record."

    return DocumentClassification.UNKNOWN_DOCUMENT.value, "Insufficient text to classify automatically."
