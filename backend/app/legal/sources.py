"""Loader & query helpers for curated official policy sources."""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import REPO_ROOT
from app.models.entities import LegalSource
from app.security import sha256_bytes

DEFAULT_SEED_PATH = REPO_ROOT / "data" / "policy_sources" / "sources.json"


def seed_legal_sources(db: Session, seed_path: Path | None = None) -> int:
    path = seed_path or DEFAULT_SEED_PATH
    if not path.is_file():
        return 0
    items = json.loads(path.read_text(encoding="utf-8"))
    added = 0
    for it in items:
        exists = db.execute(select(LegalSource).where(LegalSource.source_key == it["source_key"])).scalar_one_or_none()
        if exists is not None:
            continue
        checksum = sha256_bytes(f"{it['source_key']}|{it['version']}|{it['summary_text']}".encode("utf-8"))
        db.add(
            LegalSource(
                source_key=it["source_key"],
                authority=it["authority"],
                title=it["title"],
                url=it["url"],
                jurisdiction=it.get("jurisdiction", "India"),
                category=it["category"],
                topic=it["topic"],
                version=it["version"],
                checksum=checksum,
                retrieval_date=it["retrieval_date"],
                effective_from=it.get("effective_from"),
                effective_to=it.get("effective_to"),
                validity_status=it.get("validity_status", "unknown"),
                summary_text=it["summary_text"],
                review_notes=it.get("review_notes"),
            )
        )
        added += 1
    db.commit()
    return added


def list_legal_sources(
    db: Session,
    *,
    jurisdiction: str | None = None,
    category: str | None = None,
    topic: str | None = None,
    validity_status: str | None = None,
) -> list[LegalSource]:
    stmt = select(LegalSource)
    if jurisdiction:
        stmt = stmt.where(LegalSource.jurisdiction == jurisdiction)
    if category:
        stmt = stmt.where(LegalSource.category == category)
    if topic:
        stmt = stmt.where(LegalSource.topic == topic)
    if validity_status:
        stmt = stmt.where(LegalSource.validity_status == validity_status)
    return list(db.execute(stmt.order_by(LegalSource.category.asc(), LegalSource.version.desc())).scalars().all())
