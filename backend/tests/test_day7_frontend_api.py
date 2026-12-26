"""Day 7 tests: signed PDF URL security and document-scoped chat history isolation."""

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


def test_signed_url_and_chat_history_isolation(d7_client: TestClient):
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

    # Grounded Q&A returns verified English answer with citations.
    q1 = d7_client.post(f"/documents/{d1}/chat", headers=alice, json={"question": "What is the security deposit and refund timeline?"})
    assert q1.status_code == 200
    ans = q1.json()
    assert ans["status"] == "supported"
    assert ans["answer"]
    assert "1,80,000" in ans["answer"]

    # Chat history is strictly scoped per document (no cross-document leak!).
    h1 = d7_client.get(f"/documents/{d1}/chat", headers=alice).json()
    h2 = d7_client.get(f"/documents/{d2}/chat", headers=alice).json()
    assert len(h1) == 2
    assert h2 == []
    assert d7_client.get(f"/documents/{d1}/chat", headers=bob).status_code == 404
