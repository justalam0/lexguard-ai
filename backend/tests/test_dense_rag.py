"""Day 3 tests: embeddings cache, Qdrant idempotency, cross-user filter, dense RAG Q&A, abstention,
malformed provider response, and model/dimension mismatch.
"""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

FIXTURES = REPO_ROOT / "data" / "fixtures"


@pytest.fixture()
def day3_env(tmp_path: Path):
    db_file = tmp_path / "day3.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    os.environ["STORAGE_LOCAL_ROOT"] = str(tmp_path / "storage")
    os.environ["SECRET_KEY"] = "day3-test-secret"
    os.environ["QDRANT_MODE"] = "memory"
    os.environ["EMBEDDING_PROVIDER"] = "local_hash"
    os.environ["LLM_PROVIDER"] = "extractive_local"
    os.environ["OCR_PROVIDER"] = "none"

    from app.config import reset_settings_cache
    from app.db import configure_database, get_engine, init_db
    from app.main import create_app
    from app.retrieval.embeddings import EmbeddingService, set_embedding_service
    from app.retrieval.vector_store import VectorStore, set_vector_store

    reset_settings_cache()
    configure_database(os.environ["DATABASE_URL"])
    init_db()

    embedder = EmbeddingService(provider="local_hash", dim=384)
    store = VectorStore(mode="memory", collection_name="day3_test_chunks")
    set_embedding_service(embedder)
    set_vector_store(store)

    with TestClient(create_app()) as tc:
        yield {"client": tc, "embedder": embedder, "store": store}

    get_engine().dispose()
    store.close()
    set_vector_store(None)
    set_embedding_service(None)


def _register(client: TestClient, email: str, name: str) -> tuple[str, dict[str, str]]:
    r = client.post("/auth/register", json={"email": email, "password": "Password123!", "full_name": name})
    assert r.status_code == 201, r.text
    body = r.json()
    return body["user"]["id"], {"Authorization": f"Bearer {body['access_token']}"}


def test_embeddings_normalized_and_cached_by_hash():
    from app.retrieval.embeddings import EmbeddingService

    emb = EmbeddingService(provider="local_hash", dim=384)
    vecs = emb.embed_texts(["Security deposit is INR 50,000.", "Lock-in period is 6 months."])
    assert len(vecs) == 2
    assert len(vecs[0]) == 384
    norm = math.sqrt(sum(x * x for x in vecs[0]))
    assert abs(norm - 1.0) < 1e-4
    assert emb.cache_misses == 2 and emb.cache_hits == 0

    # Re-embedding identical text hits cache cleanly.
    vecs_again = emb.embed_texts(["Security deposit is INR 50,000."])
    assert vecs_again[0] == vecs[0]
    assert emb.cache_hits == 1


def test_upload_index_repeat_no_duplicates_and_delete_cleans_vectors(day3_env):
    client = day3_env["client"]
    store = day3_env["store"]
    alice_id, ah = _register(client, "alice@d3.local", "Alice")
    bob_id, bh = _register(client, "bob@d3.local", "Bob")

    raw = (FIXTURES / "dev_rental_bengaluru.pdf").read_bytes()
    up = client.post("/documents", headers=ah, files={"file": ("lease.pdf", raw, "application/pdf")})
    assert up.status_code == 201, up.text
    doc_id = up.json()["id"]
    chunk_count = up.json()["chunk_count"]
    assert up.json()["status"] == "indexed"
    assert store.count_document_vectors(owner_id=alice_id, document_id=doc_id) == chunk_count

    # Repeated indexing MUST produce zero duplicates!
    reidx = client.post(f"/documents/{doc_id}/index", headers=ah)
    assert reidx.status_code == 200
    assert reidx.json()["indexed_vectors"] == chunk_count
    assert store.count_document_vectors(owner_id=alice_id, document_id=doc_id) == chunk_count

    # Cross-user filter blocks Bob BOTH at vector store layer AND API layer!
    q_vec = day3_env["embedder"].embed_query("security deposit")
    assert store.search_document(query_vector=q_vec, owner_id=bob_id, document_id=doc_id, top_k=5) == []
    assert client.post(f"/documents/{doc_id}/chat", headers=bh, json={"question": "security deposit"}).status_code == 404

    # Known clause question returns grounded cited answer (test explicit dense baseline mode).
    q_ok = client.post(
        f"/documents/{doc_id}/chat",
        headers=ah,
        json={"question": "What is the security deposit and refund timeline?", "retrieval_mode": "dense"},
    )
    assert q_ok.status_code == 200, q_ok.text
    body = q_ok.json()
    assert body["status"] == "supported"
    assert "1,80,000" in body["answer"] or "30 days" in body["answer"]
    assert len(body["citations"]) >= 1
    assert body["citations"][0]["page"] >= 1
    assert body["citations"][0]["start_line"] >= 1
    assert body["meta"]["mode"] == "dense"

    # Missing evidence abstains honestly.
    q_miss = client.post(
        f"/documents/{doc_id}/chat",
        headers=ah,
        json={"question": "Does the agreement allow keeping pets?"},
    )
    assert q_miss.status_code == 200
    assert q_miss.json()["status"] == "abstained"
    assert q_miss.json()["citations"] == []

    # Delete removes vectors from Qdrant too.
    assert client.delete(f"/documents/{doc_id}", headers=ah).status_code == 200
    assert store.count_document_vectors(owner_id=alice_id, document_id=doc_id) == 0


def test_model_dimension_mismatch_fails_loudly():
    from app.retrieval.vector_store import ModelMismatchError, VectorStore

    store = VectorStore(mode="memory", collection_name="mismatch_col")
    store.upsert_document_chunks(
        owner_id="u1",
        document_id="d1",
        chunks=[{"chunk_id": "chunk_001", "chunk_index": 1, "content_hash": "h1"}],
        vectors=[[1.0, 0.0, 0.0, 0.0]],
        model_id="model_a_4d",
    )
    with pytest.raises(ModelMismatchError):
        store.search_document(query_vector=[1.0, 0.0], owner_id="u1", document_id="d1", model_id="model_b_2d")
    store.close()


def test_malformed_llm_provider_response_falls_back_safely(monkeypatch):
    from app.intelligence.llm import LLMAdapter

    adapter = LLMAdapter(provider="gemini")
    monkeypatch.setattr(adapter, "_call_gemini", lambda *_a, **_kw: "NOT JSON AT ALL {{{")
    draft, warning = adapter.answer_question(
        "What is the lock-in period?",
        [{"chunk_id": "chunk_001", "raw_text": "There is a strict 6-month lock-in period."}],
    )
    assert warning is not None
    assert "fallback" in warning.lower()
    assert draft.status == "answered"
    assert "lock-in" in draft.summary.lower()
