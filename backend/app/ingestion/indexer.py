"""Idempotent chunk indexer writing document embeddings to Qdrant with owner/doc payload filters."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.repositories.chunks import list_chunks_for_document
from app.repositories.documents import get_document_for_owner
from app.retrieval.embeddings import EmbeddingService, get_embedding_service
from app.retrieval.vector_store import VectorStore, get_vector_store


def index_document_chunks(
    db: Session,
    *,
    document_id: str,
    owner_id: str,
    embedder: EmbeddingService | None = None,
    vector_store: VectorStore | None = None,
) -> dict:
    """Embed and idempotently upsert all persisted chunks for a document into Qdrant."""
    doc = get_document_for_owner(db, document_id, owner_id)
    if doc is None:
        raise ValueError("Document not found for owner.")

    chunks = list_chunks_for_document(db, document_id, owner_id)
    emb = embedder or get_embedding_service()
    store = vector_store or get_vector_store()

    if not chunks:
        doc.status = "indexed"
        doc.embedding_model = emb.model_id
        doc.indexed_at = datetime.now(timezone.utc)
        db.commit()
        return {
            "document_id": document_id,
            "indexed_vectors": 0,
            "embedding_model": emb.model_id,
            "dimension": emb.dimension,
        }

    texts = [ch.search_text or ch.raw_text for ch in chunks]
    vectors = emb.embed_texts(texts)
    chunk_payloads = [
        {
            "chunk_id": ch.chunk_id,
            "chunk_index": ch.chunk_index,
            "content_hash": ch.content_hash,
        }
        for ch in chunks
    ]
    count = store.upsert_document_chunks(
        owner_id=owner_id,
        document_id=document_id,
        chunks=chunk_payloads,
        vectors=vectors,
        model_id=emb.model_id,
    )

    doc.status = "indexed"
    doc.embedding_model = emb.model_id
    doc.indexed_at = datetime.now(timezone.utc)
    db.commit()
    return {
        "document_id": document_id,
        "indexed_vectors": count,
        "embedding_model": emb.model_id,
        "dimension": emb.dimension,
    }
