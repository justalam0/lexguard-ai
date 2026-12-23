"""Generate Day 2 edge-case PDF fixtures and ground-truth line-ID evidence annotations.

Creates:
- edge_multipage_clause.pdf (clause + exception spanning page 1 -> page 2)
- edge_two_column.pdf (two-column layout for reading-order verification)
- edge_scanned_rental.pdf (image-only PDF for OCR routing & uncertainty test)
- edge_empty.pdf (blank page)
- edge_corrupt.pdf (malformed PDF bytes)
- evaluation/datasets/evidence_annotations.jsonl (actual line IDs from parsed dev/test fixtures)

Author: Mohd Mehtab Alam
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pymupdf

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = REPO_ROOT / "data" / "fixtures"
EVAL_DIR = REPO_ROOT / "evaluation" / "datasets"
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.ingestion.ocr import OCRAdapter  # noqa: E402
from app.ingestion.pdf_parser import parse_pdf_file  # noqa: E402


def _create_multipage_clause(path: Path) -> None:
    doc = pymupdf.open()
    p1 = doc.new_page(width=595, height=842)
    lines_p1 = [
        "LEAVE AND LICENSE AGREEMENT — PUNE (SYNTHETIC EDGE FIXTURE)",
        "1. Monthly Rent",
        "Monthly license fee is INR 24,000 payable on the 5th of every month.",
        "2. Security Deposit",
        "Tenant pays INR 50,000 refundable within 45 days after peaceful handover.",
        "3. Lock-in Period",
        "Both parties agree to a lock-in period of 6 months during which neither party",
        "may ordinarily terminate this agreement except as stated on the next page.",
    ]
    y = 60
    for ln in lines_p1:
        p1.insert_text((48, y), ln, fontsize=10)
        y += 18

    p2 = doc.new_page(width=595, height=842)
    lines_p2 = [
        "Provided that in case of a verified job transfer more than 150 km outside Pune,",
        "the Tenant may terminate early by paying 1 month rent instead of remaining months.",
        "4. Permitted Use",
        "The premises shall be used strictly for residential purposes only.",
    ]
    y = 60
    for ln in lines_p2:
        p2.insert_text((48, y), ln, fontsize=10)
        y += 18
    path.write_bytes(doc.tobytes())
    doc.close()


def _create_two_column(path: Path) -> None:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((48, 42), "TWO-COLUMN LEASE ADDENDUM (SYNTHETIC)", fontsize=11)
    left = [
        "1. Maintenance Charges",
        "Tenant pays INR 3,500 monthly",
        "for society maintenance.",
        "2. Utility Settlement",
        "Electricity and water charges",
        "are paid directly by Tenant.",
    ]
    right = [
        "3. Lock-in Obligation",
        "Lock-in period of 11 months",
        "applies from start date.",
        "4. Deposit Refund",
        "Refund within 30 days after",
        "key handover.",
    ]
    y = 90
    for ln in left:
        page.insert_text((48, y), ln, fontsize=10)
        y += 18
    y = 90
    for ln in right:
        page.insert_text((320, y), ln, fontsize=10)
        y += 18
    path.write_bytes(doc.tobytes())
    doc.close()


def _create_scanned_pdf(path: Path) -> None:
    src = pymupdf.open()
    sp = src.new_page(width=595, height=842)
    sp.insert_text((50, 80), "SCANNED RENTAL NOTICE (SYNTHETIC)", fontsize=14)
    sp.insert_text((50, 120), "Security deposit: Rs. 90,000.", fontsize=12)
    sp.insert_text((50, 150), "Lock-in period: 6 months.", fontsize=12)
    pix = sp.get_pixmap(dpi=150)
    src.close()

    out = pymupdf.open()
    op = out.new_page(width=595, height=842)
    op.insert_image(pymupdf.Rect(0, 0, 595, 842), pixmap=pix)
    path.write_bytes(out.tobytes())
    out.close()


def _create_empty_pdf(path: Path) -> None:
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    path.write_bytes(doc.tobytes())
    doc.close()


def _find_line_ids(pdf_path: Path, keyword: str) -> list[str]:
    parsed = parse_pdf_file(pdf_path, ocr_adapter=OCRAdapter(provider="none"))
    kw = keyword.lower()
    return [ln["line_id"] for ln in parsed.lines if kw in ln["raw_text"].lower()]


def main() -> None:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)

    _create_multipage_clause(FIXTURES_DIR / "edge_multipage_clause.pdf")
    _create_two_column(FIXTURES_DIR / "edge_two_column.pdf")
    _create_scanned_pdf(FIXTURES_DIR / "edge_scanned_rental.pdf")
    _create_empty_pdf(FIXTURES_DIR / "edge_empty.pdf")
    (FIXTURES_DIR / "edge_corrupt.pdf").write_bytes(b"%PDF-1.4\n%%%CORRUPT_CONTENT%%%")

    # Ground-truth evidence annotations tied directly to real extracted line IDs.
    targets = [
        ("dev_q1", "dev", "dev_rental_bengaluru.pdf", "security deposit"),
        ("dev_q3", "dev", "dev_employment_saas.pdf", "notice period"),
        ("dev_q4", "dev", "dev_insurance_health.pdf", "room rent"),
        ("test_q1", "test", "test_rental_mumbai.pdf", "lock-in"),
        ("test_q3", "test", "test_employment_fintech.pdf", "open-source"),
        ("test_q4", "test", "test_insurance_senior.pdf", "co-pay"),
    ]
    rows = []
    for qid, split, fname, kw in targets:
        line_ids = _find_line_ids(FIXTURES_DIR / fname, kw)
        assert line_ids, f"Missing keyword '{kw}' in {fname}"
        rows.append(
            {
                "question_id": qid,
                "split": split,
                "filename": fname,
                "keyword": kw,
                "ground_truth_line_ids": line_ids,
            }
        )
    out = EVAL_DIR / "evidence_annotations.jsonl"
    out.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    print(f"Generated 5 Day-2 edge fixtures + {len(rows)} line-ID annotations.")


if __name__ == "__main__":
    main()
