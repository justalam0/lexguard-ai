"""PDF audit report renderer using fpdf2 with strict wrapping and zero clipping.

Includes original verbatim quotes, exact page/line citations, finding severities,
verification status, clause coverage metrics, OCR/uncertainty warnings, prompt
injection notices, and a prominent non-legal-advice review disclaimer.

Author: Mohd Mehtab Alam
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fpdf import FPDF

DISCLAIMER_TEXT = (
    "IMPORTANT REVIEW NOTICE: This report contains automated contract and policy "
    "screening flags only and does NOT constitute legal advice. High-risk, "
    "partially supported, uncertain, or OCR-derived findings require review by a "
    "qualified legal professional against the original signed document."
)

# fpdf2 built-in core fonts (Helvetica/Courier) use Latin-1; normalize common Unicode
# punctuation/symbols cleanly so rendering never crashes or drops text silently.
_CHAR_MAP = {
    "\u20b9": "INR ",  # ₹
    "\u2013": "-",     # en-dash
    "\u2014": "--",    # em-dash
    "\u2018": "'",     # left single quote
    "\u2019": "'",     # right single quote
    "\u201c": '"',     # left double quote
    "\u201d": '"',     # right double quote
    "\u2026": "...",   # ellipsis
    "\u2022": "*",     # bullet
    "\u00a0": " ",     # nbsp
    "\u2264": "<=",
    "\u2265": ">=",
    "\u00d7": "x",
    "\u2192": "->",
}


def _pdf_safe(value: Any) -> str:
    text = "" if value is None else str(value)
    for src, dst in _CHAR_MAP.items():
        text = text.replace(src, dst)
    # Collapse control chars except newline/tab
    cleaned = "".join(ch if ch in "\n\t" or ord(ch) >= 32 else " " for ch in text)
    return cleaned.encode("latin-1", errors="replace").decode("latin-1")


class _AuditPDF(FPDF):
    def __init__(self, doc_title: str) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self.doc_title = _pdf_safe(doc_title)[:70]
        self.set_margins(left=14, top=16, right=14)
        self.set_auto_page_break(auto=True, margin=16)
        self.alias_nb_pages()

    def header(self) -> None:
        if self.page_no() == 1:
            return
        self.set_font("Helvetica", "B", 8)
        self.set_text_color(15, 23, 42)
        self.cell(0, 5, f"LexGuard AI Audit Report  |  {self.doc_title}", align="L")
        self.ln(6)
        self.set_draw_color(203, 213, 225)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(4)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("Helvetica", "", 7.5)
        self.set_text_color(100, 116, 139)
        self.cell(
            0,
            6,
            f"LexGuard AI (Built by Mohd Mehtab Alam)  |  Automated Screening - Not Legal Advice  |  Page {self.page_no()}/{{nb}}",
            align="C",
        )


def _severity_color(severity: str) -> tuple[int, int, int]:
    sev = (severity or "").lower()
    if sev == "high":
        return (185, 28, 28)
    if sev == "medium":
        return (180, 83, 9)
    return (15, 118, 110)


def _format_citation_label(cit: dict[str, Any]) -> str:
    page = cit.get("page", "?")
    s_line = cit.get("start_line", "?")
    e_line = cit.get("end_line", s_line)
    ev = cit.get("evidence_id", "")
    line_part = f"L{s_line}" if s_line == e_line else f"L{s_line}-{e_line}"
    return f"P{page}:{line_part}" + (f" ({ev})" if ev else "")


def render_audit_report_pdf(
    *,
    document: dict[str, Any],
    audit: dict[str, Any],
) -> bytes:
    """Render a complete, citation-grounded audit report PDF and return raw bytes."""
    title = document.get("title") or document.get("original_filename") or "Document"
    pdf = _AuditPDF(doc_title=title)
    pdf.add_page()
    usable_w = pdf.w - pdf.l_margin - pdf.r_margin

    # --- Branded header banner ---
    pdf.set_fill_color(15, 23, 42)  # Navy
    pdf.rect(pdf.l_margin, pdf.get_y(), usable_w, 22, style="F")
    pdf.set_xy(pdf.l_margin + 5, pdf.get_y() + 4)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(usable_w - 10, 7, "LexGuard AI - Contract & Policy Audit Report", new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(pdf.l_margin + 5)
    pdf.set_font("Helvetica", "", 8.5)
    pdf.set_text_color(203, 213, 225)
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    pdf.cell(
        usable_w - 10,
        5,
        _pdf_safe(f"Built by Mohd Mehtab Alam  |  Generated: {generated_at}  |  Audit ID: {audit.get('id', 'n/a')}"),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.set_y(pdf.get_y() + 9)

    # --- Document metadata box ---
    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(usable_w, 6, "Document Metadata", new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(203, 213, 225)
    pdf.set_fill_color(248, 250, 252)

    meta_rows = [
        ("Title", title),
        ("Filename", document.get("original_filename", "n/a")),
        ("Category / Jurisdiction", f"{str(document.get('doc_type', 'n/a')).upper()}  |  {document.get('jurisdiction', 'India')}"),
        ("Pages / Status", f"{document.get('page_count', 0)} page(s)  |  Document: {document.get('status', 'n/a')}  |  Audit: {audit.get('status', 'n/a')}"),
        ("SHA-256 Checksum", document.get("checksum", "n/a")),
    ]
    y_start = pdf.get_y()
    pdf.set_font("Helvetica", "", 8.5)
    for label, val in meta_rows:
        pdf.set_fill_color(248, 250, 252)
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(42, 6, _pdf_safe(label), border=1, fill=True)
        pdf.set_font("Helvetica", "", 8)
        # Keep checksum and long filenames safely wrapped or truncated to avoid overflow.
        pdf.multi_cell(usable_w - 42, 6, _pdf_safe(val), border=1, new_x="LMARGIN", new_y="NEXT")
    _ = y_start
    pdf.ln(4)

    # --- Coverage & risk metrics ---
    clauses_total = int(audit.get("clauses_total", 0))
    clauses_scanned = int(audit.get("clauses_scanned", 0))
    coverage_pct = round(float(audit.get("coverage_ratio", 0.0)) * 100)
    findings_list: list[dict[str, Any]] = list(audit.get("findings") or [])
    high_risk_count = int(audit.get("high_risk_count", 0))
    dropped_count = int(audit.get("dropped_claims_count", 0))

    metrics = [
        ("Clause Coverage", f"{coverage_pct}%", f"{clauses_scanned}/{clauses_total} clauses"),
        ("Total Findings", str(len(findings_list)), "Verified & flagged"),
        ("High Risk Flags", str(high_risk_count), "Needs review"),
        ("Dropped Claims", str(dropped_count), "Blocked by verifier"),
    ]
    card_w = (usable_w - 9) / 4
    top_y = pdf.get_y()
    for idx, (lbl, big, sub) in enumerate(metrics):
        x = pdf.l_margin + idx * (card_w + 3)
        pdf.set_fill_color(241, 245, 249)
        pdf.set_draw_color(203, 213, 225)
        pdf.rect(x, top_y, card_w, 18, style="DF")
        pdf.set_xy(x + 2, top_y + 2)
        pdf.set_font("Helvetica", "", 7)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(card_w - 4, 4, _pdf_safe(lbl), align="C")
        pdf.set_xy(x + 2, top_y + 6)
        pdf.set_font("Helvetica", "B", 13)
        if idx == 2 and high_risk_count > 0:
            pdf.set_text_color(185, 28, 28)
        elif idx == 3 and dropped_count > 0:
            pdf.set_text_color(15, 118, 110)
        else:
            pdf.set_text_color(15, 23, 42)
        pdf.cell(card_w - 4, 6.5, _pdf_safe(big), align="C")
        pdf.set_xy(x + 2, top_y + 12.5)
        pdf.set_font("Helvetica", "", 6.8)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(card_w - 4, 4, _pdf_safe(sub), align="C")
    pdf.set_xy(pdf.l_margin, top_y + 22)

    # --- Executive Summary ---
    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(usable_w, 6, "Executive Summary", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(51, 65, 85)
    summary_text = audit.get("summary") or "No summary recorded."
    pdf.multi_cell(usable_w, 5, _pdf_safe(summary_text), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    # --- Uncertainty / OCR / Prompt Injection Notices ---
    warnings: list[str] = list(document.get("warnings") or [])
    if document.get("has_uncertain_ocr"):
        warnings.append("Document contains low-confidence or unreadable OCR pages; manual verification is required.")
    injection_flags: list[str] = list(audit.get("prompt_injection_flags") or [])
    if injection_flags:
        warnings.append(
            "Potential prompt-injection text detected and neutralized as inert data: "
            + ", ".join(injection_flags[:5])
        )
    if warnings:
        pdf.set_fill_color(255, 251, 235)
        pdf.set_draw_color(245, 158, 11)
        pdf.set_text_color(146, 64, 14)
        pdf.set_font("Helvetica", "B", 8.5)
        warn_block = "Uncertainty & Processing Notices:\n" + "\n".join(f"- {w}" for w in warnings)
        pdf.multi_cell(usable_w, 4.8, _pdf_safe(warn_block), border=1, fill=True, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)

    # --- Review Notice / Legal Disclaimer ---
    pdf.set_fill_color(254, 242, 242)
    pdf.set_draw_color(220, 38, 38)
    pdf.set_text_color(127, 29, 29)
    pdf.set_font("Helvetica", "B", 8)
    pdf.multi_cell(usable_w, 4.6, _pdf_safe(audit.get("disclaimer") or DISCLAIMER_TEXT), border=1, fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(5)

    # --- Detailed Findings ---
    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(usable_w, 7, f"Findings & Verified Evidence ({len(findings_list)})", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)

    if not findings_list:
        pdf.set_font("Helvetica", "I", 9)
        pdf.set_text_color(100, 116, 139)
        pdf.multi_cell(
            usable_w,
            5,
            "No risk flags matched the configured screening rules for this document. "
            "Absence of flags does not guarantee legal safety; please perform human review.",
            new_x="LMARGIN",
            new_y="NEXT",
        )
    else:
        for idx, f in enumerate(findings_list, start=1):
            # Ensure adequate room before starting a finding card so headings are not orphaned.
            if pdf.get_y() > pdf.h - 58:
                pdf.add_page()

            sev = str(f.get("severity", "medium")).upper()
            sr, sg, sb = _severity_color(sev)
            ftype = str(f.get("finding_type", "risk")).replace("_", " ").upper()
            status = str(f.get("support_status", "supported")).upper()
            title_line = f"{idx}. {f.get('title') or f.get('rule_id', 'Finding')}  [{sev} | {ftype}]"

            pdf.set_fill_color(sr, sg, sb)
            pdf.set_text_color(255, 255, 255)
            pdf.set_font("Helvetica", "B", 9)
            pdf.multi_cell(usable_w, 6, _pdf_safe(title_line), fill=True, new_x="LMARGIN", new_y="NEXT")

            # Metadata strip
            pdf.set_fill_color(248, 250, 252)
            pdf.set_text_color(51, 65, 85)
            pdf.set_font("Helvetica", "", 7.8)
            review_txt = "HUMAN REVIEW REQUIRED" if f.get("requires_review", True) else "Verified"
            meta_line = f"Rule: {f.get('rule_id', 'n/a')}   |   Verification: {status}   |   {review_txt}"
            pdf.multi_cell(usable_w, 5, _pdf_safe(meta_line), border="LR", fill=True, new_x="LMARGIN", new_y="NEXT")

            # Rationale
            pdf.set_text_color(15, 23, 42)
            pdf.set_font("Helvetica", "B", 8)
            pdf.cell(usable_w, 4.5, "Rationale:", border="LR", new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 8.5)
            pdf.set_text_color(51, 65, 85)
            pdf.multi_cell(usable_w, 4.7, _pdf_safe(f.get("rationale", "")), border="LR", new_x="LMARGIN", new_y="NEXT")

            # Original quote & exact citations
            citations = list(f.get("citations") or [])
            cit_labels = ", ".join(_format_citation_label(c) for c in citations) if citations else ", ".join(f.get("evidence_ids") or ["none"])
            quote = f.get("raw_quote") or (citations[0].get("raw_quote", "") if citations else "")

            pdf.set_text_color(15, 23, 42)
            pdf.set_font("Helvetica", "B", 8)
            pdf.multi_cell(usable_w, 4.5, _pdf_safe(f"Original Quote  [Citations: {cit_labels}]"), border="LR", new_x="LMARGIN", new_y="NEXT")

            if quote:
                pdf.set_fill_color(255, 251, 235)
                pdf.set_text_color(69, 26, 3)
                pdf.set_font("Courier", "", 7.8)
                pdf.multi_cell(usable_w, 4.4, _pdf_safe(f'"{quote.strip()}"'), border="LR", fill=True, new_x="LMARGIN", new_y="NEXT")

            # Verification note & optional policy comparison
            v_reason = f.get("verification_reason") or ""
            policy_comp = f.get("policy_comparison")
            extra_lines = []
            if v_reason:
                extra_lines.append(f"Verifier note: {v_reason}")
            if isinstance(policy_comp, dict) and policy_comp:
                p_status = policy_comp.get("status") or policy_comp.get("alignment") or "checked"
                p_title = policy_comp.get("source_title") or policy_comp.get("authority") or ""
                extra_lines.append(f"Policy reference ({p_status}): {p_title}".strip())

            pdf.set_text_color(71, 85, 105)
            pdf.set_font("Helvetica", "I", 7.6)
            footer_note = " | ".join(extra_lines) if extra_lines else "Evidence attached from document chunks."
            pdf.multi_cell(usable_w, 4.5, _pdf_safe(footer_note), border="LRB", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(3.5)

    out = pdf.output()
    return bytes(out)
