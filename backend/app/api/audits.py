"""Day 5 — Full-clause risk audit endpoints (/documents/{id}/audit, /audits/{id})."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db import get_db
from app.models.entities import Audit, User
from app.rate_limit import enforce_rate_limit
from app.repositories.audits import (
    get_audit_for_owner,
    get_citations_by_ids,
    list_audits_for_document,
    list_findings_for_audit,
)
from app.repositories.documents import get_document_for_owner
from app.schemas.answer import CitationOut
from app.schemas.audit import AuditOut, AuditRequest, FindingOut
from app.workers.tasks import enqueue_audit_job

router = APIRouter(tags=["audits"])


def _serialize_audit(db: Session, audit: Audit, owner_id: str) -> AuditOut:
    findings = list_findings_for_audit(db, audit.id, owner_id)
    cit_ids = [cid for f in findings for cid in (f.citation_ids or [])]
    cit_map = get_citations_by_ids(db, cit_ids, owner_id)

    finding_outs: list[FindingOut] = []
    for f in findings:
        cits = [
            CitationOut(
                citation_id=c.id,
                evidence_id=c.evidence_id,
                page=c.page,
                start_line=c.start_line,
                end_line=c.end_line,
                raw_quote=c.raw_quote,
                bboxes=c.bboxes or [],
                spans=c.spans or [],
                ocr_uncertain=c.ocr_uncertain,
            )
            for cid in (f.citation_ids or [])
            if (c := cit_map.get(cid)) is not None
        ]
        finding_outs.append(
            FindingOut(
                id=f.id,
                rule_id=f.rule_id,
                title=f.title,
                finding_type=f.finding_type,
                severity=f.severity,
                rationale=f.rationale,
                rationale_hi=f.rationale_hi,
                evidence_ids=f.evidence_ids or [],
                citation_ids=f.citation_ids or [],
                citations=cits,
                raw_quote=f.raw_quote,
                support_status=f.support_status,
                verification_reason=f.verification_reason,
                requires_review=f.requires_review,
                policy_comparison=f.policy_comparison,
            )
        )

    return AuditOut(
        id=audit.id,
        document_id=audit.document_id,
        status=audit.status,
        clauses_total=audit.clauses_total,
        clauses_scanned=audit.clauses_scanned,
        coverage_ratio=audit.coverage_ratio,
        findings_count=audit.findings_count,
        high_risk_count=audit.high_risk_count,
        dropped_claims_count=audit.dropped_claims_count,
        prompt_injection_flags=audit.prompt_injection_flags or [],
        summary=audit.summary,
        summary_hi=audit.summary_hi,
        findings=finding_outs,
        created_at=audit.created_at,
        completed_at=audit.completed_at,
    )


@router.post("/documents/{document_id}/audit", response_model=AuditOut, status_code=status.HTTP_201_CREATED)
def trigger_audit(
    document_id: str,
    request: Request,
    payload: AuditRequest = AuditRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    enforce_rate_limit(request, "heavy")
    doc = get_document_for_owner(db, document_id, current_user.id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    if doc.status != "ready":
        raise HTTPException(status_code=409, detail=f"Document is not ready for audit (status='{doc.status}').")

    audit = Audit(document_id=doc.id, owner_id=current_user.id, status="queued")
    db.add(audit)
    db.commit()
    db.refresh(audit)

    enqueue_audit_job(doc.id, current_user.id, audit.id, batch_size=payload.batch_size)
    db.expire_all()
    refreshed = get_audit_for_owner(db, audit.id, current_user.id) or audit
    return _serialize_audit(db, refreshed, current_user.id)


@router.get("/documents/{document_id}/audits", response_model=list[AuditOut])
def list_document_audits(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = get_document_for_owner(db, document_id, current_user.id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return [_serialize_audit(db, a, current_user.id) for a in list_audits_for_document(db, doc.id, current_user.id)]


@router.get("/audits/{audit_id}", response_model=AuditOut)
def get_audit(
    audit_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    audit = get_audit_for_owner(db, audit_id, current_user.id)
    if audit is None:
        raise HTTPException(status_code=404, detail="Audit not found.")
    return _serialize_audit(db, audit, current_user.id)
