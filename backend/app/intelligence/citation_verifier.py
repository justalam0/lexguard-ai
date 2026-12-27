"""Fail-closed citation & claim verifier (Phase 1 hardened).

Checks enforced on every claim before it can reach a user or audit report:
1. Valid evidence_ids strictly inside current owner+document scope (no fabricated or mixed out-of-scope IDs).
2. Unreadable OCR placeholder spans fail closed with manual-review flag.
3. Exact numeric, currency, percentage, and date preservation (no silent altered values).
4. Number-to-entity local pairing check (blocks swapped values like Rent <-> Deposit).
5. Bidirectional negation consistency (rejects both introduced AND dropped negations).
6. Quote match against raw authoritative text (with single deterministic repair attempt).
7. Conservative entailment overlap threshold + proviso/exception omission awareness.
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

# High-value domain anchors used to catch swapped numbers (e.g., Rent 30,000 <-> Deposit 1,80,000).
_ENTITY_ANCHORS = (
    "rent", "deposit", "security", "lock-in", "notice", "refund", "escalation",
    "increase", "co-pay", "copay", "waiting", "room", "sum insured", "ctc",
    "variable", "bond", "penalty", "buyout", "non-compete", "sublet", "deductible",
)
_SENT_SPLIT_RE = re.compile(r"(?<=[.?!;\n])\s+")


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


def _digits_set(text: str) -> set[str]:
    return {
        re.sub(r"[^0-9.]", "", n)
        for n in extract_numbers_and_currencies(text)
        if re.sub(r"[^0-9.]", "", n)
    }


def _extract_anchors(text: str) -> set[str]:
    low = (text or "").lower()
    return {a for a in _ENTITY_ANCHORS if a in low}


def _local_clause_segments(text: str) -> list[str]:
    """Split text into sentence/clause segments so numbers bind to nearby entities."""
    return [s.strip() for s in _SENT_SPLIT_RE.split(text or "") if s.strip()]


def _check_number_entity_pairing(claim_text: str, source_text: str) -> str | None:
    """Reject claims that swap numeric values between two distinct legal entities in the source.

    Example: source says 'Rent is INR 30,000. Security deposit is INR 1,80,000.'
    Claim saying 'Security deposit is INR 30,000.' has valid digits globally, but '30000'
    never appears in any source segment mentioning 'deposit' while 'deposit' IS anchored elsewhere.
    """
    claim_segs = _local_clause_segments(claim_text)
    source_segs = _local_clause_segments(source_text)
    if len(source_segs) < 2:
        # Also split single-line multi-clause text on semicolons or non-numeric commas.
        source_segs = [s.strip() for s in re.split(r"[;\n]+|(?<!\d),(?!\d)", source_text or "") if s.strip()]
    if len(source_segs) < 2:
        return None

    source_anchors_all = _extract_anchors(source_text)
    if len(source_anchors_all) < 2:
        return None

    # Map each digit -> union of anchors in source segments containing that digit.
    src_digit_anchors: dict[str, set[str]] = {}
    for seg in source_segs:
        seg_anchors = _extract_anchors(seg)
        for d in _digits_set(seg):
            src_digit_anchors.setdefault(d, set()).update(seg_anchors)

    for cseg in claim_segs:
        # Never split inside formatted numbers like '1,80,000' or '30,000'!
        sub_clauses = [
            c.strip()
            for c in re.split(r";|(?<!\d),(?!\d)|\band\b|\bwhile\b|\bwhereas\b", cseg, flags=re.IGNORECASE)
            if c.strip()
        ]
        for sub in sub_clauses:
            c_digits = _digits_set(sub)
            c_anchors = _extract_anchors(sub)
            if not c_digits or not c_anchors:
                continue
            for d in c_digits:
                allowed_anchors = src_digit_anchors.get(d)
                if not allowed_anchors:
                    continue
                # Flag only when the source explicitly links this number to DIFFERENT anchor(s)
                # and NONE of the claim's local anchors appear near that number in the source.
                if allowed_anchors and not (c_anchors & allowed_anchors) and (c_anchors & source_anchors_all):
                    return (
                        f"Swapped value mismatch: '{d}' is linked to {sorted(allowed_anchors)} in source, "
                        f"not {sorted(c_anchors)}."
                    )
    return None


def _check_dropped_negation(claim_text: str, source_text: str) -> str | None:
    """Detect when a claim mirrors a negated source clause while dropping its negation word."""
    src_segs = _local_clause_segments(source_text)
    claim_toks = set(tokenize_legal(claim_text, remove_stopwords=True))
    claim_negs = _extract_negations(claim_text)
    if not claim_toks:
        return None

    for seg in src_segs:
        seg_negs = _extract_negations(seg)
        if not seg_negs:
            continue
        dropped = seg_negs - claim_negs
        if not dropped:
            continue
        seg_toks = set(tokenize_legal(seg, remove_stopwords=True))
        if not seg_toks:
            continue
        # If the claim substantially reuses the negated clause's content tokens without its negation,
        # treat it as a flipped/dropped negation.
        overlap = len(claim_toks & seg_toks) / max(1, len(claim_toks))
        if overlap >= 0.50:
            return f"Negation dropped: claim omits {sorted(dropped)} present in cited clause."
    return None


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

    # 2b. Number-entity pairing check (blocks swapped values between distinct clauses).
    swap_err = _check_number_entity_pairing(claim.text, combined)
    if swap_err:
        return VerificationResult(
            is_supported=False,
            support_status="unsupported",
            reason=swap_err,
        )

    # 3. Bidirectional negation consistency check (introduced OR dropped negations).
    introduced_neg = _extract_negations(claim.text) - _extract_negations(combined)
    if introduced_neg:
        return VerificationResult(
            is_supported=False,
            support_status="unsupported",
            reason=f"Negation conflict: claim introduces {sorted(introduced_neg)} absent from cited evidence.",
        )
    dropped_neg_err = _check_dropped_negation(claim.text, combined)
    if dropped_neg_err:
        return VerificationResult(
            is_supported=False,
            support_status="unsupported",
            reason=dropped_neg_err,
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
            for sent in _SENT_SPLIT_RE.split(combined):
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
