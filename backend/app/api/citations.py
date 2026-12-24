"""Authoritative citation resolution endpoint (owner-isolated)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db import get_db
from app.models.entities import Citation, User
from app.schemas.answer import CitationOut

router = APIRouter(prefix="/citations", tags=["citations"])


@router.get("/{citation_id}", response_model=CitationOut)
def get_citation(
    citation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cit = db.execute(
        select(Citation).where(Citation.id == citation_id, Citation.owner_id == current_user.id)
    ).scalar_one_or_none()
    if cit is None:
        raise HTTPException(status_code=404, detail="Citation not found.")
    return CitationOut(
        citation_id=cit.id,
        evidence_id=cit.evidence_id,
        page=cit.page,
        start_line=cit.start_line,
        end_line=cit.end_line,
        raw_quote=cit.raw_quote,
        bboxes=cit.bboxes or [],
        spans=cit.spans or [],
        ocr_uncertain=cit.ocr_uncertain,
    )
