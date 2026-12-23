"""Day 2 tests: PDF validation, PyMuPDF line extraction, bounding boxes, two-column order, and empty/corrupt handling."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ingestion.ocr import OCRAdapter  # noqa: E402
from app.ingestion.pdf_parser import PDFValidationError, parse_pdf_bytes, validate_pdf_bytes  # noqa: E402

FIXTURES = REPO_ROOT / "data" / "fixtures"


def test_digital_pdf_lines_map_to_real_page_and_bbox():
    raw = (FIXTURES / "dev_rental_bengaluru.pdf").read_bytes()
    parsed = parse_pdf_bytes(raw, ocr_adapter=OCRAdapter(provider="none"))
    assert parsed.page_count == 1
    assert len(parsed.lines) >= 4
    for ln in parsed.lines:
        assert ln["line_id"].startswith(f"p{ln['page']}_l")
        x0, y0, x1, y1 = ln["bbox"]
        assert 0 <= x0 < x1 <= ln["page_width"] + 5
        assert 0 <= y0 < y1 <= ln["page_height"] + 5
        assert ln["source_kind"] == "digital"


def test_two_column_reading_order_left_then_right():
    raw = (FIXTURES / "edge_two_column.pdf").read_bytes()
    parsed = parse_pdf_bytes(raw, ocr_adapter=OCRAdapter(provider="none"))
    text = "\n".join(ln["raw_text"] for ln in parsed.lines)
    assert text.index("Utility Settlement") < text.index("Lock-in Obligation")


def test_empty_pdf_warns_safely():
    raw = (FIXTURES / "edge_empty.pdf").read_bytes()
    parsed = parse_pdf_bytes(raw, ocr_adapter=OCRAdapter(provider="none"))
    assert parsed.page_count == 1
    assert parsed.lines == []
    assert any("empty" in w.lower() for w in parsed.warnings)


def test_corrupt_bad_signature_and_page_limit_rejected():
    with pytest.raises(PDFValidationError):
        validate_pdf_bytes(b"")
    with pytest.raises(PDFValidationError):
        validate_pdf_bytes(b"NOT_A_PDF")
    with pytest.raises(PDFValidationError):
        validate_pdf_bytes((FIXTURES / "edge_corrupt.pdf").read_bytes())

    # Over page-limit rejection
    big = pymupdf.open()
    for _ in range(4):
        big.new_page()
    raw_big = big.tobytes()
    big.close()
    with pytest.raises(PDFValidationError, match="exceeding"):
        validate_pdf_bytes(raw_big, max_pages=2)


def test_encrypted_pdf_rejected_without_crash():
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 50), "Secret contract")
    raw_enc = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret123", owner_pw="owner123")
    doc.close()
    with pytest.raises(PDFValidationError, match="[Ee]ncrypted"):
        validate_pdf_bytes(raw_enc)


def test_upload_persists_lines_and_chunks_with_owner_isolation(tmp_path: Path):
    db_file = tmp_path / "day2_api.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    os.environ["STORAGE_LOCAL_ROOT"] = str(tmp_path / "storage")
    os.environ["SECRET_KEY"] = "day2-test-secret"
    os.environ["OCR_PROVIDER"] = "none"
    os.environ["QDRANT_MODE"] = "memory"

    from app.config import reset_settings_cache
    from app.db import configure_database, get_engine, init_db
    from app.main import create_app
    from app.retrieval.vector_store import VectorStore, set_vector_store

    reset_settings_cache()
    configure_database(os.environ["DATABASE_URL"])
    init_db()
    store = VectorStore(mode="memory", collection_name="day2_test_chunks")
    set_vector_store(store)

    with TestClient(create_app()) as client:
        alice = client.post("/auth/register", json={"email": "a@d2.local", "password": "Password123!", "full_name": "Alice"}).json()
        bob = client.post("/auth/register", json={"email": "b@d2.local", "password": "Password123!", "full_name": "Bob"}).json()
        ah = {"Authorization": f"Bearer {alice['access_token']}"}
        bh = {"Authorization": f"Bearer {bob['access_token']}"}

        pdf_bytes = (FIXTURES / "edge_multipage_clause.pdf").read_bytes()
        up = client.post("/documents", headers=ah, files={"file": ("multi.pdf", pdf_bytes, "application/pdf")})
        assert up.status_code == 201, up.text
        doc_id = up.json()["id"]
        assert up.json()["status"] == "indexed"
        assert up.json()["page_count"] == 2
        assert up.json()["line_count"] >= 8
        assert up.json()["chunk_count"] >= 2

        lines = client.get(f"/documents/{doc_id}/lines", headers=ah).json()
        chunks = client.get(f"/documents/{doc_id}/chunks", headers=ah).json()
        assert len(lines) == up.json()["line_count"]
        assert len(chunks) == up.json()["chunk_count"]

        # Bob must get 404 on Alice's lines and chunks too!
        assert client.get(f"/documents/{doc_id}/lines", headers=bh).status_code == 404
        assert client.get(f"/documents/{doc_id}/chunks", headers=bh).status_code == 404

    get_engine().dispose()
    store.close()
    set_vector_store(None)
