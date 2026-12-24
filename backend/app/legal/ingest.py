"""Manual ingestion, refresh, and review workflow for official policy references."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import LegalSource
from app.security import sha256_bytes


def upsert_legal_source(db: Session, payload: dict) -> LegalSource:
    checksum = sha256_bytes(f"{payload['source_key']}|{payload['version']}|{payload['summary_text']}".encode("utf-8"))
    existing = db.execute(select(LegalSource).where(LegalSource.source_key == payload["source_key"])).scalar_one_or_none()
    if existing is not None:
        for k in ("authority", "title", "url", "jurisdiction", "category", "topic", "version", "retrieval_date", "effective_from", "effective_to", "validity_status", "summary_text", "review_notes"):
            if k in payload:
                setattr(existing, k, payload[k])
        existing.checksum = checksum
        db.commit()
        db.refresh(existing)
        return existing

    src = LegalSource(
        source_key=payload["source_key"],
        authority=payload["authority"],
        title=payload["title"],
        url=payload["url"],
        jurisdiction=payload.get("jurisdiction", "India"),
        category=payload["category"],
        topic=payload["topic"],
        version=payload["version"],
        checksum=checksum,
        retrieval_date=payload["retrieval_date"],
        effective_from=payload.get("effective_from"),
        effective_to=payload.get("effective_to"),
        validity_status=payload.get("validity_status", "unknown"),
        summary_text=payload["summary_text"],
        review_notes=payload.get("review_notes"),
    )
    db.add(src)
    db.commit()
    db.refresh(src)
    return src


def review_legal_source(db: Session, source_id: str, *, validity_status: str, review_notes: str = "") -> LegalSource | None:
    src = db.get(LegalSource, source_id)
    if src is None:
        return None
    src.validity_status = validity_status
    src.review_notes = review_notes
    db.commit()
    db.refresh(src)
    return src
