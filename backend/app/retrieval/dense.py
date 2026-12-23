"""Document-scoped dense top-k retrieval resolving authoritative DB Chunk/line metadata."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Chunk
from app.retrieval.embeddings import EmbeddingService, get_embedding_service
from app.retrieval.vector_store import VectorStore, get_vector_store


def dense_retrieve(
    db: Session,
    *,
    query: str,
    owner_id: str,
    document_id: str,
    top_k: int = 5,
    embedder: EmbeddingService | None = None,
    vector_store: VectorStore | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run owner+document-scoped cosine similarity search and hydrate authoritative DB rows."""
    emb = embedder or get_embedding_service()
    store = vector_store or get_vector_store()

    q_vec = emb.embed_query(query)
    hits = store.search_document(
        query_vector=q_vec,
        owner_id=owner_id,
        document_id=document_id,
        top_k=top_k,
        model_id=emb.model_id,
    )
    if not hits:
        return [], {"embedding_model": emb.model_id, "dense_hits": 0}

    chunk_ids = [h["chunk_id"] for h in hits]
    rows = db.execute(
        select(Chunk).where(
            Chunk.owner_id == owner_id,
            Chunk.document_id == document_id,
            Chunk.chunk_id.in_(chunk_ids),
        )
    ).scalars().all()
    by_id = {row.chunk_id: row for row in rows}

    resolved: list[dict[str, Any]] = []
    for h in hits:
        ch = by_id.get(h["chunk_id"])
        if ch is None:
            continue
        resolved.append(
            {
                "chunk_id": ch.chunk_id,
                "chunk_index": ch.chunk_index,
                "score": round(h["score"], 6),
                "source": "dense",
                "raw_text": ch.raw_text,
                "search_text": ch.search_text,
                "line_ids": ch.line_ids,
                "spans": ch.spans,
                "has_uncertain_ocr": ch.has_uncertain_ocr,
            }
        )
    return resolved, {"embedding_model": emb.model_id, "dense_hits": len(resolved)}
