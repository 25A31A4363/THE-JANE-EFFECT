"""Measurable grounding checks between generated claims and retrieved passages."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Set, Tuple

from app.services.citation_service import CITATION_PATTERN

INSUFFICIENT_EVIDENCE_MESSAGE = (
    "The available case documents do not contain sufficient information to answer this question."
)

_STOPWORDS: Set[str] = {
    "a", "an", "and", "are", "as", "at", "be", "been", "by", "did", "do", "does",
    "for", "from", "had", "has", "have", "he", "her", "his", "in", "into", "is",
    "it", "its", "of", "on", "or", "she", "that", "the", "their", "them", "there",
    "these", "they", "this", "to", "was", "were", "what", "when", "where", "which",
    "who", "will", "with", "would", "based", "available", "document", "documents",
    "page", "records", "record", "case", "evidence", "report", "reports",
}

_PROHIBITED_GUILT_PATTERNS = [
    re.compile(r"\bis\s+guilty\s+of\b", re.IGNORECASE),
    re.compile(r"\bproven\s+guilty\b", re.IGNORECASE),
    re.compile(r"\bcase\s+is\s+(?:now\s+)?solved\b", re.IGNORECASE),
    re.compile(r"\bcommitted\s+the\s+murder\b", re.IGNORECASE),
]


@dataclass
class ClaimCheck:
    sentence: str
    cited_refs: List[Tuple[str, int]]
    supported: bool
    reason: str


@dataclass
class GroundingEvaluation:
    total_claims: int
    supported_claims: int
    grounding_score: float
    unverified_claims: List[str] = field(default_factory=list)
    invalid_citations: List[str] = field(default_factory=list)
    prohibited_conclusions: List[str] = field(default_factory=list)
    claim_checks: List[ClaimCheck] = field(default_factory=list)


def _content_tokens(text: str) -> Set[str]:
    clean = CITATION_PATTERN.sub("", text or "")
    tokens = re.findall(r"[A-Za-z0-9]{3,}", clean.lower())
    return {t for t in tokens if t not in _STOPWORDS}


def _split_sentences(text: str) -> List[str]:
    raw_lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    sentences: List[str] = []
    for line in raw_lines:
        if line.startswith("#") or line.endswith(":"):
            continue
        # Split on sentence boundaries without breaking initials (K. Bose), honorifics (Dr.),
        # or trailing [Document: ... | Page: ...] citations.
        parts = re.split(
            r"(?<!\bDr\.)(?<!\bMr\.)(?<!\bMs\.)(?<!\bMrs\.)(?<!\bNo\.)(?<!\b[A-Z]\.)(?<=[.!?])\s+(?=[A-Z0-9(])",
            line,
        )
        for part in parts:
            cleaned = part.strip().lstrip("-*• ").strip()
            if cleaned:
                sentences.append(cleaned)
    return sentences


def evaluate_grounding(answer_text: str, retrieved_chunks: List[Dict[str, Any]]) -> GroundingEvaluation:
    """Measure how well every factual sentence in an answer is supported by retrieved chunks."""
    if not answer_text or answer_text.strip() == INSUFFICIENT_EVIDENCE_MESSAGE:
        return GroundingEvaluation(
            total_claims=0,
            supported_claims=0,
            grounding_score=1.0 if answer_text.strip() == INSUFFICIENT_EVIDENCE_MESSAGE else 0.0,
        )

    chunk_lookup: Dict[Tuple[str, int], List[Set[str]]] = {}
    all_chunk_token_sets: List[Set[str]] = []
    for chunk in retrieved_chunks:
        fname = str(chunk.get("original_filename", "")).strip()
        pnum = int(chunk.get("page_number", 1))
        tokens = _content_tokens(str(chunk.get("text", "")))
        chunk_lookup.setdefault((fname, pnum), []).append(tokens)
        all_chunk_token_sets.append(tokens)

    sentences = _split_sentences(answer_text)
    claim_checks: List[ClaimCheck] = []
    unverified_claims: List[str] = []
    invalid_citations: List[str] = []
    prohibited_conclusions: List[str] = []
    supported_count = 0

    for sentence in sentences:
        if sentence.strip() == INSUFFICIENT_EVIDENCE_MESSAGE:
            continue

        # Check for prohibited independent guilt declarations unless quoting a court decision
        is_court_attributed = bool(
            re.search(r"\b(court|judgment|order|bench|magistrate|tribunal)\b", sentence, re.IGNORECASE)
        )
        if not is_court_attributed:
            for pattern in _PROHIBITED_GUILT_PATTERNS:
                if pattern.search(sentence):
                    prohibited_conclusions.append(sentence)

        refs = [(m.group(1).strip(), int(m.group(2))) for m in CITATION_PATTERN.finditer(sentence)]
        claim_tokens = _content_tokens(sentence)
        if not claim_tokens:
            continue

        if not refs:
            unverified_claims.append(sentence)
            claim_checks.append(
                ClaimCheck(
                    sentence=sentence,
                    cited_refs=[],
                    supported=False,
                    reason="Missing [Document: ... | Page: ...] citation.",
                )
            )
            continue

        valid_ref_tokens: List[Set[str]] = []
        for fname, pnum in refs:
            if (fname, pnum) in chunk_lookup:
                valid_ref_tokens.extend(chunk_lookup[(fname, pnum)])
            else:
                invalid_citations.append(f"[Document: {fname} | Page: {pnum}]")

        if not valid_ref_tokens:
            unverified_claims.append(sentence)
            claim_checks.append(
                ClaimCheck(
                    sentence=sentence,
                    cited_refs=refs,
                    supported=False,
                    reason="Citation does not match any retrieved passage.",
                )
            )
            continue

        best_overlap = max(
            (len(claim_tokens & c_tokens) / max(1, min(len(claim_tokens), 8)))
            for c_tokens in valid_ref_tokens
        )
        if best_overlap >= 0.25:
            supported_count += 1
            claim_checks.append(
                ClaimCheck(
                    sentence=sentence,
                    cited_refs=refs,
                    supported=True,
                    reason=f"Lexical support ratio {best_overlap:.2f}",
                )
            )
        else:
            unverified_claims.append(sentence)
            claim_checks.append(
                ClaimCheck(
                    sentence=sentence,
                    cited_refs=refs,
                    supported=False,
                    reason=f"Insufficient lexical overlap with cited passage ({best_overlap:.2f}).",
                )
            )

    total = len(claim_checks)
    score = round(supported_count / total, 4) if total > 0 else 0.0
    return GroundingEvaluation(
        total_claims=total,
        supported_claims=supported_count,
        grounding_score=score,
        unverified_claims=unverified_claims,
        invalid_citations=invalid_citations,
        prohibited_conclusions=prohibited_conclusions,
        claim_checks=claim_checks,
    )
