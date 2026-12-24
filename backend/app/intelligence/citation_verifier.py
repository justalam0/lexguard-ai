"""Fail-closed citation & claim verifier.

Checks enforced on every claim before it can reach a user or audit report:
1. Valid evidence_ids strictly inside current owner+document scope (no fabricated or mixed out-of-scope IDs).
2. Unreadable OCR placeholder spans fail closed with manual-review flag.
3. Exact numeric, currency, percentage, and date preservation (no silent altered values).
4. Negation conflict detection (rejects introducing 'not', 'never', 'without', 'excluded', etc.).
5. Quote match against raw authoritative text (with single deterministic repair attempt).
6. Conservative entailment overlap threshold + proviso/exception omission awareness.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.retrieval.tokenizer import extract_numbers_and_currencies, tokenize_legal
from app.schemas.answer import LLMClaimDraft

_STRONG_NEGATIONS = (
    "not", "never", "without", "excluded", "non-refundable",
    "non-payable", "cannot", "shall not", "must not", "prohibited",
)
_DATE_RE = re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b")
_EXCEPTION_TERMS = ("provided that", "except", "notwithstanding", "subject to")


@dataclass
class VerificationResult:
    is_supported: bool
    support_status: str  # supported | partially_supported | unsupported
    reason: str
    valid_evidence_ids: list[str] = field(default_factory=list)
    repaired_quote: str | None = None
    requires_review: bool = False


def _norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip()).lower()


def _extract_negations(text: str) -> set[str]:
    low = f" {(text or '').lower()} "
    found: set[str] = set()
    for marker in _STRONG_NEGATIONS:
        if re.search(rf"(?<![a-z]){re.escape(marker)}(?![a-z])", low):
            found.add(marker)
    return found


def verify_claim(
    claim: LLMClaimDraft,
    *,
    allowed_chunks: dict[str, Any],
    allow_repair: bool = True,
) -> VerificationResult:
    """Verify a single claim strictly against owner-scoped authoritative Chunk evidence."""
    if not claim.evidence_ids:
        return VerificationResult(
            is_supported=False,
            support_status="unsupported",
            reason="Missing evidence_ids; claim cannot be grounded.",
        )

    valid_ids = [eid for eid in claim.evidence_ids if eid in allowed_chunks]
    invalid_ids = [eid for eid in claim.evidence_ids if eid not in allowed_chunks]
    if not valid_ids or invalid_ids:
        return VerificationResult(
            is_supported=False,
            support_status="unsupported",
            reason=f"Fabricated or out-of-scope evidence_ids rejected: {invalid_ids or claim.evidence_ids}.",
        )

    source_texts = [
        allowed_chunks[eid].raw_text if hasattr(allowed_chunks[eid], "raw_text") else allowed_chunks[eid].get("raw_text", "")
        for eid in valid_ids
    ]
    combined = "\n".join(source_texts)
    norm_source = _norm_ws(combined)
    has_uncertain_ocr = any(
        bool(
            allowed_chunks[eid].has_uncertain_ocr
            if hasattr(allowed_chunks[eid], "has_uncertain_ocr")
            else allowed_chunks[eid].get("has_uncertain_ocr", False)
        )
        for eid in valid_ids
    )

    if has_uncertain_ocr and "[SCANNED PAGE" in combined:
        return VerificationResult(
            is_supported=False,
            support_status="unsupported",
            reason="Cited span is an unreadable scanned page with unavailable OCR.",
            requires_review=True,
        )

    # 1. Exact date check (run before generic numeric check for clear audit reasons).
    c_dates = set(_DATE_RE.findall(claim.text or ""))
    s_dates = set(_DATE_RE.findall(combined))
    missing_dates = c_dates - s_dates
    if missing_dates:
        return VerificationResult(
            is_supported=False,
            support_status="unsupported",
            reason=f"Date mismatch: {sorted(missing_dates)} absent from cited evidence.",
        )

    # 2. Exact numeric / currency / percentage check.
    c_nums = extract_numbers_and_currencies(claim.text)
    s_nums = extract_numbers_and_currencies(combined)
    c_digits = {re.sub(r"[^0-9.]", "", n) for n in c_nums if re.sub(r"[^0-9.]", "", n)}
    s_digits = {re.sub(r"[^0-9.]", "", n) for n in s_nums if re.sub(r"[^0-9.]", "", n)}
    missing_digits = c_digits - s_digits
    if missing_digits:
        return VerificationResult(
            is_supported=False,
            support_status="unsupported",
            reason=f"Numeric mismatch: values {sorted(missing_digits)} absent from cited evidence.",
        )
    missing_pct = {n for n in c_nums if "%" in n and n not in s_nums}
    if missing_pct:
        return VerificationResult(
            is_supported=False,
            support_status="unsupported",
            reason=f"Percentage mismatch: {sorted(missing_pct)} absent from cited evidence.",
        )

    # 3. Negation consistency check.
    introduced_neg = _extract_negations(claim.text) - _extract_negations(combined)
    if introduced_neg:
        return VerificationResult(
            is_supported=False,
            support_status="unsupported",
            reason=f"Negation conflict: claim introduces {sorted(introduced_neg)} absent from cited evidence.",
        )

    # 4. Verbatim quote check with single deterministic repair attempt.
    repaired_quote: str | None = None
    if claim.quote:
        nq = _norm_ws(claim.quote)
        if nq and nq not in norm_source:
            if not allow_repair:
                return VerificationResult(
                    is_supported=False,
                    support_status="unsupported",
                    reason="Quote does not match authoritative source text.",
                )
            q_toks = set(tokenize_legal(claim.quote, remove_stopwords=True))
            best_sent, best_ov = "", 0.0
            for sent in re.split(r"(?<=[.?!;\n])\s+", combined):
                sc = sent.strip()
                if len(sc) < 10 or not q_toks:
                    continue
                s_toks = set(tokenize_legal(sc, remove_stopwords=True))
                ov = len(q_toks & s_toks) / len(q_toks)
                if ov > best_ov:
                    best_ov, best_sent = ov, sc
            if best_ov >= 0.75 and best_sent:
                repaired_quote = best_sent
            else:
                return VerificationResult(
                    is_supported=False,
                    support_status="unsupported",
                    reason="Quote does not match authoritative source text.",
                )

    # 5. Conservative lexical entailment check.
    claim_toks = set(tokenize_legal(claim.text, remove_stopwords=True))
    source_toks = set(tokenize_legal(combined, remove_stopwords=True))
    if not claim_toks:
        return VerificationResult(
            is_supported=False,
            support_status="unsupported",
            reason="Claim contains no verifiable content tokens.",
        )
    ratio = len(claim_toks & source_toks) / len(claim_toks)
    if ratio < 0.45:
        return VerificationResult(
            is_supported=False,
            support_status="unsupported",
            reason=f"Insufficient source entailment overlap ({ratio:.2f} < 0.45).",
        )

    dropped_exception = any(
        term in norm_source and term not in _norm_ws(claim.text)
        for term in _EXCEPTION_TERMS
    )
    status = "partially_supported" if dropped_exception else "supported"
    notes = [f"Verified against {valid_ids} (overlap={ratio:.2f})."]
    if repaired_quote:
        notes.append("Quote repaired to exact source sentence.")
    if dropped_exception:
        notes.append("Source contains a modifying exception/proviso — review full clause.")
    if has_uncertain_ocr:
        notes.append("OCR uncertainty warning on source span.")

    return VerificationResult(
        is_supported=True,
        support_status=status,
        reason=" ".join(notes),
        valid_evidence_ids=valid_ids,
        repaired_quote=repaired_quote,
        requires_review=has_uncertain_ocr or dropped_exception,
    )
