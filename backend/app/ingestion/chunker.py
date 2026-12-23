"""Clause-aware chunker preserving numbering, headings, overlap, multi-page spans, and exceptions."""

from __future__ import annotations

import hashlib
import re
from typing import Any

_CLAUSE_START_RE = re.compile(
    r"^\s*(?:(?:Section|Clause|Article|Schedule)\s+(\d+(?:\.\d+)*(?:\([a-z0-9]+\))?)|(\d+(?:\.\d+)+|\d+\.)(?:\s+|$))",
    re.IGNORECASE,
)
_EXCEPTION_RE = re.compile(
    r"^\s*(provided\s+that|except\s+that|however|notwithstanding|subject\s+to|save\s+as|unless\b)",
    re.IGNORECASE,
)


def _estimate_tokens(text: str) -> int:
    return max(1, len((text or "").split()))


def _detect_heading_and_number(text: str) -> tuple[str | None, str | None]:
    stripped = (text or "").strip()
    if not stripped:
        return None, None
    m_clause = _CLAUSE_START_RE.match(stripped)
    if m_clause:
        num = (m_clause.group(1) or m_clause.group(2) or "").rstrip(".")
        heading = stripped if len(stripped) <= 105 else stripped[:90]
        return num or None, heading
    if stripped.isupper() and 5 <= len(stripped) <= 80:
        return None, stripped
    return None, None


def _build_spans(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group lines by page into exact source spans with bounding boxes and page dimensions."""
    by_page: dict[int, list[dict[str, Any]]] = {}
    for ln in lines:
        by_page.setdefault(int(ln["page"]), []).append(ln)

    spans: list[dict[str, Any]] = []
    for page in sorted(by_page.keys()):
        p_lines = sorted(by_page[page], key=lambda item: int(item["line_number"]))
        spans.append(
            {
                "page": page,
                "start_line": int(p_lines[0]["line_number"]),
                "end_line": int(p_lines[-1]["line_number"]),
                "line_ids": [ln["line_id"] for ln in p_lines],
                "bboxes": [ln.get("bbox", []) for ln in p_lines],
                "page_width": float(p_lines[0].get("page_width", 595.0)),
                "page_height": float(p_lines[0].get("page_height", 842.0)),
            }
        )
    return spans


def _is_chunk_boundary(line_text: str, current_tokens: int, max_tokens: int) -> bool:
    if _EXCEPTION_RE.match(line_text):
        # Preserve legal provisos/exceptions together with their parent clause.
        return False
    if _CLAUSE_START_RE.match(line_text) and current_tokens >= 18:
        return True
    stripped = line_text.strip()
    if stripped.isupper() and 5 <= len(stripped) <= 75 and current_tokens >= 25:
        return True
    if current_tokens >= max_tokens:
        return True
    return False


def chunk_lines(
    lines: list[dict[str, Any]],
    *,
    max_tokens: int = 220,
    overlap_lines: int = 1,
    chunk_version: str = "v1",
) -> list[dict[str, Any]]:
    """Create indexed-ready clause chunks retaining exact line IDs and cross-page spans."""
    if not lines:
        return []

    ordered = sorted(lines, key=lambda item: int(item["reading_order"]))
    groups: list[tuple[list[dict[str, Any]], str | None, str | None]] = []

    current: list[dict[str, Any]] = []
    current_tokens = 0
    current_clause_num: str | None = None
    current_heading: str | None = None

    for ln in ordered:
        text = (ln.get("raw_text") or "").strip()
        if not text:
            continue
        toks = _estimate_tokens(text)

        if current and _is_chunk_boundary(text, current_tokens, max_tokens):
            groups.append((current, current_clause_num, current_heading))
            if current_tokens >= max_tokens and overlap_lines > 0:
                tail = current[-overlap_lines:]
                current = list(tail)
                current_tokens = sum(_estimate_tokens(x["raw_text"]) for x in current)
            else:
                current = []
                current_tokens = 0
                current_clause_num = None
                current_heading = None

        c_num, c_head = _detect_heading_and_number(text)
        if not current_clause_num and c_num:
            current_clause_num = c_num
        if not current_heading and c_head:
            current_heading = c_head

        current.append(ln)
        current_tokens += toks

    if current:
        groups.append((current, current_clause_num, current_heading))

    chunks: list[dict[str, Any]] = []
    for idx, (grp_lines, c_num, c_head) in enumerate(groups, start=1):
        raw_text = "\n".join(ln["raw_text"] for ln in grp_lines)
        prefix = f"{c_head} " if c_head and c_head not in raw_text[:100] else ""
        search_text = f"{prefix}{raw_text}".strip()
        chunks.append(
            {
                "chunk_id": f"chunk_{idx:03d}",
                "chunk_index": idx,
                "clause_heading": c_head,
                "clause_number": c_num,
                "line_ids": [ln["line_id"] for ln in grp_lines],
                "spans": _build_spans(grp_lines),
                "raw_text": raw_text,
                "search_text": search_text,
                "token_count": _estimate_tokens(raw_text),
                "has_uncertain_ocr": any(bool(ln.get("is_uncertain", False)) for ln in grp_lines),
                "content_hash": hashlib.sha256(raw_text.encode("utf-8")).hexdigest(),
                "chunk_version": chunk_version,
            }
        )
    return chunks
