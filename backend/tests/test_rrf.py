"""Day 4 tests: RRF hand math, ties, deduplication, empty inputs, legal tokenizer, BM25, reranker,
exception-neighbor expansion, and scoped fallback on dense retrieval errors.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.retrieval.bm25 import bm25_search  # noqa: E402
from app.retrieval.hybrid import reciprocal_rank_fusion  # noqa: E402
from app.retrieval.reranker import RerankerService  # noqa: E402
from app.retrieval.tokenizer import extract_numbers_and_currencies, tokenize_legal  # noqa: E402

FIXTURES = REPO_ROOT / "data" / "fixtures"


def test_rrf_matches_hand_calculation():
    dense = [
        {"chunk_id": "A", "score": 0.9, "source": "dense"},
        {"chunk_id": "B", "score": 0.8, "source": "dense"},
        {"chunk_id": "C", "score": 0.7, "source": "dense"},
    ]
    bm25 = [
        {"chunk_id": "B", "score": 12.0, "source": "bm25"},
        {"chunk_id": "D", "score": 9.0, "source": "bm25"},
        {"chunk_id": "A", "score": 5.0, "source": "bm25"},
    ]
    fused = reciprocal_rank_fusion([dense, bm25], k=60, top_n=10)
    by_id = {x["chunk_id"]: x for x in fused}

    assert abs(by_id["A"]["score"] - (1 / 61 + 1 / 63)) < 1e-7
    assert abs(by_id["B"]["score"] - (1 / 62 + 1 / 61)) < 1e-7
    assert abs(by_id["C"]["score"] - (1 / 63)) < 1e-7
    assert abs(by_id["D"]["score"] - (1 / 62)) < 1e-7
    assert fused[0]["chunk_id"] == "B"
    assert fused[1]["chunk_id"] == "A"
    assert by_id["B"]["sources"] == ["bm25", "dense"]


def test_rrf_ties_dedup_and_empty():
    # Equal score tie breaks deterministically by best_rank then chunk_id.
    l1 = [{"chunk_id": "Z", "source": "dense"}]
    l2 = [{"chunk_id": "A", "source": "bm25"}]
    tied = reciprocal_rank_fusion([l1, l2], k=60, top_n=5)
    assert [x["chunk_id"] for x in tied] == ["A", "Z"]

    # Duplicate ID within a single ranking counted only once.
    dup = [{"chunk_id": "X", "source": "dense"}, {"chunk_id": "X", "source": "dense"}, {"chunk_id": "Y", "source": "dense"}]
    deduped = reciprocal_rank_fusion([dup], k=60, top_n=5)
    assert abs(deduped[0]["score"] - (1 / 61)) < 1e-7
    assert abs(deduped[1]["score"] - (1 / 62)) < 1e-7

    # Empty lists handled cleanly.
    assert reciprocal_rank_fusion([], k=60) == []
    assert reciprocal_rank_fusion([[], []], k=60) == []

    with pytest.raises(ValueError):
        reciprocal_rank_fusion(l1, k=0)


def test_legal_tokenizer_and_bm25_exact_clause_match():
    toks = tokenize_legal("Clause 4.2(b): Tenant shall pay ₹1,50,000 and 12% penalty without notice.")
    assert "4.2(b)" in toks
    assert "inr_150000" in toks
    assert "150000" in toks
    assert "12%" in toks
    assert "without" in toks

    nums = extract_numbers_and_currencies("Deposit Rs. 3,20,000 for 10 months with 15% increase")
    assert "320000" in nums and "10month" in nums and "15%" in nums

    chunks = [
        {"chunk_id": "c1", "raw_text": "Clause 1.1 Monthly rent is INR 30,000 payable on the 5th.", "search_text": "Clause 1.1 Monthly rent is INR 30,000 payable on the 5th."},
        {"chunk_id": "c2", "raw_text": "Clause 4.2(b) Penalty of ₹1,50,000 applies for early termination.", "search_text": "Clause 4.2(b) Penalty of ₹1,50,000 applies for early termination."},
    ]
    hits = bm25_search("Clause 4.2(b) 150000 penalty", chunks, top_k=5)
    assert hits and hits[0]["chunk_id"] == "c2"


def test_hybrid_rerank_chat_and_dense_fallback(tmp_path: Path):
    db_file = tmp_path / "d4.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    os.environ["STORAGE_LOCAL_ROOT"] = str(tmp_path / "storage")
    os.environ["SECRET_KEY"] = "day4-test-secret"
    os.environ["QDRANT_MODE"] = "memory"
    os.environ["EMBEDDING_PROVIDER"] = "local_hash"
    os.environ["RERANKER_PROVIDER"] = "local"
    os.environ["LLM_PROVIDER"] = "extractive_local"
    os.environ["OCR_PROVIDER"] = "none"

    from app.config import reset_settings_cache
    from app.db import configure_database, get_engine, get_session_factory, init_db
    from app.main import create_app
    from app.retrieval.embeddings import EmbeddingService, set_embedding_service
    from app.retrieval.pipeline import retrieve_evidence
    from app.retrieval.reranker import RerankerService, set_reranker_service
    from app.retrieval.vector_store import VectorStore, set_vector_store

    reset_settings_cache()
    configure_database(os.environ["DATABASE_URL"])
    init_db()
    emb = EmbeddingService(provider="local_hash", dim=384)
    store = VectorStore(mode="memory", collection_name="d4_test_chunks")
    rr = RerankerService(provider="local")
    set_embedding_service(emb)
    set_vector_store(store)
    set_reranker_service(rr)

    with TestClient(create_app()) as client:
        alice = client.post("/auth/register", json={"email": "a@d4.local", "password": "Password123!", "full_name": "Alice"}).json()
        ah = {"Authorization": f"Bearer {alice['access_token']}"}
        raw = (FIXTURES / "dev_rental_bengaluru.pdf").read_bytes()
        up = client.post("/documents", headers=ah, files={"file": ("lease.pdf", raw, "application/pdf")})
        assert up.status_code == 201
        doc_id = up.json()["id"]

        # Default hybrid_rerank mode returns grounded answer with RRF + rerank telemetry.
        resp = client.post(
            f"/documents/{doc_id}/chat",
            headers=ah,
            json={"question": "What is the security deposit and refund timeline?", "retrieval_mode": "hybrid_rerank"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "supported"
        assert body["meta"]["mode"] == "hybrid_rerank"
        assert body["meta"]["rrf_k"] == 60
        assert body["meta"]["reranker_model"] == "local_lexical_cross_v1"

        # If vector store raises an unexpected error, pipeline falls back safely to scoped BM25!
        class _BrokenStore(VectorStore):
            def search_document(self, **_kwargs):
                raise RuntimeError("qdrant down")

        db = get_session_factory()()
        try:
            res, meta = retrieve_evidence(
                db,
                query="lock-in period",
                owner_id=alice["user"]["id"],
                document_id=doc_id,
                mode="hybrid_rerank",
                embedder=emb,
                vector_store=_BrokenStore(mode="memory"),
                reranker=rr,
            )
            assert len(res) >= 1
            assert any("falling back" in w.lower() for w in meta["warnings"])
        finally:
            db.close()

    get_engine().dispose()
    store.close()
    set_vector_store(None)
    set_embedding_service(None)
    set_reranker_service(None)
