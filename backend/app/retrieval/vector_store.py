"""Qdrant vector store adapter with cosine distance, stable UUID5 IDs, and owner/doc filters."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PointStruct,
    VectorParams,
)

from app.config import get_settings


class ModelMismatchError(ValueError):
    """Raised when indexed vectors/collection dimensions do not match the active embedding model."""


def stable_point_id(owner_id: str, document_id: str, chunk_id: str) -> str:
    """Deterministic UUID5 point ID so repeated indexing overwrites instead of duplicating."""
    return str(uuid5(NAMESPACE_URL, f"lexguard:{owner_id}:{document_id}:{chunk_id}"))


class VectorStore:
    def __init__(
        self,
        *,
        mode: str | None = None,
        url: str | None = None,
        path: str | None = None,
        collection_name: str | None = None,
        api_key: str | None = None,
    ) -> None:
        settings = get_settings()
        self.mode = (mode or settings.qdrant_mode).lower()
        self.collection_name = collection_name or settings.qdrant_collection
        self._url = url or settings.qdrant_url
        self._path = path or settings.qdrant_path
        self._api_key = api_key if api_key is not None else settings.qdrant_api_key
        self._client: QdrantClient | None = None
        self._collection_models: dict[str, str] = {}

    @property
    def client(self) -> QdrantClient:
        if self._client is None:
            if self.mode == "memory":
                self._client = QdrantClient(location=":memory:")
            elif self.mode == "server":
                self._client = QdrantClient(url=self._url, api_key=self._api_key or None, timeout=15)
            else:
                Path(self._path).mkdir(parents=True, exist_ok=True)
                self._client = QdrantClient(path=self._path)
        return self._client

    def ensure_collection(self, dim: int, model_id: str | None = None, collection_name: str | None = None) -> str:
        name = collection_name or self.collection_name
        existing = {c.name for c in self.client.get_collections().collections}
        if name not in existing:
            self.client.create_collection(
                collection_name=name,
                vectors_config=VectorParams(size=dim, distance=Distance.COSINE),
            )
            if model_id:
                self._collection_models[name] = model_id
            return name

        info = self.client.get_collection(name)
        current_dim = int(info.config.params.vectors.size)  # type: ignore[union-attr]
        if current_dim != int(dim):
            raise ModelMismatchError(
                f"Qdrant collection '{name}' dimension mismatch: expected {current_dim}, got {dim}."
            )
        if model_id and name in self._collection_models and self._collection_models[name] != model_id:
            raise ModelMismatchError(
                f"Embedding model mismatch on '{name}': indexed with '{self._collection_models[name]}', got '{model_id}'."
            )
        return name

    def upsert_document_chunks(
        self,
        *,
        owner_id: str,
        document_id: str,
        chunks: list[dict[str, Any]],
        vectors: list[list[float]],
        model_id: str,
        collection_name: str | None = None,
    ) -> int:
        if not chunks:
            return 0
        dim = len(vectors[0])
        name = self.ensure_collection(dim, model_id=model_id, collection_name=collection_name)

        # Idempotent replace for this (owner_id, document_id) pair — zero duplicate or stale points.
        self.delete_document_vectors(owner_id=owner_id, document_id=document_id, collection_name=name)

        points = [
            PointStruct(
                id=stable_point_id(owner_id, document_id, ch["chunk_id"]),
                vector=vec,
                payload={
                    "owner_id": owner_id,
                    "document_id": document_id,
                    "chunk_id": ch["chunk_id"],
                    "chunk_index": int(ch["chunk_index"]),
                    "content_hash": ch.get("content_hash", ""),
                    "model_id": model_id,
                },
            )
            for ch, vec in zip(chunks, vectors, strict=True)
        ]
        self.client.upsert(collection_name=name, points=points, wait=True)
        return len(points)

    def count_document_vectors(self, *, owner_id: str, document_id: str, collection_name: str | None = None) -> int:
        name = collection_name or self.collection_name
        existing = {c.name for c in self.client.get_collections().collections}
        if name not in existing:
            return 0
        flt = Filter(
            must=[
                FieldCondition(key="owner_id", match=MatchValue(value=owner_id)),
                FieldCondition(key="document_id", match=MatchValue(value=document_id)),
            ]
        )
        return int(self.client.count(collection_name=name, count_filter=flt, exact=True).count)

    def search_document(
        self,
        *,
        query_vector: list[float],
        owner_id: str,
        document_id: str,
        top_k: int = 5,
        model_id: str | None = None,
        collection_name: str | None = None,
    ) -> list[dict[str, Any]]:
        name = collection_name or self.collection_name
        existing = {c.name for c in self.client.get_collections().collections}
        if name not in existing:
            return []

        self.ensure_collection(len(query_vector), model_id=model_id, collection_name=name)
        scoped_filter = Filter(
            must=[
                FieldCondition(key="owner_id", match=MatchValue(value=owner_id)),
                FieldCondition(key="document_id", match=MatchValue(value=document_id)),
            ]
        )
        resp = self.client.query_points(
            collection_name=name,
            query=query_vector,
            query_filter=scoped_filter,
            limit=top_k,
            with_payload=True,
        )
        hits = []
        for hit in resp.points:
            payload = hit.payload or {}
            # Defense-in-depth double check on owner/document scope.
            if payload.get("owner_id") != owner_id or payload.get("document_id") != document_id:
                continue
            if model_id and payload.get("model_id") and payload["model_id"] != model_id:
                raise ModelMismatchError(
                    f"Vector model mismatch: stored '{payload['model_id']}', querying with '{model_id}'."
                )
            hits.append(
                {
                    "chunk_id": str(payload["chunk_id"]),
                    "score": float(hit.score),
                    "source": "dense",
                }
            )
        return hits

    def delete_document_vectors(
        self,
        *,
        owner_id: str,
        document_id: str,
        collection_name: str | None = None,
    ) -> None:
        name = collection_name or self.collection_name
        existing = {c.name for c in self.client.get_collections().collections}
        if name not in existing:
            return
        flt = Filter(
            must=[
                FieldCondition(key="owner_id", match=MatchValue(value=owner_id)),
                FieldCondition(key="document_id", match=MatchValue(value=document_id)),
            ]
        )
        self.client.delete(collection_name=name, points_selector=flt, wait=True)

    def close(self) -> None:
        if self._client is not None:
            try:
                self._client.close()
            except Exception:
                pass
            self._client = None


_DEFAULT_STORE: VectorStore | None = None


def get_vector_store() -> VectorStore:
    global _DEFAULT_STORE
    if _DEFAULT_STORE is None:
        _DEFAULT_STORE = VectorStore()
    return _DEFAULT_STORE


def set_vector_store(store: VectorStore | None) -> None:
    global _DEFAULT_STORE
    _DEFAULT_STORE = store
