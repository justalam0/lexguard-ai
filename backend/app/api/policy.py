"""Official versioned policy KB endpoints and separate contract-vs-policy comparison."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_admin
from app.db import get_db
from app.intelligence.policy_compare import compare_document_with_policy
from app.legal.ingest import review_legal_source, upsert_legal_source
from app.legal.sources import list_legal_sources
from app.models.entities import User
from app.repositories.audits import list_audits_for_document, list_findings_for_audit
from app.repositories.documents import get_document_for_owner

router = APIRouter(tags=["policy"])


class PolicySourceIn(BaseModel):
    source_key: str = Field(..., min_length=3, max_length=96)
    authority: str = Field(..., min_length=2, max_length=120)
    title: str = Field(..., min_length=3, max_length=255)
    url: str = Field(..., min_length=8, max_length=512)
    jurisdiction: str = "India"
    category: Literal["rental", "employment", "insurance", "compliance"]
    topic: str
    version: str
    retrieval_date: str
    effective_from: str | None = None
    effective_to: str | None = None
    validity_status: Literal["verified", "superseded", "unknown"] = "unknown"
    summary_text: str = Field(..., min_length=10)
    review_notes: str | None = None


class PolicyReviewIn(BaseModel):
    validity_status: Literal["verified", "superseded", "unknown"]
    review_notes: str = ""


class PolicyCompareIn(BaseModel):
    jurisdiction: str = "India"
    as_of_date: str | None = None
    include_unknown: bool = False


def _serialize_source(s) -> dict:
    return {
        "id": s.id,
        "source_key": s.source_key,
        "authority": s.authority,
        "title": s.title,
        "url": s.url,
        "jurisdiction": s.jurisdiction,
        "category": s.category,
        "topic": s.topic,
        "version": s.version,
        "checksum": s.checksum,
        "retrieval_date": s.retrieval_date,
        "effective_from": s.effective_from,
        "effective_to": s.effective_to,
        "validity_status": s.validity_status,
        "summary_text": s.summary_text,
        "review_notes": s.review_notes,
    }


@router.get("/policy/sources")
def get_policy_sources(
    jurisdiction: str | None = Query(default=None),
    category: str | None = Query(default=None),
    topic: str | None = Query(default=None),
    validity_status: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    return [
        _serialize_source(s)
        for s in list_legal_sources(db, jurisdiction=jurisdiction, category=category, topic=topic, validity_status=validity_status)
    ]


@router.post("/policy/sources", status_code=status.HTTP_201_CREATED)
def add_or_refresh_policy_source(
    payload: PolicySourceIn,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    _ = current_user
    return _serialize_source(upsert_legal_source(db, payload.model_dump()))


@router.post("/policy/sources/{source_id}/review")
def review_source(
    source_id: str,
    payload: PolicyReviewIn,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    _ = current_user
    src = review_legal_source(db, source_id, validity_status=payload.validity_status, review_notes=payload.review_notes)
    if src is None:
        raise HTTPException(status_code=404, detail="Policy source not found.")
    return _serialize_source(src)


@router.post("/documents/{document_id}/policy-compare")
def policy_compare(
    document_id: str,
    payload: PolicyCompareIn = PolicyCompareIn(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = get_document_for_owner(db, document_id, current_user.id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    if doc.status != "ready":
        raise HTTPException(status_code=409, detail=f"Document is not ready (status='{doc.status}').")
    audits = list_audits_for_document(db, doc.id, current_user.id)
    if not audits:
        raise HTTPException(status_code=409, detail="Run a document audit before comparing with official policy sources.")
    findings = list_findings_for_audit(db, audits[0].id, current_user.id)
    return compare_document_with_policy(
        db,
        doc,
        findings,
        jurisdiction=payload.jurisdiction,
        as_of_date=payload.as_of_date,
        include_unknown=payload.include_unknown,
    )
