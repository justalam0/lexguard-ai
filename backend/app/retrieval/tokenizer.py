"""Legal-aware tokenizer preserving exact clause numbers, currency, percentages, dates, and negations."""

from __future__ import annotations

import re

_STOPWORDS = frozenset(
    {
        "the", "and", "for", "that", "this", "with", "from", "are", "was", "were",
        "has", "have", "had", "been", "being", "will", "shall", "may", "can", "its",
        "their", "such", "any", "all", "into", "upon", "under", "also", "than", "then",
        "each", "either", "which", "who", "whom", "would", "could", "should", "is", "of",
        "in", "on", "at", "by", "to", "or", "an", "as", "be", "it",
    }
)

_PRESERVE_SHORT = frozenset({"no", "si", "ip", "pf", "id"})

_TOKEN_RE = re.compile(
    r"(?:₹|rs\.?|inr)\s*\d[\d,]*(?:\.\d+)?"
    r"|\d+(?:\.\d+)?%"
    r"|\d+(?:\.\d+)+\([a-z0-9]+\)"
    r"|\d+(?:\.\d+)+"
    r"|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}"
    r"|\d[\d,]*(?:\.\d+)?"
    r"|[a-zA-Z]+(?:-[a-zA-Z]+)*",
    re.IGNORECASE,
)


def normalize_currency_token(raw: str) -> str:
    low = raw.lower().replace(",", "").replace(" ", "")
    if low.startswith(("₹", "rs.", "rs", "inr")):
        digits = re.sub(r"[^0-9.]", "", low)
        return f"inr_{digits}" if digits else "inr"
    return low


def tokenize_legal(text: str, *, remove_stopwords: bool = True) -> list[str]:
    """Tokenize contract text while preserving clause refs, INR amounts, percentages, dates, and negations."""
    if not text:
        return []
    out: list[str] = []
    for m in _TOKEN_RE.finditer(text):
        tok = normalize_currency_token(m.group(0))
        if not tok:
            continue
        if remove_stopwords and tok in _STOPWORDS:
            continue
        if len(tok) == 1 and not tok.isdigit():
            continue
        if remove_stopwords and len(tok) == 2 and tok not in _PRESERVE_SHORT and not any(c.isdigit() for c in tok):
            continue
        out.append(tok)
        if tok.startswith("inr_") and len(tok) > 4:
            out.append(tok[4:])
        if "-" in tok:
            for part in tok.split("-"):
                if len(part) >= 2:
                    out.append(part)
    return out


def extract_numbers_and_currencies(text: str) -> set[str]:
    """Extract normalized numbers, currencies, percentages, and durations."""
    hits: set[str] = set()
    for m in re.finditer(
        r"(?:₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(%|months?|days?|years?|hours?)?",
        text or "",
        re.IGNORECASE,
    ):
        num = m.group(1).replace(",", "")
        unit = (m.group(2) or "").lower().rstrip("s")
        if num.endswith(".0"):
            num = num[:-2]
        if unit:
            hits.add(f"{num}{unit}")
        hits.add(num)
    return hits
