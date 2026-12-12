"""Advanced hybrid retrieval engine (ChromaDB + BM25/keyword + metadata filtering + RRF + caching)."""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter, OrderedDict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import chromadb
import httpx
import numpy as np
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.connection import ensure_fts5_table
from app.database.models import Document, DocumentChunk

_CHROMA_CLIENTS: Dict[str, Any] = {}
_ST_MODEL: Any = None
_HASH_DIM = 384
_EMBEDDING_CACHE: "OrderedDict[str, List[float]]" = OrderedDict()
_EMBEDDING_CACHE_MAX = 2048


def _get_chroma_collection(persist_dir: Path):
    key = str(persist_dir.resolve())
    if key not in _CHROMA_CLIENTS:
        persist_dir.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(path=key)
        collection = client.get_or_create_collection(
            name="jane_effect_chunks",
            metadata={"hnsw:space": "cosine"},
        )
        _CHROMA_CLIENTS[key] = (client, collection)
    return _CHROMA_CLIENTS[key][1]


def vector_store_health() -> Dict[str, Any]:
    settings = get_settings()
    try:
        col = _get_chroma_collection(settings.chroma_persist_directory)
        return {"available": True, "indexed_chunks": col.count()}
    except Exception as exc:
        return {"available": False, "error": str(exc)}


def check_local_embedding_model() -> Tuple[bool, str]:
    """Verify local SentenceTransformer availability without loading duplicate copies."""
    global _ST_MODEL
    settings = get_settings()
    try:
        from sentence_transformers import SentenceTransformer

        if _ST_MODEL is None:
            _ST_MODEL = SentenceTransformer(settings.embedding_model, local_files_only=True)
        return True, "sentence_transformers"
    except Exception as exc:
        return False, str(exc)


def _hash_embed_one(text: str, dim: int = _HASH_DIM) -> List[float]:
    """Deterministic L2-normalized local n-gram projection embedding (100% offline)."""
    vec = np.zeros(dim, dtype=np.float32)
    tokens = re.findall(r"[a-z0-9]{2,}", (text or "").lower())
    if not tokens:
        vec[0] = 1.0
        return vec.tolist()

    features: List[str] = list(tokens)
    features.extend(f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1))
    for tok in tokens:
        if len(tok) >= 4:
            features.extend(tok[j : j + 4] for j in range(len(tok) - 3))

    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        val = int.from_bytes(digest, "little")
        idx = val % dim
        sign = 1.0 if ((val >> 8) & 1) == 0 else -1.0
        vec[idx] += sign

    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    else:
        vec[0] = 1.0
    return vec.tolist()


def embed_texts(texts: List[str], batch_size: int = 32) -> List[List[float]]:
    """Compute batched embeddings with in-memory LRU caching and CPU-safe fallback."""
    if not texts:
        return []
    settings = get_settings()
    provider = settings.embedding_provider.lower()

    results: List[Optional[List[float]]] = [None] * len(texts)
    missing_indices: List[int] = []
    missing_texts: List[str] = []
    missing_keys: List[str] = []

    for idx, text in enumerate(texts):
        cache_key = f"{provider}:{settings.embedding_model}:{hashlib.sha256(text.encode('utf-8')).hexdigest()}"
        if cache_key in _EMBEDDING_CACHE:
            _EMBEDDING_CACHE.move_to_end(cache_key)
            results[idx] = _EMBEDDING_CACHE[cache_key]
        else:
            missing_indices.append(idx)
            missing_texts.append(text)
            missing_keys.append(cache_key)

    if missing_texts:
        computed: List[List[float]] = []
        for start in range(0, len(missing_texts), batch_size):
            batch = missing_texts[start : start + batch_size]
            batch_vecs: Optional[List[List[float]]] = None

            if provider == "openai" and settings.openai_api_key and settings.allow_cloud_processing:
                try:
                    base = (settings.openai_base_url or "https://api.openai.com/v1").rstrip("/")
                    resp = httpx.post(
                        f"{base}/embeddings",
                        headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                        json={"model": settings.embedding_model or "text-embedding-3-small", "input": batch},
                        timeout=30.0,
                    )
                    resp.raise_for_status()
                    data = resp.json()["data"]
                    batch_vecs = [item["embedding"] for item in sorted(data, key=lambda x: x["index"])]
                except Exception:
                    batch_vecs = None

            if batch_vecs is None and provider in {"sentence_transformers", "auto"}:
                try:
                    global _ST_MODEL
                    from sentence_transformers import SentenceTransformer

                    if _ST_MODEL is None:
                        _ST_MODEL = SentenceTransformer(
                            settings.embedding_model,
                            local_files_only=(provider == "auto"),
                        )
                    arr = _ST_MODEL.encode(batch, normalize_embeddings=True)
                    batch_vecs = arr.tolist()
                except Exception:
                    batch_vecs = None

            if batch_vecs is None:
                batch_vecs = [_hash_embed_one(t) for t in batch]

            computed.extend(batch_vecs)

        for idx, c_key, vec in zip(missing_indices, missing_keys, computed):
            results[idx] = vec
            _EMBEDDING_CACHE[c_key] = vec
            if len(_EMBEDDING_CACHE) > _EMBEDDING_CACHE_MAX:
                _EMBEDDING_CACHE.popitem(last=False)

    return [r for r in results if r is not None]


