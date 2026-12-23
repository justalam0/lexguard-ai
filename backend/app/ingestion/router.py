"""Page router: classifies each PDF page so OCR runs only on scanned or mixed pages."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PageRoutingDecision:
    page_number: int
    kind: str  # digital | scanned | mixed | empty
    needs_ocr: bool
    digital_char_count: int
    image_count: int


def classify_page(page, page_number: int) -> PageRoutingDecision:
    """Inspect text density and embedded images to route a page cleanly."""
    text = (page.get_text("text") or "").strip()
    char_count = len(text)
    images = page.get_images(full=False) or []
    img_count = len(images)

    if char_count == 0 and img_count == 0:
        return PageRoutingDecision(
            page_number=page_number,
            kind="empty",
            needs_ocr=False,
            digital_char_count=0,
            image_count=0,
        )
    if char_count < 40 and img_count > 0:
        return PageRoutingDecision(
            page_number=page_number,
            kind="scanned",
            needs_ocr=True,
            digital_char_count=char_count,
            image_count=img_count,
        )
    if char_count < 120 and img_count > 0:
        return PageRoutingDecision(
            page_number=page_number,
            kind="mixed",
            needs_ocr=True,
            digital_char_count=char_count,
            image_count=img_count,
        )
    return PageRoutingDecision(
        page_number=page_number,
        kind="digital",
        needs_ocr=False,
        digital_char_count=char_count,
        image_count=img_count,
    )
