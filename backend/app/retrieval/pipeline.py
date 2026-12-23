"""Unified document-scoped retrieval pipeline: dense / bm25 / hybrid / hybrid_rerank.

Includes:
- Independent dense top-20 + BM25 top-20 retrieval
- Reciprocal Rank Fusion (k=60)
- Cross-encoder reranking (top-15 -> top-5)
- Exception-neighbor expansion (keeps modifying provisos attached)
- Evidence token budget & scoped fallback on retrieval error
- Structured timing & ranking metadata
"""

from __future__ import annotations

import logging
import time
from typing import Any

from sqlalchemy.orm import Session

from app.repositories.chunks import list_chunks_for_document
from app.retrieval.bm25 import bm25_search
from app.retrieval.embeddings import EmbeddingService, get_embedding_service
from app.retrieval.hybrid import reciprocal_rank_fusion
from app.retrieval.reranker import RerankerService, get_reranker_service
from app.retrieval.vector_store import ModelMismatchError, VectorStore, get_vector_store

logger = logging.getLogger(__name__)
_EXCEPTION_STARTERS = ("provided that", "except", "however", "notwithstanding", "subject to", "unless")


def retrieve_evidence(
    db: Session,
    *,
    query: str,
    owner_id: str,
    document_id: str,
    mode: str = "hybrid_rerank",
    dense_k: int = 20,
    bm25_k: int = 20,
    rrf_k: int = 60,
    rerank_candidates_k: int = 15,
    top_k: int = 5,
    max_evidence_tokens: int = 1600,
    include_exception_neighbors: bool = True,
    embedder: EmbeddingService | None = None,
    vector_store: VectorStore | None = None,
    reranker: RerankerService | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run owner+document-scoped retrieval and return resolved chunk dicts + telemetry."""
    t0 = time.perf_counter()
    emb = embedder or get_embedding_service()
    store = vector_store or get_vector_store()
    rr = reranker or get_reranker_service()

    chunks = list_chunks_for_document(db, document_id, owner_id)
    if not chunks:
        return [], {
            "mode": mode,
            "dense_hits": 0,
            "bm25_hits": 0,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            "warnings": ["No indexed chunks found for this document."],
        }

    by_id = {ch.chunk_id: ch for ch in chunks}
    by_index = {ch.chunk_index: ch for ch in chunks}
    warnings: list[str] = []
    timings: dict[str, float] = {}

    dense_hits: list[dict[str, Any]] = []
    bm25_hits: list[dict[str, Any]] = []

    if mode in {"dense", "hybrid", "hybrid_rerank"}:
        ts = time.perf_counter()
        try:
            q_vec = emb.embed_query(query)
            dense_hits = store.search_document(
                query_vector=q_vec,
                owner_id=owner_id,
                document_id=document_id,
                top_k=dense_k,
                model_id=emb.model_id,
            )
        except ModelMismatchError:
            raise
        except Exception as exc:
            warnings.append(f"Dense retrieval error — falling back to scoped BM25: {type(exc).__name__}")
            logger.warning("Dense retrieval failed for doc=%s: %s", document_id, exc)
        timings["dense_ms"] = round((time.perf_counter() - ts) * 1000, 2)

    if mode in {"bm25", "hybrid", "hybrid_rerank"} or (mode == "dense" and not dense_hits and warnings):
        ts = time.perf_counter()
        bm25_hits = bm25_search(query, chunks, top_k=bm25_k)
        timings["bm25_ms"] = round((time.perf_counter() - ts) * 1000, 2)

    if mode == "dense" and dense_hits:
        selected = dense_hits[:top_k]
    elif mode == "bm25":
        selected = bm25_hits[:top_k]
    else:
        ts = time.perf_counter()
        fused = reciprocal_rank_fusion(
            [h for h in (dense_hits, bm25_hits) if h],
            k=rrf_k,
            top_n=rerank_candidates_k,
        )
        timings["rrf_ms"] = round((time.perf_counter() - ts) * 1000, 2)
        hydrated = [
            {**hit, "raw_text": by_id[hit["chunk_id"]].raw_text}
            for hit in fused
            if hit["chunk_id"] in by_id
        ]
        if mode == "hybrid_rerank" and hydrated:
            ts = time.perf_counter()
            selected = rr.rerank(query, hydrated, top_k=top_k)
            timings["rerank_ms"] = round((time.perf_counter() - ts) * 1000, 2)
        else:
            selected = hydrated[:top_k]

    # Resolve authoritative DB chunks with exception-neighbor expansion and token budget.
    resolved: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    tokens_used = 0

    for hit in selected:
        cid = str(hit["chunk_id"])
        ch = by_id.get(cid)
        if ch is None or cid in seen_ids:
            continue
        toks = max(1, ch.token_count)
        if resolved and tokens_used + toks > max_evidence_tokens:
            break
        seen_ids.add(cid)
        tokens_used += toks
        resolved.append(
            {
                "chunk_id": ch.chunk_id,
                "chunk_index": ch.chunk_index,
                "score": round(float(hit.get("rerank_score", hit.get("score", 0.0))), 6),
                "sources": hit.get("sources", [hit.get("source", mode)]),
                "raw_text": ch.raw_text,
                "search_text": ch.search_text,
                "line_ids": ch.line_ids,
                "spans": ch.spans,
                "has_uncertain_ocr": ch.has_uncertain_ocr,
            }
        )

        if include_exception_neighbors:
            nxt = by_index.get(ch.chunk_index + 1)
            if nxt and nxt.chunk_id not in seen_ids:
                nxt_head = (nxt.raw_text or "").lstrip().lower()[:90]
                if any(nxt_head.startswith(term) for term in _EXCEPTION_STARTERS):
                    if tokens_used + max(1, nxt.token_count) <= max_evidence_tokens:
                        seen_ids.add(nxt.chunk_id)
                        tokens_used += max(1, nxt.token_count)
                        resolved.append(
                            {
                                "chunk_id": nxt.chunk_id,
                                "chunk_index": nxt.chunk_index,
                                "score": round(float(hit.get("rerank_score", hit.get("score", 0.0))) * 0.99, 6),
                                "sources": ["exception_neighbor"],
                                "raw_text": nxt.raw_text,
                                "search_text": nxt.search_text,
                                "line_ids": nxt.line_ids,
                                "spans": nxt.spans,
                                "has_uncertain_ocr": nxt.has_uncertain_ocr,
                            }
                        )

    meta = {
        "mode": mode,
        "embedding_model": emb.model_id,
        "reranker_model": rr.model_id if mode == "hybrid_rerank" else None,
        "rrf_k": rrf_k if mode in {"hybrid", "hybrid_rerank"} else None,
        "dense_k": dense_k,
        "bm25_k": bm25_k,
        "rerank_candidates_k": rerank_candidates_k if mode == "hybrid_rerank" else None,
        "dense_hits": len(dense_hits),
        "bm25_hits": len(bm25_hits),
        "returned_chunks": len(resolved),
        "tokens_used": tokens_used,
        "timings_ms": timings,
        "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
        "warnings": warnings,
    }
    return resolved, meta
