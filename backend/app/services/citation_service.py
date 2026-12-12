"""Citation formatting and verification helpers."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Set, Tuple

from app.database.schemas import Citation

CITATION_PATTERN = re.compile(r"\[Document:\s*([^|\]]+?)\s*\|\s*Page:\s*(\d+)\s*\]")

_SENTENCE_SPLIT_SAFE = re.compile(
    r"(?<!\bDr\.)(?<!\bMr\.)(?<!\bMs\.)(?<!\bMrs\.)(?<!\bNo\.)(?<!\bSt\.)(?<!\bVs\.)(?<!\b[A-Z]\.)(?<=[.!?])\s+(?=[A-Z0-9(])"
)


def split_sentences_safe(text: str) -> List[str]:
    """Normalize wrapped PDF whitespace and split into sentences without breaking initials or honorifics."""
    normalized = " ".join((text or "").split())
    if not normalized:
        return []
    return [s.strip() for s in _SENTENCE_SPLIT_SAFE.split(normalized) if s.strip()]


def format_citation_tag(filename: str, page_number: int) -> str:
    return f"[Document: {filename} | Page: {page_number}]"


def extract_citation_refs(text: str) -> List[Tuple[str, int]]:
    refs: List[Tuple[str, int]] = []
    for match in CITATION_PATTERN.finditer(text or ""):
        filename = match.group(1).strip()
        page_num = int(match.group(2))
        refs.append((filename, page_num))
    return refs


def build_citations_from_chunks(chunks: List[Dict[str, Any]], max_excerpt_chars: int = 260) -> List[Citation]:
    seen: Set[Tuple[str, int, str]] = set()
    citations: List[Citation] = []
    for idx, chunk in enumerate(chunks, start=1):
        doc_id = str(chunk.get("document_id", ""))
        filename = str(chunk.get("original_filename", "unknown.pdf"))
        page_num = int(chunk.get("page_number", 1))
        chunk_id = chunk.get("chunk_id")
        key = (doc_id, page_num, str(chunk_id or ""))
        if key in seen:
            continue
        seen.add(key)
        raw_text = " ".join(str(chunk.get("text", "")).split())
        excerpt = raw_text[:max_excerpt_chars] + ("..." if len(raw_text) > max_excerpt_chars else "")
        citations.append(
            Citation(
                source_id=f"src_{idx:03d}",
                document_id=doc_id,
                document_version=int(chunk.get("document_version", 1)),
                filename=filename,
                page_number=page_num,
                chunk_id=chunk_id,
                excerpt=excerpt,
                passage=raw_text,
                extraction_method=str(chunk.get("extraction_method", "native_text")),
                citation_tag=format_citation_tag(filename, page_num),
            )
        )
    return citations
