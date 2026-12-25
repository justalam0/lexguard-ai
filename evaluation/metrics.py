"""Pure, hand-verifiable evaluation metrics for LexGuard AI (Day 09).

All functions avoid hidden heuristics and return explicit None when a metric is
not applicable (e.g., Recall@5 for Direct LLM without retrieval).

Author: Mohd Mehtab Alam
"""

from __future__ import annotations

import math
import re
from typing import Iterable

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in",
    "is", "it", "of", "on", "or", "that", "the", "this", "to", "with",
}


def percentile(vals: list[float], pct: float) -> float:
    if not vals:
        return 0.0
    ordered = sorted(vals)
    pos = (len(ordered) - 1) * (pct / 100.0)
    lo, hi = math.floor(pos), math.ceil(pos)
    if lo == hi:
        return round(ordered[lo], 2)
    return round(ordered[lo] * (1.0 - (pos - lo)) + ordered[hi] * (pos - lo), 2)


def recall_at_k(hit_ranks: Iterable[int | None], k: int = 5) -> float:
    ranks = list(hit_ranks)
    if not ranks:
        return 0.0
    hits = sum(1 for r in ranks if r is not None and 1 <= r <= k)
    return round(hits / len(ranks), 4)


def mrr(hit_ranks: Iterable[int | None]) -> float:
    ranks = list(hit_ranks)
    if not ranks:
        return 0.0
    total = sum((1.0 / r) for r in ranks if r is not None and r >= 1)
    return round(total / len(ranks), 4)


def safe_rate(numerator: int, denominator: int) -> float | None:
    if denominator <= 0:
        return None
    return round(numerator / denominator, 4)


def risk_precision_recall_f1(
    predicted: set[tuple[str, str]],
    expected: set[tuple[str, str]],
) -> dict[str, float | int]:
    """Compute exact TP/FP/FN/Precision/Recall/F1 over (doc_id, rule_id) pairs."""
    tp = len(predicted & expected)
    fp = len(predicted - expected)
    fn = len(expected - predicted)
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
    }


def _content_tokens(text: str) -> set[str]:
    return {
        tok
        for tok in re.findall(r"[a-z0-9%]+", (text or "").lower())
        if tok not in _STOPWORDS and len(tok) > 1
    }


def token_overlap_faithfulness(claim_text: str, evidence_text: str) -> float:
    """Deterministic lexical overlap proxy (NOT Ragas LLM-as-a-judge).

    Reports the fraction of claim content tokens present in the cited evidence.
    """
    claim_toks = _content_tokens(claim_text)
    if not claim_toks:
        return 0.0
    ev_toks = _content_tokens(evidence_text)
    return round(len(claim_toks & ev_toks) / len(claim_toks), 4)
