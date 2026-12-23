"""Day 2 tests: page router (digital/scanned/empty) and OCR uncertainty marking."""

from __future__ import annotations

import sys
from pathlib import Path

import pymupdf

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ingestion.ocr import OCRAdapter, OCRLineResult  # noqa: E402
from app.ingestion.pdf_parser import parse_pdf_bytes  # noqa: E402
from app.ingestion.router import classify_page  # noqa: E402

FIXTURES = REPO_ROOT / "data" / "fixtures"


def test_router_distinguishes_digital_scanned_and_empty():
    d_dig = pymupdf.open(FIXTURES / "dev_rental_bengaluru.pdf")
    assert classify_page(d_dig[0], 1).needs_ocr is False
    assert classify_page(d_dig[0], 1).kind == "digital"
    d_dig.close()

    d_scan = pymupdf.open(FIXTURES / "edge_scanned_rental.pdf")
    assert classify_page(d_scan[0], 1).needs_ocr is True
    assert classify_page(d_scan[0], 1).kind == "scanned"
    d_scan.close()

    d_empty = pymupdf.open(FIXTURES / "edge_empty.pdf")
    assert classify_page(d_empty[0], 1).needs_ocr is False
    assert classify_page(d_empty[0], 1).kind == "empty"
    d_empty.close()


def test_scanned_pdf_marked_uncertain_when_ocr_unavailable():
    raw = (FIXTURES / "edge_scanned_rental.pdf").read_bytes()
    parsed = parse_pdf_bytes(raw, ocr_adapter=OCRAdapter(provider="none"))
    assert parsed.ocr_pages_count == 1
    assert parsed.has_uncertain_ocr is True
    assert parsed.lines[0]["source_kind"] == "ocr"
    assert parsed.lines[0]["is_uncertain"] is True
    assert any("uncertain" in w.lower() for w in parsed.warnings)


class _LowConfidenceStubOCR(OCRAdapter):
    def ocr_page(self, page, dpi: int = 200):
        return (
            [
                OCRLineResult(text="Security deposit Rs. 90,000", bbox_pdf=[50.0, 100.0, 300.0, 118.0], confidence=0.42, is_uncertain=True),
                OCRLineResult(text="Lock-in period 6 months", bbox_pdf=[50.0, 130.0, 260.0, 148.0], confidence=0.91, is_uncertain=False),
            ],
            ["Low-confidence OCR line detected."],
        )


def test_low_confidence_ocr_records_coords_and_flags_uncertainty():
    raw = (FIXTURES / "edge_scanned_rental.pdf").read_bytes()
    parsed = parse_pdf_bytes(raw, ocr_adapter=_LowConfidenceStubOCR(provider="none"))
    assert parsed.ocr_pages_count == 1
    assert parsed.has_uncertain_ocr is True
    assert len(parsed.lines) == 2
    assert parsed.lines[0]["ocr_confidence"] == 0.42
    assert parsed.lines[0]["is_uncertain"] is True
    assert parsed.lines[1]["ocr_confidence"] == 0.91
    assert parsed.lines[1]["is_uncertain"] is False
    assert parsed.lines[0]["bbox"] == [50.0, 100.0, 300.0, 118.0]
