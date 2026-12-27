"""Day 6 tests: async job lifecycle, idempotency/duplicate jobs, not-ready 409 guard,
citations API, versioned official policy filtering, manual review workflow, and employment/insurance policy compare.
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

FIXTURES = REPO_ROOT / "data" / "fixtures"


@pytest.fixture()
def d6_env(tmp_path: Path):
    db_file = tmp_path / "d6.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    os.environ["STORAGE_LOCAL_ROOT"] = str(tmp_path / "storage")
    os.environ["SECRET_KEY"] = "day6-test-secret"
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
    store = VectorStore(mode="memory", collection_name="d6_test_chunks")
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


def _register(client: TestClient, email: str, name: str) -> tuple[str, dict[str, str]]:
    r = client.post("/auth/register", json={"email": email, "password": "Password123!", "full_name": name})
    assert r.status_code == 201, r.text
    return r.json()["user"]["id"], {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_workflow_idempotency_not_ready_guard_and_citations(d6_env: TestClient):
    from app.db import get_session_factory
    from app.models.entities import Document
    from app.workers.tasks import execute_audit_pipeline, execute_ingest_pipeline

    alice_id, ah = _register(d6_env, "alice@d6.local", "Alice")
    _bob_id, bh = _register(d6_env, "bob@d6.local", "Bob")

    raw = (FIXTURES / "test_employment_fintech.pdf").read_bytes()
    up = d6_env.post("/documents", headers=ah, files={"file": ("offer.pdf", raw, "application/pdf")}, data={"doc_type": "employment"})
    assert up.status_code == 201, up.text
    doc_id = up.json()["id"]
    assert up.json()["status"] == "ready"
    assert up.json()["progress"] == 100
    assert up.json()["job_id"]

    # Duplicate ingest job on ready document is idempotent (skipped).
    dup_ing = execute_ingest_pipeline(doc_id, alice_id, force=False)
    assert dup_ing.get("skipped") is True

    # Status endpoint works and rejects cross-user access.
    st = d6_env.get(f"/documents/{doc_id}/status", headers=ah)
    assert st.status_code == 200 and st.json()["status"] == "ready"
    assert d6_env.get(f"/documents/{doc_id}/status", headers=bh).status_code == 404

    # Not-ready document rejects chat/audit with 409.
    db = get_session_factory()()
    doc = db.get(Document, doc_id)
    doc.status = "parsing"
    db.commit()
    db.close()
    assert d6_env.post(f"/documents/{doc_id}/chat", headers=ah, json={"question": "notice period"}).status_code == 409
    assert d6_env.post(f"/documents/{doc_id}/audit", headers=ah).status_code == 409

    # Retry restores ready state cleanly.
    retry = d6_env.post(f"/documents/{doc_id}/retry", headers=ah)
    assert retry.status_code == 200 and retry.json()["status"] == "ready"

    # Full audit completes and attaches Indian Contract Act §27 reference for non-compete.
    aud = d6_env.post(f"/documents/{doc_id}/audit", headers=ah).json()
    assert aud["status"] == "complete"
    nc = [f for f in aud["findings"] if f["rule_id"] == "emp_non_compete"]
    assert len(nc) == 1
    assert nc[0]["policy_comparison"]["applicability_status"] == "matched"
    assert nc[0]["policy_comparison"]["references"][0]["source_key"] == "ica_1872_s27_non_compete"

    # Duplicate audit job is idempotent (skipped, zero duplicate findings).
    dup_aud = execute_audit_pipeline(doc_id, alice_id, aud["id"])
    assert dup_aud.get("skipped") is True
    assert len(d6_env.get(f"/audits/{aud['id']}", headers=ah).json()["findings"]) == aud["findings_count"]

    # Citation endpoint resolves for owner and returns 404 for Bob.
    cit_id = aud["findings"][0]["citation_ids"][0]
    assert d6_env.get(f"/citations/{cit_id}", headers=ah).status_code == 200
    assert d6_env.get(f"/citations/{cit_id}", headers=bh).status_code == 404


def test_policy_version_filter_superseded_and_contract_only_fallback(d6_env: TestClient):
    _alice_id, ah = _register(d6_env, "ins@d6.local", "Ins User")

    # Insurance fixture matches verified IRDAI 2024.05 and excludes superseded 2020.01!
    raw = (FIXTURES / "test_insurance_senior.pdf").read_bytes()
    up = d6_env.post("/documents", headers=ah, files={"file": ("health.pdf", raw, "application/pdf")}, data={"doc_type": "insurance"})
    doc_id = up.json()["id"]
    aud = d6_env.post(f"/documents/{doc_id}/audit", headers=ah).json()
    ped = [f for f in aud["findings"] if f["rule_id"] == "ins_waiting_period"]
    assert len(ped) == 1
    refs = ped[0]["policy_comparison"]["references"]
    assert refs and all(r["validity_status"] == "verified" for r in refs)
    assert all(r["version"] != "2020.01" for r in refs)

    # Policy compare endpoint separates contract evidence vs official sources + includes disclaimer.
    cmp_res = d6_env.post(f"/documents/{doc_id}/policy-compare", headers=ah, json={"jurisdiction": "India"})
    assert cmp_res.status_code == 200
    body = cmp_res.json()
    assert "NOT verified current legal advice" in body["disclaimer"]
    assert any(c["applicability_status"] == "contract_only_fallback" for c in body["comparisons"])

    # Non-admin users MUST be denied (403) when trying to mutate the shared global policy KB.
    unknown_list = d6_env.get("/policy/sources", params={"validity_status": "unknown"}).json()
    assert len(unknown_list) >= 1
    sid = unknown_list[0]["id"]
    denied = d6_env.post(f"/policy/sources/{sid}/review", headers=ah, json={"validity_status": "verified", "review_notes": "Attempt"})
    assert denied.status_code == 403

    # Admin user can complete the manual review workflow cleanly.
    from app.db import get_session_factory
    from app.models.entities import User
    from sqlalchemy import select

    db = get_session_factory()()
    u = db.execute(select(User).where(User.email == "ins@d6.local")).scalar_one()
    u.role = "admin"
    db.commit()
    db.close()

    rev = d6_env.post(f"/policy/sources/{sid}/review", headers=ah, json={"validity_status": "verified", "review_notes": "Checked portal"})
    assert rev.status_code == 200 and rev.json()["validity_status"] == "verified"
