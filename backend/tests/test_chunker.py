"""Day 2 tests: clause-aware chunking, cross-page exception preservation, overlap, and annotations."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ingestion.chunker import chunk_lines  # noqa: E402
from app.ingestion.ocr import OCRAdapter  # noqa: E402
from app.ingestion.pdf_parser import parse_pdf_bytes  # noqa: E402

FIXTURES = REPO_ROOT / "data" / "fixtures"


def test_cross_page_clause_retains_all_spans_and_exception():
    raw = (FIXTURES / "edge_multipage_clause.pdf").read_bytes()
    parsed = parse_pdf_bytes(raw, ocr_adapter=OCRAdapter(provider="none"))
    chunks = chunk_lines(parsed.lines, max_tokens=220)

    lock_in_chunks = [c for c in chunks if "lock-in period" in c["raw_text"].lower() and "provided that" in c["raw_text"].lower()]
    assert len(lock_in_chunks) == 1, f"Expected single cross-page lock-in chunk, got {[c['raw_text'][:60] for c in chunks]}"

    spans = lock_in_chunks[0]["spans"]
    pages = {s["page"] for s in spans}
    assert pages == {1, 2}, f"Cross-page clause must retain both page spans, got {spans}"
    for s in spans:
        assert s["start_line"] <= s["end_line"]
        assert len(s["bboxes"]) == len(s["line_ids"])


def test_long_clause_splits_with_overlap():
    fake_lines = [
        {
            "line_id": f"p1_l{i}",
            "page": 1,
            "line_number": i,
            "reading_order": i,
            "raw_text": f"Sentence {i} contains standard contractual obligations regarding payment timelines.",
            "bbox": [48.0, 40.0 + i * 14, 520.0, 52.0 + i * 14],
            "page_width": 595.0,
            "page_height": 842.0,
            "is_uncertain": False,
        }
        for i in range(1, 10)
    ]
    chunks = chunk_lines(fake_lines, max_tokens=28, overlap_lines=1)
    assert len(chunks) >= 2
    # Last line of chunk 1 overlaps with first line of chunk 2.
    assert chunks[0]["line_ids"][-1] == chunks[1]["line_ids"][0]


def test_ground_truth_evidence_annotations_resolve_to_real_line_ids():
    ann_path = REPO_ROOT / "evaluation" / "datasets" / "evidence_annotations.jsonl"
    rows = [json.loads(line) for line in ann_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) >= 6
    for row in rows:
        raw = (FIXTURES / row["filename"]).read_bytes()
        parsed = parse_pdf_bytes(raw, ocr_adapter=OCRAdapter(provider="none"))
        real_ids = {ln["line_id"] for ln in parsed.lines}
        for lid in row["ground_truth_line_ids"]:
            assert lid in real_ids, f"Annotated line_id {lid} missing from {row['filename']}"
