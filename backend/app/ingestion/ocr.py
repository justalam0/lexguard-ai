"""Pluggable OCR adapter mapping recognized text back to PDF point coordinates.

Supports PaddleOCR, Tesseract (pytesseract), or explicit uncertainty fallback when no
local OCR engine is installed. Never fabricates text for unreadable scans.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.config import get_settings


@dataclass
class OCRLineResult:
    text: str
    bbox_pdf: list[float]  # [x0, y0, x1, y1] in PDF points (72 dpi)
    confidence: float
    is_uncertain: bool


class OCRAdapter:
    """Runs OCR on rasterized scanned/mixed PDF pages and tracks confidence."""

    def __init__(self, provider: str | None = None, min_confidence: float | None = None) -> None:
        settings = get_settings()
        self.provider = (provider or settings.ocr_provider).lower()
        self.min_confidence = min_confidence if min_confidence is not None else settings.ocr_min_confidence
        self._resolved_engine: str | None = None
        self._paddle_instance: Any = None

    def _detect_engine(self) -> str:
        if self._resolved_engine is not None:
            return self._resolved_engine
        if self.provider == "none":
            self._resolved_engine = "none"
            return "none"

        if self.provider in {"auto", "paddleocr"}:
            try:
                from paddleocr import PaddleOCR  # type: ignore

                self._paddle_instance = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)
                self._resolved_engine = "paddleocr"
                return "paddleocr"
            except Exception:
                if self.provider == "paddleocr":
                    self._resolved_engine = "unavailable"
                    return "unavailable"

        if self.provider in {"auto", "tesseract"}:
            try:
                import pytesseract  # type: ignore
                from PIL import Image  # noqa: F401

                _ = pytesseract.get_tesseract_version()
                self._resolved_engine = "tesseract"
                return "tesseract"
            except Exception:
                self._resolved_engine = "unavailable"
                return "unavailable"

        self._resolved_engine = "unavailable"
        return "unavailable"

    @property
    def engine_name(self) -> str:
        return self._detect_engine()

    def ocr_page(self, page, dpi: int = 200) -> tuple[list[OCRLineResult], list[str]]:
        """Render a PyMuPDF page and return OCR lines mapped to PDF point coordinates."""
        warnings: list[str] = []
        engine = self._detect_engine()
        if engine in {"none", "unavailable"}:
            warnings.append(
                f"Page {page.number + 1} requires OCR, but no local OCR engine is available; "
                "content is explicitly marked uncertain."
            )
            return [], warnings

        scale = dpi / 72.0
        pix = page.get_pixmap(dpi=dpi, colorspace="rgb")
        results: list[OCRLineResult] = []

        if engine == "paddleocr":
            import numpy as np

            img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
            raw = self._paddle_instance.ocr(img, cls=True) or []
            for block in raw:
                if not block:
                    continue
                for entry in block:
                    pts, (txt, conf) = entry
                    cleaned = (txt or "").strip()
                    if not cleaned:
                        continue
                    xs = [float(p[0]) / scale for p in pts]
                    ys = [float(p[1]) / scale for p in pts]
                    conf_f = max(0.0, min(1.0, float(conf)))
                    results.append(
                        OCRLineResult(
                            text=cleaned,
                            bbox_pdf=[round(min(xs), 2), round(min(ys), 2), round(max(xs), 2), round(max(ys), 2)],
                            confidence=round(conf_f, 4),
                            is_uncertain=conf_f < self.min_confidence,
                        )
                    )
        elif engine == "tesseract":
            import io

            import pytesseract  # type: ignore
            from PIL import Image  # type: ignore

            img = Image.open(io.BytesIO(pix.tobytes("png")))
            data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
            grouped: dict[tuple[int, int, int], list[dict[str, Any]]] = {}
            for i in range(len(data["text"])):
                word = (data["text"][i] or "").strip()
                if not word:
                    continue
                key = (int(data["block_num"][i]), int(data["par_num"][i]), int(data["line_num"][i]))
                conf_raw = float(data["conf"][i])
                conf_norm = max(0.0, min(1.0, conf_raw / 100.0)) if conf_raw >= 0 else 0.0
                left = float(data["left"][i]) / scale
                top = float(data["top"][i]) / scale
                right = left + float(data["width"][i]) / scale
                bottom = top + float(data["height"][i]) / scale
                grouped.setdefault(key, []).append(
                    {"word": word, "conf": conf_norm, "bbox": [left, top, right, bottom]}
                )
            for key in sorted(grouped.keys()):
                items = grouped[key]
                text = " ".join(it["word"] for it in items)
                avg_conf = sum(it["conf"] for it in items) / len(items)
                x0 = min(it["bbox"][0] for it in items)
                y0 = min(it["bbox"][1] for it in items)
                x1 = max(it["bbox"][2] for it in items)
                y1 = max(it["bbox"][3] for it in items)
                results.append(
                    OCRLineResult(
                        text=text,
                        bbox_pdf=[round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)],
                        confidence=round(avg_conf, 4),
                        is_uncertain=avg_conf < self.min_confidence,
                    )
                )

        if not results:
            warnings.append(f"OCR engine '{engine}' produced no readable text on page {page.number + 1}; marked uncertain.")
        elif any(r.is_uncertain for r in results):
            warnings.append(
                f"Page {page.number + 1} has low-confidence OCR lines (< {self.min_confidence:.2f}) marked uncertain."
            )
        return results, warnings
