"""Day 7 tests: EN/HI numeric preservation, signed PDF URL security, and document-scoped chat history."""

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

from app.intelligence.translator import to_hindi_explanation, verify_translation_numbers  # noqa: E402

FIXTURES = REPO_ROOT / "data" / "fixtures"


@pytest.fixture()
def d7_client(tmp_path: Path):
    db_file = tmp_path / "d7.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    os.environ["STORAGE_LOCAL_ROOT"] = str(tmp_path / "storage")
    os.environ["SECRET_KEY"] = "day7-test-secret"
    os.environ["QDRANT_MODE"] = "memory"
    os.environ["TASK_EAGER"] = "true"
    os.environ["EMBEDDING_PROVIDER"] = "local_hash"
    os.environ["RERANKER_PROVIDER"] = "local"
    os.environ["LLM_PROVIDER"] = "extractive_local"
    os.environ["OCR_PROVIDER"] = "none"

    from app.config import reset_settings_cache
    from app.db import configure_database, get_engine, get_session_factory, init_db
    from app.legal.sources import seed_legal_sources
    from app.main import create_app
    from app.retrieval.embeddings import EmbeddingService, set_embedding_service
    from app.retrieval.vector_store import VectorStore, set_vector_store

    reset_settings_cache()
    configure_database(os.environ["DATABASE_URL"])
    init_db()
    store = VectorStore(mode="memory", collection_name="d7_test_chunks")
    set_embedding_service(EmbeddingService(provider="local_hash", dim=384))
    set_vector_store(store)
    db = get_session_factory()()
    seed_legal_sources(db)
    db.close()

    with TestClient(create_app()) as tc:
        yield tc

    get_engine().dispose()
    store.close()
    set_vector_store(None)
    set_embedding_service(None)


def _auth(client: TestClient, email: str, name: str) -> dict[str, str]:
    r = client.post("/auth/register", json={"email": email, "password": "Password123!", "full_name": name})
    assert r.status_code == 201
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_hindi_explanation_preserves_numbers_and_qualifiers():
    src = "Security deposit is INR 1,80,000 refundable within 30 days after handover."
    hi = to_hindi_explanation(src, context_key="Security Deposit")
    assert verify_translation_numbers(src, hi) is True
    assert "180000" in hi or "1,80,000" in hi
    assert "30" in hi


def test_signed_url_chat_history_isolation_and_language_switch(d7_client: TestClient):
    alice = _auth(d7_client, "alice@d7.local", "Alice")
    bob = _auth(d7_client, "bob@d7.local", "Bob")

    raw_rent = (FIXTURES / "dev_rental_bengaluru.pdf").read_bytes()
    raw_emp = (FIXTURES / "dev_employment_saas.pdf").read_bytes()
    d1 = d7_client.post("/documents", headers=alice, files={"file": ("lease.pdf", raw_rent, "application/pdf")}, data={"doc_type": "rental"}).json()["id"]
    d2 = d7_client.post("/documents", headers=alice, files={"file": ("offer.pdf", raw_emp, "application/pdf")}, data={"doc_type": "employment"}).json()["id"]

    # Signed URL serves PDF to authorized viewer without exposing Bearer JWT.
    signed = d7_client.get(f"/documents/{d1}/signed-url", headers=alice).json()["url"]
    assert d7_client.get(signed).status_code == 200
    assert d7_client.get(f"/documents/{d1}/file").status_code == 401
    assert d7_client.get(f"/documents/{d1}/signed-url", headers=bob).status_code == 404

    # Chat on doc 1 with Hindi switch preserves numbers + original English answer.
    q1 = d7_client.post(f"/documents/{d1}/chat", headers=alice, json={"question": "What is the security deposit and refund timeline?", "language": "hi"})
    assert q1.status_code == 200
    ans = q1.json()
    assert ans["answer_en"] and ans["answer_hi"]
    assert verify_translation_numbers(ans["answer_en"], ans["answer_hi"]) is True

    # Chat history is strictly scoped per document (no cross-document leak!).
    h1 = d7_client.get(f"/documents/{d1}/chat", headers=alice).json()
    h2 = d7_client.get(f"/documents/{d2}/chat", headers=alice).json()
    assert len(h1) == 2
    assert h2 == []
    assert d7_client.get(f"/documents/{d1}/chat", headers=bob).status_code == 404