def index_chunks(chunks: List[DocumentChunk], db: Optional[Session] = None) -> None:
    """Persist chunk vectors in ChromaDB (best-effort) and keyword records in SQLite FTS5."""
    if not chunks:
        return
    settings = get_settings()
    try:
        collection = _get_chroma_collection(settings.chroma_persist_directory)
        ids = [c.id for c in chunks]
        documents = [c.text for c in chunks]
        metadatas = [
            {
                "case_id": c.case_id,
                "document_id": c.document_id,
                "original_filename": c.original_filename,
                "document_classification": c.document_classification,
                "page_number": int(c.page_number),
                "extraction_method": c.extraction_method,
                "chunk_index": int(c.chunk_index),
            }
            for c in chunks
        ]
        embeddings = embed_texts(documents)
        collection.upsert(ids=ids, documents=documents, metadatas=metadatas, embeddings=embeddings)
    except Exception:
        # Degrade gracefully to SQLite FTS5 / keyword indexing when vector DB is unavailable
        pass

    if db is not None and ensure_fts5_table(db.get_bind()):
        for c in chunks:
            db.execute(
                text("DELETE FROM document_chunks_fts WHERE chunk_id = :cid"),
                {"cid": c.id},
            )
            db.execute(
                text(
                    "INSERT INTO document_chunks_fts (chunk_id, case_id, document_id, document_classification, content) "
                    "VALUES (:cid, :case_id, :doc_id, :cls, :content)"
                ),
                {
                    "cid": c.id,
                    "case_id": c.case_id,
                    "doc_id": c.document_id,
                    "cls": c.document_classification,
                    "content": c.text,
                },
            )
        db.commit()


def delete_document_chunks_from_index(document_id: str, db: Optional[Session] = None) -> None:
    """Remove all indexed vector and FTS5 entries for a deleted or replaced document."""
    settings = get_settings()
    try:
        collection = _get_chroma_collection(settings.chroma_persist_directory)
        collection.delete(where={"document_id": document_id})
    except Exception:
        pass
    if db is not None and str(db.get_bind().url).startswith("sqlite"):
        try:
            db.execute(
                text("DELETE FROM document_chunks_fts WHERE document_id = :doc_id"),
                {"doc_id": document_id},
            )
            db.commit()
        except Exception:
            pass


def _tokenize_query(text: str) -> List[str]:
    stop = {
        "what", "which", "where", "when", "who", "were", "was", "are",
        "the", "and", "for", "with", "this", "that", "from", "have", "does", "did",
    }
    return [t for t in re.findall(r"[a-z0-9]{2,}", (text or "").lower()) if t not in stop]


def _keyword_score(query: str, query_tokens: List[str], doc_text: str, idf: Dict[str, float]) -> float:
    if not query_tokens or not doc_text:
        return 0.0
    doc_lower = doc_text.lower()
    doc_tokens = re.findall(r"[a-z0-9]{2,}", doc_lower)
    if not doc_tokens:
        return 0.0
    tf = Counter(doc_tokens)
    score = 0.0
    for qt in query_tokens:
        if qt in tf:
            freq = tf[qt]
            score += idf.get(qt, 1.0) * (1.0 + math.log1p(freq))
    if query.strip().lower() in doc_lower:
        score += 2.5
    return score


def decompose_complex_query(query: str) -> List[str]:
    """Decompose compound investigative questions into bounded sub-queries."""
    clean = " ".join((query or "").split())
    if not clean:
        return []
    sub_queries = [clean]
    if " and " in clean.lower() and len(clean) > 45:
        parts = [p.strip(" ?.") for p in re.split(r"\band\b", clean, flags=re.IGNORECASE) if len(p.strip()) >= 12]
        sub_queries.extend(parts[:3])
    return sub_queries[:4]


