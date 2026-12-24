"""Jurisdiction & validity gating for official policy applicability."""

from __future__ import annotations

from datetime import date

from app.legal.versioning import filter_active_versions
from app.models.entities import LegalSource


def evaluate_applicability(
    candidates: list[LegalSource],
    *,
    jurisdiction: str,
    topic: str | None = None,
    as_of: date | None = None,
    include_unknown: bool = False,
) -> dict:
    jur = (jurisdiction or "India").strip().lower()
    scoped = [
        s
        for s in candidates
        if (not topic or s.topic == topic) and s.jurisdiction.strip().lower() in {jur, "india"}
    ]
    if not scoped:
        return {
            "status": "contract_only_fallback",
            "sources": [],
            "reason": f"No curated policy source matches jurisdiction='{jurisdiction}' and topic='{topic}'.",
        }

    exact = [s for s in scoped if s.jurisdiction.strip().lower() == jur]
    pool = exact if exact else scoped
    active = filter_active_versions(pool, as_of=as_of, include_unknown=include_unknown)

    if not active:
        superseded_only = all(s.validity_status == "superseded" for s in pool)
        reason = (
            "Matching policy source(s) are marked superseded; verify current circular manually."
            if superseded_only
            else "Matching policy source(s) are unverified or outside stated effective dates; clarification required."
        )
        return {"status": "needs_clarification", "sources": [], "reason": reason}

    status = "matched" if any(s.validity_status == "verified" for s in active) else "needs_clarification"
    if not exact and jur != "india":
        status = "needs_clarification"
    return {
        "status": status,
        "sources": active,
        "reason": "Matched curated official reference(s); verify state-specific rules and applicability.",
    }
