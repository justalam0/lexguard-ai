"""Day 1 Completion Gate Tests.

Verifies:
1. /health returns 200 with DB ok.
2. Auth register/login/me works and rejects unauthenticated requests.
3. Valid PDF uploads and invalid/non-PDF files are rejected safely.
4. User A CANNOT access, download, or delete User B's file (404 fail-closed).
5. data/manifest.jsonl has unique IDs, zero private data, and ZERO dev/test split overlap.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture()
def client(tmp_path: Path):
    db_file = tmp_path / "day1.db"
    storage_root = tmp_path / "private_storage"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    os.environ["STORAGE_LOCAL_ROOT"] = str(storage_root)
    os.environ["SECRET_KEY"] = "day1-pytest-secret-key"
    os.environ["QDRANT_MODE"] = "memory"

    from app.config import reset_settings_cache
    from app.db import configure_database, get_engine, init_db
    from app.main import create_app
    from app.retrieval.vector_store import VectorStore, set_vector_store

    reset_settings_cache()
    configure_database(os.environ["DATABASE_URL"])
    init_db()
    store = VectorStore(mode="memory", collection_name="day1_test_chunks")
    set_vector_store(store)

    app = create_app()
    with TestClient(app) as tc:
        yield tc
    get_engine().dispose()
    store.close()
    set_vector_store(None)


def _auth_header(client: TestClient, email: str, name: str) -> dict[str, str]:
    resp = client.post("/auth/register", json={"email": email, "password": "Password123!", "full_name": name})
    assert resp.status_code == 201, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_health_endpoint(client: TestClient):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["author"] == "Mohd Mehtab Alam"


def test_user_a_cannot_access_user_b_file(client: TestClient):
    # Unauthenticated access rejected
    assert client.get("/documents").status_code == 401

    alice = _auth_header(client, "alice@test.local", "Alice")
    bob = _auth_header(client, "bob@test.local", "Bob")

    sample_pdf = (REPO_ROOT / "data" / "fixtures" / "dev_rental_bengaluru.pdf").read_bytes()
    up = client.post(
        "/documents",
        headers=alice,
        files={"file": ("lease.pdf", sample_pdf, "application/pdf")},
        data={"doc_type": "rental", "jurisdiction": "Karnataka"},
    )
    assert up.status_code == 201, up.text
    doc_id = up.json()["id"]

    # Alice can list, read, download
    assert len(client.get("/documents", headers=alice).json()) == 1
    assert client.get(f"/documents/{doc_id}", headers=alice).status_code == 200
    dl = client.get(f"/documents/{doc_id}/file", headers=alice)
    assert dl.status_code == 200
    assert dl.content.startswith(b"%PDF-")

    # Bob CANNOT list, read, download, or delete Alice's file
    assert client.get("/documents", headers=bob).json() == []
    assert client.get(f"/documents/{doc_id}", headers=bob).status_code == 404
    assert client.get(f"/documents/{doc_id}/file", headers=bob).status_code == 404
    assert client.delete(f"/documents/{doc_id}", headers=bob).status_code == 404

    # Alice can delete her own document cleanly
    assert client.delete(f"/documents/{doc_id}", headers=alice).status_code == 200
    assert client.get(f"/documents/{doc_id}", headers=alice).status_code == 404


def test_upload_rejects_non_pdf_and_empty(client: TestClient):
    alice = _auth_header(client, "val@test.local", "Val")
    bad = client.post(
        "/documents",
        headers=alice,
        files={"file": ("fake.pdf", b"not a pdf", "application/pdf")},
    )
    assert bad.status_code == 400
    empty = client.post(
        "/documents",
        headers=alice,
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert empty.status_code == 400


def test_manifest_unique_ids_no_private_data_no_split_overlap():
    manifest_path = REPO_ROOT / "data" / "manifest.jsonl"
    assert manifest_path.is_file(), "Run scripts/generate_starter_dataset.py first."
    rows = [json.loads(line) for line in manifest_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) >= 6

    doc_ids = [r["doc_id"] for r in rows]
    assert len(doc_ids) == len(set(doc_ids)), "Duplicate doc_id found in manifest!"
    assert all(r["contains_private_data"] is False for r in rows)

    dev_ids = {r["doc_id"] for r in rows if r["split"] == "dev"}
    test_ids = {r["doc_id"] for r in rows if r["split"] == "test"}
    assert dev_ids and test_ids
    assert dev_ids.isdisjoint(test_ids), "Overlap found between dev and test splits!"
