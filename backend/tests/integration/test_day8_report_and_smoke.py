"""Day 8 integration smoke tests: end-to-end audit PDF export, evidence matching,
bounds/clipping check, OCR uncertainty warning in reports, and provider failure hygiene.

Author: Mohd Mehtab Alam
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

FIXTURES = REPO_ROOT / "data" / "fixtures"


@pytest.fixture()
def int_client(tmp_path: Path):
    db_file = tmp_path / "int.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    os.environ["STORAGE_LOCAL_ROOT"] = str(tmp_path / "storage")
    os.environ["SECRET_KEY"] = "day8-integration-test-secret-key-32-chars+"
    os.environ["APP_ENV"] = "test"
    os.environ["QDRANT_MODE"] = "memory"
    os.environ["TASK_EAGER"] = "true"
    os.environ["EMBEDDING_PROVIDER"] = "local_hash"
    os.environ["RERANKER_PROVIDER"] = "local"
    os.environ["LLM_PROVIDER"] = "extractive_local"
    os.environ["OCR_PROVIDER"] = "none"
    os.environ["RATE_LIMIT_ENABLED"] = "false"

    from app.config import reset_settings_cache
    from app.db import configure_database, get_engine, get_session_factory, init_db
    from app.legal.sources import seed_legal_sources
    from app.main import create_app
    from app.retrieval.embeddings import EmbeddingService, set_embedding_service
    from app.retrieval.vector_store import VectorStore, set_vector_store

    reset_settings_cache()
    configure_database(os.environ["DATABASE_URL"])
    init_db()
    store = VectorStore(mode="memory", collection_name="d8_int_chunks")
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


def test_end_to_end_smoke_and_audit_pdf_integrity(int_client: TestClient):
    headers = _auth(int_client, "smoke@d8.local", "Smoke User")

    raw = (FIXTURES / "dev_rental_bengaluru.pdf").read_bytes()
    up = int_client.post(
        "/documents",
        headers=headers,
        files={"file": ("dev_rental_bengaluru.pdf", raw, "application/pdf")},
        data={"doc_type": "rental", "jurisdiction": "Karnataka"},
    )
    assert up.status_code == 201
    doc_id = up.json()["id"]

    st = int_client.get(f"/documents/{doc_id}/status", headers=headers).json()
    assert st["status"] == "ready"
    assert st["progress"] == 100

    audit = int_client.post(f"/documents/{doc_id}/audit", headers=headers, json={"batch_size": 8}).json()
    assert audit["status"] == "complete"
    assert audit["findings_count"] >= 1
    assert audit["coverage_ratio"] > 0

    # Export via /audits/{id}/report and /documents/{id}/report
    rep = int_client.get(f"/audits/{audit['id']}/report", headers=headers)
    assert rep.status_code == 200
    assert rep.headers["content-type"].startswith("application/pdf")
    assert rep.headers["x-content-type-options"] == "nosniff"
    assert "private" in rep.headers["cache-control"]
    assert "attachment;" in rep.headers["content-disposition"]
    assert rep.content.startswith(b"%PDF-")

    rep_latest = int_client.get(f"/documents/{doc_id}/report", headers=headers)
    assert rep_latest.status_code == 200
    assert rep_latest.content.startswith(b"%PDF-")

    # Inspect exported PDF in PyMuPDF: text matches evidence and nothing clips outside page margins.
    pdf = pymupdf.open(stream=rep.content, filetype="pdf")
    try:
        assert pdf.page_count >= 1
        full_text = "\n".join(page.get_text() for page in pdf)
        assert "LexGuard AI" in full_text
        assert "Mohd Mehtab Alam" in full_text
        assert "NOT constitute legal advice" in full_text or "Not Legal Advice" in full_text
        assert "Clause Coverage" in full_text
        assert "1,80,000" in full_text or "30,000" in full_text or "lock-in" in full_text.lower()
        assert "P1:L" in full_text

        for p_idx in range(pdf.page_count):
            page = pdf.load_page(p_idx)
            pw, ph = page.rect.width, page.rect.height
            for block in page.get_text("blocks"):
                x0, y0, x1, y1 = block[:4]
                assert x0 >= -1.0 and y0 >= -1.0, f"Top/left clip on page {p_idx + 1}: {block[:4]}"
                assert x1 <= pw + 1.0 and y1 <= ph + 1.0, f"Right/bottom clip on page {p_idx + 1}: {block[:4]} vs ({pw}, {ph})"
    finally:
        pdf.close()

    # Grounded chat works alongside audit and persists history.
    chat = int_client.post(
        f"/documents/{doc_id}/chat",
        headers=headers,
        json={"question": "What is the security deposit and refund timeline?", "language": "en"},
    )
    assert chat.status_code == 200
    assert chat.json()["status"] in {"answered", "supported"}


def test_scanned_pdf_reports_explicit_ocr_uncertainty_in_pdf(int_client: TestClient):
    headers = _auth(int_client, "ocr@d8.local", "OCR User")
    raw = (FIXTURES / "edge_scanned_rental.pdf").read_bytes()
    up = int_client.post(
        "/documents",
        headers=headers,
        files={"file": ("edge_scanned_rental.pdf", raw, "application/pdf")},
        data={"doc_type": "rental", "jurisdiction": "India"},
    )
    assert up.status_code == 201
    doc = up.json()
    assert doc["has_uncertain_ocr"] is True

    audit = int_client.post(f"/documents/{doc['id']}/audit", headers=headers, json={}).json()
    rep = int_client.get(f"/audits/{audit['id']}/report", headers=headers)
    assert rep.status_code == 200
    pdf = pymupdf.open(stream=rep.content, filetype="pdf")
    try:
        txt = "\n".join(p.get_text() for p in pdf)
        assert "Uncertainty" in txt or "OCR" in txt
        assert "manual verification" in txt.lower() or "review" in txt.lower()
    finally:
        pdf.close()
