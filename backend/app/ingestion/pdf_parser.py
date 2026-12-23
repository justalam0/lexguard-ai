"""Safe PDF validator and PyMuPDF line-level extractor with bounding boxes & OCR routing."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pymupdf

from app.config import get_settings
from app.ingestion.ocr import OCRAdapter
from app.ingestion.router import classify_page


class PDFValidationError(ValueError):
    """Raised on empty, oversized, bad-signature, encrypted, over-page-limit, or corrupt PDFs."""


@dataclass
class ParsedDocument:
    page_count: int
    lines: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    ocr_pages_count: int = 0
    has_uncertain_ocr: bool = False


def validate_pdf_bytes(data: bytes, *, max_mb: int | None = None, max_pages: int | None = None) -> int:
    """Validate PDF signature, size, encryption, corruption, and page limit without crashing."""
    settings = get_settings()
    limit_mb = max_mb if max_mb is not None else settings.max_upload_mb
    limit_pages = max_pages if max_pages is not None else settings.max_pdf_pages

    if not data:
        raise PDFValidationError("Uploaded file is empty.")
    if len(data) > limit_mb * 1024 * 1024:
        raise PDFValidationError(f"PDF exceeds maximum size of {limit_mb} MB.")
    if not data[:1024].lstrip().startswith(b"%PDF-"):
        raise PDFValidationError("Invalid file signature: expected a valid PDF document.")

    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise PDFValidationError(f"Corrupt or unreadable PDF file: {exc}") from exc

    try:
        if doc.is_encrypted:
            raise PDFValidationError("Encrypted or password-protected PDFs are not supported.")
        page_count = doc.page_count
        if page_count <= 0:
            raise PDFValidationError("PDF contains zero pages.")
        if page_count > limit_pages:
            raise PDFValidationError(f"PDF has {page_count} pages, exceeding the limit of {limit_pages}.")
        return page_count
    finally:
        doc.close()


def _sort_lines_reading_order(raw_lines: list[dict[str, Any]], page_width: float) -> list[dict[str, Any]]:
    """Multi-column-aware reading order sort (left column top-to-bottom, then right column)."""
    if not raw_lines:
        return []
    mid = page_width * 0.5
    left_col = [ln for ln in raw_lines if ln["bbox"][2] <= mid + 18]
    right_col = [ln for ln in raw_lines if ln["bbox"][0] >= mid - 18]
    if len(left_col) >= 3 and len(right_col) >= 3 and (len(left_col) + len(right_col)) >= 0.7 * len(raw_lines):
        spanning = [ln for ln in raw_lines if ln not in left_col and ln not in right_col]
        top_span = sorted((ln for ln in spanning if ln["bbox"][1] < 110), key=lambda ln: (ln["bbox"][1], ln["bbox"][0]))
        bot_span = sorted((ln for ln in spanning if ln["bbox"][1] >= 110), key=lambda ln: (ln["bbox"][1], ln["bbox"][0]))
        left_col.sort(key=lambda ln: (round(ln["bbox"][1], 1), ln["bbox"][0]))
        right_col.sort(key=lambda ln: (round(ln["bbox"][1], 1), ln["bbox"][0]))
        return top_span + left_col + right_col + bot_span

    return sorted(raw_lines, key=lambda ln: (round(ln["bbox"][1] / 6.0), ln["bbox"][0]))


def parse_pdf_file(path: str | Path, ocr_adapter: OCRAdapter | None = None) -> ParsedDocument:
    return parse_pdf_bytes(Path(path).read_bytes(), ocr_adapter=ocr_adapter)


def parse_pdf_bytes(data: bytes, ocr_adapter: OCRAdapter | None = None) -> ParsedDocument:
    """Extract stable line IDs, page numbers, reading order, and bounding boxes from a PDF."""
    page_count = validate_pdf_bytes(data)
    ocr = ocr_adapter or OCRAdapter()

    parsed = ParsedDocument(page_count=page_count)
    reading_order = 0

    doc = pymupdf.open(stream=data, filetype="pdf")
    try:
        for page_idx in range(page_count):
            page = doc.load_page(page_idx)
            page_num = page_idx + 1
            page_width = float(page.rect.width)
            page_height = float(page.rect.height)

            decision = classify_page(page, page_num)
            if decision.kind == "empty":
                parsed.warnings.append(f"Page {page_num} appears empty.")
                continue

            page_lines: list[dict[str, Any]] = []
            if decision.needs_ocr:
                parsed.ocr_pages_count += 1
                ocr_results, ocr_warnings = ocr.ocr_page(page)
                parsed.warnings.extend(ocr_warnings)
                if ocr_results:
                    for block_idx, item in enumerate(ocr_results):
                        if item.is_uncertain:
                            parsed.has_uncertain_ocr = True
                        page_lines.append(
                            {
                                "raw_text": item.text,
                                "bbox": item.bbox_pdf,
                                "block_number": block_idx,
                                "source_kind": "ocr",
                                "ocr_confidence": item.confidence,
                                "is_uncertain": item.is_uncertain,
                            }
                        )
                else:
                    parsed.has_uncertain_ocr = True
                    page_lines.append(
                        {
                            "raw_text": (
                                f"[SCANNED PAGE {page_num}: OCR text unavailable or unreadable — manual review required]"
                            ),
                            "bbox": [0.0, 0.0, round(page_width, 2), round(page_height, 2)],
                            "block_number": 0,
                            "source_kind": "ocr",
                            "ocr_confidence": 0.0,
                            "is_uncertain": True,
                        }
                    )
            else:
                text_dict = page.get_text("dict")
                for block in text_dict.get("blocks", []):
                    if block.get("type") != 0:
                        continue
                    block_no = int(block.get("number", 0))
                    for line in block.get("lines", []):
                        raw_text = "".join(span.get("text", "") for span in line.get("spans", [])).strip()
                        if not raw_text:
                            continue
                        bbox = [round(float(v), 2) for v in line.get("bbox", [0.0, 0.0, 0.0, 0.0])]
                        page_lines.append(
                            {
                                "raw_text": raw_text,
                                "bbox": bbox,
                                "block_number": block_no,
                                "source_kind": "digital",
                                "ocr_confidence": None,
                                "is_uncertain": False,
                            }
                        )

            ordered = _sort_lines_reading_order(page_lines, page_width)
            for line_num, entry in enumerate(ordered, start=1):
                reading_order += 1
                parsed.lines.append(
                    {
                        "line_id": f"p{page_num}_l{line_num}",
                        "page": page_num,
                        "line_number": line_num,
                        "reading_order": reading_order,
                        "block_number": entry["block_number"],
                        "raw_text": entry["raw_text"],
                        "bbox": entry["bbox"],
                        "page_width": round(page_width, 2),
                        "page_height": round(page_height, 2),
                        "source_kind": entry["source_kind"],
                        "ocr_confidence": entry["ocr_confidence"],
                        "is_uncertain": entry["is_uncertain"],
                    }
                )
    finally:
        doc.close()

    return parsed
