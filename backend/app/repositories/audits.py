"""Owner-scoped repository for Audit, Finding, Claim, and Citation records."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Audit, Citation, Claim, Finding


def get_audit_for_owner(db: Session, audit_id: str, owner_id: str) -> Audit | None:
    return db.execute(
        select(Audit).where(Audit.id == audit_id, Audit.owner_id == owner_id)
    ).scalar_one_or_none()


def list_audits_for_document(db: Session, document_id: str, owner_id: str) -> list[Audit]:
    return list(
        db.execute(
            select(Audit)
            .where(Audit.document_id == document_id, Audit.owner_id == owner_id)
            .order_by(Audit.created_at.desc())
        ).scalars().all()
    )


def list_findings_for_audit(db: Session, audit_id: str, owner_id: str) -> list[Finding]:
    return list(
        db.execute(
            select(Finding).where(Finding.audit_id == audit_id, Finding.owner_id == owner_id)
        ).scalars().all()
    )


def get_citations_by_ids(db: Session, citation_ids: list[str], owner_id: str) -> dict[str, Citation]:
    if not citation_ids:
        return {}
    rows = db.execute(
        select(Citation).where(Citation.id.in_(citation_ids), Citation.owner_id == owner_id)
    ).scalars().all()
    return {row.id: row for row in rows}


def create_citation_from_chunk(db: Session, owner_id: str, document_id: str, chunk: Any) -> Citation:
    """Resolve authoritative page/line/bbox citation directly from stored Chunk spans."""
    spans = chunk.spans if hasattr(chunk, "spans") else chunk.get("spans", [])
    chunk_id = chunk.chunk_id if hasattr(chunk, "chunk_id") else chunk["chunk_id"]
    raw_text = chunk.raw_text if hasattr(chunk, "raw_text") else chunk.get("raw_text", "")
    ocr_unc = bool(
        chunk.has_uncertain_ocr if hasattr(chunk, "has_uncertain_ocr") else chunk.get("has_uncertain_ocr", False)
    )
    first = spans[0] if spans else {"page": 1, "start_line": 1, "end_line": 1, "bboxes": []}
    cit = Citation(
        document_id=document_id,
        owner_id=owner_id,
        evidence_id=chunk_id,
        page=int(first.get("page", 1)),
        start_line=int(first.get("start_line", 1)),
        end_line=int(first.get("end_line", 1)),
        raw_quote=raw_text[:2000],
        bboxes=first.get("bboxes", []),
        spans=spans,
        ocr_uncertain=ocr_unc,
    )
    db.add(cit)
    db.flush()
    return cit


def record_claim(
    db: Session,
    *,
    document_id: str,
    owner_id: str,
    text: str,
    evidence_ids: list[str],
    support_status: str,
    verification_reason: str,
    audit_id: str | None = None,
) -> Claim:
    claim = Claim(
        document_id=document_id,
        owner_id=owner_id,
        audit_id=audit_id,
        text=text,
        evidence_ids=evidence_ids,
        support_status=support_status,
        verification_reason=verification_reason,
    )
    db.add(claim)
    db.flush()
    return claim
