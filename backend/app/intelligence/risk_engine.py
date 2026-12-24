"""Full-clause risk audit engine scanning ALL clauses in bounded batches (never top-k only).

Every finding passes through the fail-closed citation verifier before persistence,
and clause coverage is logged explicitly.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy.orm import Session

from app.intelligence.citation_verifier import verify_claim
from app.intelligence.prompts import detect_prompt_injection
from app.intelligence.translator import to_hindi_explanation
from app.models.entities import Audit, Finding
from app.repositories.audits import create_citation_from_chunk, record_claim
from app.repositories.chunks import list_chunks_for_document
from app.repositories.documents import get_document_for_owner
from app.schemas.answer import LLMClaimDraft

logger = logging.getLogger(__name__)
RULES_PATH = Path(__file__).resolve().parents[1] / "config" / "risk_rules.yaml"


def load_risk_rules() -> dict[str, Any]:
    return yaml.safe_load(RULES_PATH.read_text(encoding="utf-8"))


def _rule_matches(rule: dict[str, Any], text: str) -> tuple[bool, str]:
    low = (text or "").lower()
    if "[SCANNED PAGE" in (text or ""):
        return False, ""

    if rule.get("finding_type") == "missing_information":
        kws = [k.lower() for k in rule.get("keywords", [])]
        req = [r.lower() for r in rule.get("required_co_terms", [])]
        if any(k in low for k in kws) and not any(r in low for r in req):
            return True, f"Mentions '{kws[0]}' without specifying {req}."
        return False, ""

    for pat in rule.get("patterns", []):
        m = re.search(pat, text, flags=re.IGNORECASE | re.DOTALL)
        if m:
            return True, m.group(0)

    kw_hits = [k for k in rule.get("keywords", []) if k.lower() in low]
    if len(kw_hits) >= 2:
        return True, ", ".join(kw_hits)
    return False, ""


def _best_quote(text: str, trigger: str) -> str:
    sentences = [s.strip() for s in re.split(r"(?<=[.?!;\n])\s+", text or "") if s.strip()]
    if not sentences:
        return (text or "")[:300]
    trig = (trigger or "").lower()
    for s in sentences:
        if trig and trig[:18] in s.lower():
            return s[:500]
    return sentences[0][:500]


def run_full_clause_audit(
    db: Session,
    *,
    document_id: str,
    owner_id: str,
    batch_size: int = 8,
    existing_audit_id: str | None = None,
) -> Audit:
    """Scan every persisted clause chunk in bounded batches and persist verified findings."""
    doc = get_document_for_owner(db, document_id, owner_id)
    if doc is None:
        raise ValueError("Document not found for owner.")

    chunks = list_chunks_for_document(db, document_id, owner_id)
    cfg = load_risk_rules()
    categories = cfg.get("categories", {})
    if doc.doc_type in categories:
        rules = list(categories[doc.doc_type].get("rules", []))
    else:
        rules = [r for cat in categories.values() for r in cat.get("rules", [])]

    if existing_audit_id:
        audit = db.get(Audit, existing_audit_id)
        if audit is None or audit.owner_id != owner_id:
            raise ValueError("Audit not found for owner.")
        audit.status = "running"
    else:
        audit = Audit(document_id=document_id, owner_id=owner_id, status="running")
        db.add(audit)
    db.commit()
    db.refresh(audit)

    clauses_total = len(chunks)
    clauses_scanned = 0
    dropped_claims = 0
    injection_flags: list[str] = []
    seen_pairs: set[tuple[str, str]] = set()
    created_findings: list[Finding] = []
    allowed_map = {ch.chunk_id: ch for ch in chunks}

    for start in range(0, clauses_total, max(1, batch_size)):
        batch = chunks[start : start + batch_size]
        for ch in batch:
            clauses_scanned += 1
            inj = detect_prompt_injection(ch.raw_text)
            if inj:
                injection_flags.append(f"{ch.chunk_id}: {', '.join(inj)}")

            for rule in rules:
                matched, trigger = _rule_matches(rule, ch.raw_text)
                if not matched:
                    continue
                pair = (rule["id"], ch.chunk_id)
                if pair in seen_pairs:
                    continue

                quote = _best_quote(ch.raw_text, trigger)
                claim_text = quote if rule.get("finding_type") != "missing_information" else f"{rule['title']}: {quote}"
                ver = verify_claim(
                    LLMClaimDraft(text=claim_text, evidence_ids=[ch.chunk_id], quote=quote),
                    allowed_chunks=allowed_map,
                    allow_repair=True,
                )
                if not ver.is_supported:
                    dropped_claims += 1
                    continue

                seen_pairs.add(pair)
                cit = create_citation_from_chunk(db, owner_id, document_id, ch)
                needs_review = bool(rule.get("requires_review", False)) or ver.requires_review or (rule.get("severity") == "high")

                rationale = rule["rationale"]
                if ch.has_uncertain_ocr:
                    rationale += " [Warning: source span has uncertain OCR — manual check required.]"

                finding = Finding(
                    audit_id=audit.id,
                    owner_id=owner_id,
                    rule_id=rule["id"],
                    title=rule["title"],
                    finding_type=rule.get("finding_type", "risk"),
                    severity=rule.get("severity", "medium"),
                    rationale=rationale,
                    rationale_hi=to_hindi_explanation(rationale, context_key=rule["title"]),
                    evidence_ids=[ch.chunk_id],
                    citation_ids=[cit.id],
                    raw_quote=ver.repaired_quote or quote,
                    support_status=ver.support_status,
                    verification_reason=ver.reason,
                    requires_review=needs_review,
                )
                db.add(finding)
                db.flush()
                created_findings.append(finding)

                record_claim(
                    db,
                    document_id=document_id,
                    owner_id=owner_id,
                    audit_id=audit.id,
                    text=f"{rule['title']} — {quote}",
                    evidence_ids=[ch.chunk_id],
                    support_status=ver.support_status,
                    verification_reason=ver.reason,
                )

    high_risk = sum(1 for f in created_findings if f.severity == "high")
    coverage = round(clauses_scanned / clauses_total, 4) if clauses_total > 0 else 0.0
    logger.info(
        "Audit complete doc=%s scanned=%d/%d coverage=%.2f findings=%d dropped=%d injections=%d",
        document_id,
        clauses_scanned,
        clauses_total,
        coverage,
        len(created_findings),
        dropped_claims,
        len(injection_flags),
    )

    summary = (
        f"Scanned {clauses_scanned}/{clauses_total} clauses ({coverage * 100:.0f}% coverage). "
        f"Flagged {len(created_findings)} verified item(s) ({high_risk} high severity). "
        "Flags are not definitive legal judgments; high-risk and uncertain findings require human review."
    )
    if injection_flags:
        summary += f" Ignored {len(injection_flags)} untrusted instruction pattern(s) inside document text."

    audit.status = "complete"
    audit.clauses_total = clauses_total
    audit.clauses_scanned = clauses_scanned
    audit.coverage_ratio = coverage
    audit.findings_count = len(created_findings)
    audit.high_risk_count = high_risk
    audit.dropped_claims_count = dropped_claims
    audit.prompt_injection_flags = injection_flags
    audit.summary = summary
    audit.summary_hi = to_hindi_explanation(summary)
    audit.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(audit)
    return audit
