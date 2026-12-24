"""Separate contract-evidence vs curated official policy reference comparison."""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from app.legal.applicability import evaluate_applicability
from app.legal.sources import list_legal_sources
from app.models.entities import Document, Finding


def _serialize(src) -> dict[str, Any]:
    return {
        "source_key": src.source_key,
        "authority": src.authority,
        "title": src.title,
        "url": src.url,
        "jurisdiction": src.jurisdiction,
        "version": src.version,
        "checksum": src.checksum,
        "retrieval_date": src.retrieval_date,
        "effective_from": src.effective_from,
        "effective_to": src.effective_to,
        "validity_status": src.validity_status,
        "summary_text": src.summary_text,
    }


def attach_policy_references(
    db: Session,
    document: Document,
    findings: list[Finding],
    *,
    as_of: date | None = None,
    include_unknown: bool = False,
) -> None:
    """Attach policy evidence separately — never mixes into private contract quotes."""
    candidates = list_legal_sources(db, category=document.doc_type)
    for f in findings:
        res = evaluate_applicability(
            candidates,
            jurisdiction=document.jurisdiction,
            topic=f.rule_id,
            as_of=as_of,
            include_unknown=include_unknown,
        )
        f.policy_comparison = {
            "applicability_status": res["status"],
            "reason": res["reason"],
            "references": [_serialize(s) for s in res["sources"][:2]],
            "requires_review": res["status"] != "matched" or f.requires_review,
        }


def compare_document_with_policy(
    db: Session,
    document: Document,
    findings: list[Finding],
    *,
    jurisdiction: str,
    as_of_date: str | None = None,
    include_unknown: bool = False,
) -> dict[str, Any]:
    check_date = date.today()
    if as_of_date:
        try:
            check_date = date.fromisoformat(as_of_date[:10])
        except ValueError:
            pass

    candidates = list_legal_sources(db, category=document.doc_type)
    comparisons: list[dict[str, Any]] = []
    any_matched = False
    any_unclear = False

    for f in findings:
        res = evaluate_applicability(
            candidates,
            jurisdiction=jurisdiction,
            topic=f.rule_id,
            as_of=check_date,
            include_unknown=include_unknown,
        )
        if res["status"] == "matched":
            any_matched = True
        elif res["status"] == "needs_clarification":
            any_unclear = True
        comparisons.append(
            {
                "finding_id": f.id,
                "rule_id": f.rule_id,
                "title": f.title,
                "contract_evidence_ids": f.evidence_ids,
                "contract_quote": f.raw_quote,
                "applicability_status": res["status"],
                "reason": res["reason"],
                "official_sources": [_serialize(s) for s in res["sources"][:2]],
            }
        )

    if any_matched and not any_unclear:
        overall = "matched"
    elif any_unclear:
        overall = "needs_clarification"
    else:
        overall = "contract_only_fallback"

    return {
        "document_id": document.id,
        "jurisdiction": jurisdiction,
        "as_of_date": check_date.isoformat(),
        "applicability_status": overall,
        "disclaimer": (
            "Official policy summaries are curated informational references with stated retrieval dates, "
            "NOT verified current legal advice. Always verify current law and state applicability."
        ),
        "comparisons": comparisons,
    }
