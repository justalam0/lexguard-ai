"""Owner-isolated PDF audit report export endpoints (Day 8).

Supports Bearer JWT auth and short-lived HMAC-signed URLs for safe browser downloads.
Persists generated reports under owner-isolated storage so document deletion cleans them up.

Author: Mohd Mehtab Alam
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.audits import _serialize_audit
from app.api.dependencies import get_current_user
from app.db import get_db
from app.models.entities import Audit, User
from app.rate_limit import enforce_rate_limit
from app.reports.render import render_audit_report_pdf
from app.repositories.audits import get_audit_for_owner, list_audits_for_document
from app.repositories.documents import get_document_for_owner
from app.security import (
    create_signed_download_token,
    decode_access_token,
    sanitize_filename,
    verify_signed_download_token,
)
from app.storage import PrivateStorage

router = APIRouter(tags=["reports"])


def _resolve_report_owner(
    *,
    audit_id: str,
    token: str | None,
    authorization: str | None,
    db: Session,
) -> str:
    owner_id: str | None = None
    if token:
        owner_id = verify_signed_download_token(token, "report", audit_id)
    if owner_id is None and authorization and authorization.lower().startswith("bearer "):
        payload = decode_access_token(authorization.split(" ", 1)[1].strip())
        if payload:
            user = db.get(User, payload["sub"])
            if user and user.is_active:
                owner_id = user.id
    if owner_id is None:
        raise HTTPException(status_code=401, detail="Valid Bearer token or signed URL required.")
    return owner_id


def _build_report_response(db: Session, audit: Audit, owner_id: str) -> Response:
    doc = get_document_for_owner(db, audit.document_id, owner_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")

    audit_data = _serialize_audit(db, audit, owner_id).model_dump()
    doc_data = {
        "id": doc.id,
        "title": doc.title,
        "original_filename": doc.original_filename,
        "checksum": doc.checksum,
        "size_bytes": doc.size_bytes,
        "page_count": doc.page_count,
        "doc_type": doc.doc_type,
        "jurisdiction": doc.jurisdiction,
        "status": doc.status,
        "has_uncertain_ocr": doc.has_uncertain_ocr,
        "warnings": doc.warnings or [],
    }
    pdf_bytes = render_audit_report_pdf(document=doc_data, audit=audit_data)

    # Persist under owner-scoped private storage so deletion cleans up report artifacts cleanly.
    PrivateStorage().put_report(owner_id, doc.id, audit.id, pdf_bytes)

    safe_stem = sanitize_filename(doc.original_filename).rsplit(".", 1)[0]
    download_name = sanitize_filename(f"lexguard_audit_{safe_stem}.pdf")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{download_name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/audits/{audit_id}/report/signed-url")
def get_signed_report_url(
    audit_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    audit = get_audit_for_owner(db, audit_id, current_user.id)
    if audit is None:
        raise HTTPException(status_code=404, detail="Audit not found.")
    tok = create_signed_download_token("report", audit.id, current_user.id, ttl_seconds=300)
    return {"url": f"/audits/{audit.id}/report?token={tok}", "expires_in_seconds": 300}


@router.get("/audits/{audit_id}/report")
def download_audit_report(
    audit_id: str,
    request: Request,
    token: str | None = Query(default=None),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    enforce_rate_limit(request, "heavy")
    owner_id = _resolve_report_owner(
        audit_id=audit_id,
        token=token,
        authorization=authorization,
        db=db,
    )
    audit = get_audit_for_owner(db, audit_id, owner_id)
    if audit is None:
        raise HTTPException(status_code=404, detail="Audit not found.")
    return _build_report_response(db, audit, owner_id)


@router.get("/documents/{document_id}/report")
def download_latest_document_report(
    document_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    enforce_rate_limit(request, "heavy")
    doc = get_document_for_owner(db, document_id, current_user.id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    audits = list_audits_for_document(db, doc.id, current_user.id)
    if not audits:
        raise HTTPException(status_code=404, detail="No completed audit found for this document.")
    return _build_report_response(db, audits[0], current_user.id)