def retrieve_relevant_chunks(
    db: Session,
    *,
    case_id: str,
    query: str,
    top_k: int = 6,
    include_other_cases: bool = False,
    document_id_filter: Optional[str] = None,
    document_classification: Optional[str] = None,
    semantic_only: bool = False,
    allowed_document_ids: Optional[set[str]] = None,
) -> List[Dict[str, Any]]:
    """Perform hybrid (or semantic-only) retrieval with graceful vector-store fallback."""
    settings = get_settings()

    if allowed_document_ids is not None and not allowed_document_ids:
        return []

    sql_query = (
        db.query(DocumentChunk)
        .join(Document, DocumentChunk.document_id == Document.id)
        .filter(Document.is_deleted.is_(False))
    )
    if not include_other_cases:
        sql_query = sql_query.filter(DocumentChunk.case_id == case_id)
    if allowed_document_ids is not None:
        sql_query = sql_query.filter(DocumentChunk.document_id.in_(allowed_document_ids))
    if document_id_filter:
        sql_query = sql_query.filter(DocumentChunk.document_id == document_id_filter)
    if document_classification:
        sql_query = sql_query.filter(DocumentChunk.document_classification == document_classification)

    all_chunks = sql_query.all()
    if not all_chunks:
        return []

    chunk_by_id: Dict[str, DocumentChunk] = {c.id: c for c in all_chunks}
    doc_versions: Dict[str, int] = {
        d.id: d.current_version
        for d in db.query(Document.id, Document.current_version)
        .filter(Document.id.in_({c.document_id for c in all_chunks}))
        .all()
    }

    # Build Chroma metadata filter
    filter_clauses: List[Dict[str, Any]] = []
    if not include_other_cases:
        filter_clauses.append({"case_id": case_id})
    if document_id_filter:
        filter_clauses.append({"document_id": document_id_filter})
    if document_classification:
        filter_clauses.append({"document_classification": document_classification})

    where_filter: Optional[Dict[str, Any]] = None
    if len(filter_clauses) == 1:
        where_filter = filter_clauses[0]
    elif len(filter_clauses) > 1:
        where_filter = {"$and": filter_clauses}

    semantic_ranks: Dict[str, int] = {}
    semantic_scores: Dict[str, float] = {}
    try:
        collection = _get_chroma_collection(settings.chroma_persist_directory)
        q_emb = embed_texts([query])
        n_fetch = min(max(top_k * 3, 12), len(all_chunks))
        chroma_res = collection.query(
            query_embeddings=q_emb,
            n_results=n_fetch,
            where=where_filter,
        )
        ids = (chroma_res.get("ids") or [[]])[0]
        dists = (chroma_res.get("distances") or [[]])[0]
        for rank, (cid, dist) in enumerate(zip(ids, dists), start=1):
            if cid in chunk_by_id:
                semantic_ranks[cid] = rank
                semantic_scores[cid] = max(0.0, 1.0 - float(dist))
    except Exception:
        pass

    query_tokens = _tokenize_query(query)
    keyword_ranks: Dict[str, int] = {}
    keyword_scores: Dict[str, float] = {}

    if not semantic_only and query_tokens:
        # Try SQLite FTS5 BM25 first, then blend/fallback with in-memory IDF scorer
        if str(db.get_bind().url).startswith("sqlite") and ensure_fts5_table(db.get_bind()):
            try:
                fts_terms = " OR ".join(f'"{t}"' for t in query_tokens[:10])
                if fts_terms:
                    rows = db.execute(
                        text(
                            "SELECT chunk_id, -bm25(document_chunks_fts) AS score "
                            "FROM document_chunks_fts "
                            "WHERE document_chunks_fts MATCH :q"
                        ),
                        {"q": fts_terms},
                    ).fetchall()
                    for cid_row, fts_score in rows:
                        if cid_row in chunk_by_id:
                            keyword_scores[cid_row] = max(0.1, float(fts_score or 0.1))
            except Exception:
                pass

        doc_freq: Counter[str] = Counter()
        for ch in all_chunks:
            toks = set(re.findall(r"[a-z0-9]{2,}", ch.text.lower()))
            for qt in query_tokens:
                if qt in toks:
                    doc_freq[qt] += 1
        n_docs = len(all_chunks)
        idf = {qt: math.log((n_docs + 1) / (doc_freq[qt] + 1)) + 1.0 for qt in query_tokens}

        for ch in all_chunks:
            ks = _keyword_score(query, query_tokens, ch.text, idf)
            if ks > 0:
                keyword_scores[ch.id] = max(keyword_scores.get(ch.id, 0.0), ks)

        kw_scored = sorted(keyword_scores.items(), key=lambda x: x[1], reverse=True)
        keyword_ranks = {cid: rank for rank, (cid, _) in enumerate(kw_scored, start=1)}

    candidate_ids = set(semantic_ranks.keys()) | set(keyword_ranks.keys())
    if not candidate_ids:
        return []

    fused: List[Dict[str, Any]] = []
    for cid in candidate_ids:
        ch = chunk_by_id[cid]
        kw_score = keyword_scores.get(cid, 0.0)
        sem_score = semantic_scores.get(cid, 0.0)

        if not semantic_only and query_tokens and kw_score == 0.0 and sem_score < 0.28:
            continue

        rrf = 0.0
        if cid in semantic_ranks:
            rrf += 1.0 / (50 + semantic_ranks[cid])
        if cid in keyword_ranks:
            rrf += 1.5 / (50 + keyword_ranks[cid])

        fused.append(
            {
                "chunk_id": ch.id,
                "case_id": ch.case_id,
                "document_id": ch.document_id,
                "document_version": doc_versions.get(ch.document_id, 1),
                "original_filename": ch.original_filename,
                "document_classification": ch.document_classification,
                "page_number": ch.page_number,
                "extraction_method": ch.extraction_method,
                "text": ch.text,
                "score": round(rrf, 6),
                "semantic_score": round(sem_score, 4),
                "keyword_score": round(kw_score, 4),
            }
        )

    fused.sort(key=lambda item: item["score"], reverse=True)
    return fused[:top_k]
