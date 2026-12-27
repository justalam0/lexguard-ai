"""Owner-isolated document upload, async job status, retry, lines/chunks, file fetch, and delete endpoints."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.config import get_settings
from app.db import get_db
from app.ingestion.indexer import index_document_chunks
from app.ingestion.pdf_parser import PDFValidationError, validate_pdf_bytes
from app.models.entities import Document, User
from app.rate_limit import enforce_rate_limit
from app.repositories.chunks import count_lines_and_chunks, list_chunks_for_document, list_lines_for_document
from app.repositories.documents import (
    create_document,
    delete_document_for_owner,
    get_document_for_owner,
    list_documents_for_owner,
)
from app.retrieval.vector_store import get_vector_store
from app.security import (
    create_signed_download_token,
    decode_access_token,
    sanitize_filename,
    verify_signed_download_token,
)
from app.storage import PrivateStorage
from app.workers.tasks import enqueue_ingest_job

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["documents"])
_UPLOAD_CHUNK_BYTES = 64 * 1024


async def _read_upload_bounded(file: UploadFile, max_bytes: int) -> bytes:
    """Stream upload in bounded chunks so oversized files cannot exhaust RAM."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(_UPLOAD_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"PDF exceeds maximum allowed upload size ({max_bytes // (1024 * 1024)} MB).",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _doc_dict(d: Document, db: Session | None = None) -> dict:
    payload = {
        "id": d.id,
        "title": d.title,
        "original_filename": d.original_filename,
        "checksum": d.checksum,
        "size_bytes": d.size_bytes,
        "page_count": d.page_count,
        "doc_type": d.doc_type,
        "jurisdiction": d.jurisdiction,
        "status": d.status,
        "progress": d.progress,
        "error_message": d.error_message,
        "job_id": d.job_id,
        "ocr_pages_count": d.ocr_pages_count,
        "has_uncertain_ocr": d.has_uncertain_ocr,
        "warnings": d.warnings or [],
        "embedding_model": d.embedding_model,
    }
    if db is not None:
        line_count, chunk_count = count_lines_and_chunks(db, d.id, d.owner_id)
        payload["line_count"] = line_count
        payload["chunk_count"] = chunk_count
    return payload


@router.post("", status_code=status.HTTP_201_CREATED)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    doc_type: str = Form(default="rental"),
    jurisdiction: str = Form(default="India"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    enforce_rate_limit(request, "upload")
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    content = await _read_upload_bounded(file, max_bytes)
    try:
        page_count = validate_pdf_bytes(content)
    except PDFValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    safe_name = sanitize_filename(file.filename or "document.pdf")
    file_key, checksum = PrivateStorage().put_document(current_user.id, safe_name, content)
    doc = create_document(
        db,
        owner_id=current_user.id,
        title=(title or safe_name.rsplit(".", 1)[0].replace("_", " ")).strip()[:255],
        original_filename=safe_name,
        file_key=file_key,
        checksum=checksum,
        size_bytes=len(content),
        page_count=page_count,
        doc_type=doc_type.strip().lower(),
        jurisdiction=jurisdiction.strip(),
        status="queued",
        progress=5,
        warnings=[],
    )

    job_id = enqueue_ingest_job(doc.id, current_user.id)
    db.expire_all()
    refreshed = get_document_for_owner(db, doc.id, current_user.id) or doc
    refreshed.job_id = job_id
    db.commit()
    db.refresh(refreshed)
    return _doc_dict(refreshed, db)


@router.get("/{document_id}/status")
def get_document_status(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = get_document_for_owner(db, document_id, current_user.id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    line_count, chunk_count = count_lines_and_chunks(db, doc.id, current_user.id)
    return {
        "document_id": doc.id,
        "status": doc.status,
        "progress": doc.progress,
        "job_id": doc.job_id,
        "warnings": doc.warnings or [],
        "error_message": doc.error_message,
        "page_count": doc.page_count,
        "line_count": line_count,
        "chunk_count": chunk_count,
        "has_uncertain_ocr": doc.has_uncertain_ocr,
    }


@router.post("/{document_id}/retry")
def retry_document_processing(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = get_document_for_owner(db, document_id, current_user.id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    doc.status = "queued"
    doc.progress = 5
    doc.error_message = ""
    db.commit()
    job_id = enqueue_ingest_job(doc.id, current_user.id, force=True)
    db.expire_all()
    refreshed = get_document_for_owner(db, doc.id, current_user.id) or doc
    refreshed.job_id = job_id
    db.commit()
    db.refresh(refreshed)
    return _doc_dict(refreshed, db)


@router.post("/{document_id}/index")
def reindex_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = get_document_for_owner(db, document_id, current_user.id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    res = index_document_chunks(db, document_id=doc.id, owner_id=current_user.id)
    # Restore ready state after idempotent vector re-index.
    doc.status = "ready"
    doc.progress = 100
    db.commit()
    return res


@router.get("")
def list_documents(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [_doc_dict(d, db) for d in list_documents_for_owner(db, current_user.id)]


@router.get("/{document_id}")
def get_document(document_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = get_document_for_owner(db, document_id, current_user.id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return _doc_dict(doc, db)


@router.get("/{document_id}/lines")
def get_document_lines(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = get_document_for_owner(db, document_id, current_user.id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return [
        {
            "line_id": ln.line_id,
            "page": ln.page,
            "line_number": ln.line_number,
            "reading_order": ln.reading_order,
            "block_number": ln.block_number,
            "raw_text": ln.raw_text,
            "bbox": ln.bbox,
            "page_width": ln.page_width,
            "page_height": ln.page_height,
            "source_kind": ln.source_kind,
            "ocr_confidence": ln.ocr_confidence,
            "is_uncertain": ln.is_uncertain,
        }
        for ln in list_lines_for_document(db, doc.id, current_user.id)
    ]


@router.get("/{document_id}/chunks")
def get_document_chunks(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = get_document_for_owner(db, document_id, current_user.id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return [
        {
            "chunk_id": ch.chunk_id,
            "chunk_index": ch.chunk_index,
            "clause_heading": ch.clause_heading,
            "clause_number": ch.clause_number,
            "line_ids": ch.line_ids,
            "spans": ch.spans,
            "raw_text": ch.raw_text,
            "token_count": ch.token_count,
            "has_uncertain_ocr": ch.has_uncertain_ocr,
            "content_hash": ch.content_hash,
            "chunk_version": ch.chunk_version,
        }
        for ch in list_chunks_for_document(db, doc.id, current_user.id)
    ]


@router.get("/{document_id}/signed-url")
def get_signed_document_url(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = get_document_for_owner(db, document_id, current_user.id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    tok = create_signed_download_token("document", doc.id, current_user.id, ttl_seconds=300)
    return {"url": f"/documents/{doc.id}/file?token={tok}", "expires_in_seconds": 300}


@router.get("/{document_id}/file")
def download_document(
    document_id: str,
    token: str | None = Query(default=None),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    owner_id: str | None = None
    if token:
        owner_id = verify_signed_download_token(token, "document", document_id)
    if owner_id is None and authorization and authorization.lower().startswith("bearer "):
        payload = decode_access_token(authorization.split(" ", 1)[1].strip())
        if payload:
            user = db.get(User, payload["sub"])
            if user and user.is_active:
                owner_id = user.id
    if owner_id is None:
        raise HTTPException(status_code=401, detail="Valid Bearer token or signed URL required.")

    doc = get_document_for_owner(db, document_id, owner_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    data = PrivateStorage().read_bytes(doc.file_key, expected_owner_id=owner_id)
    return Response(
        content=data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{sanitize_filename(doc.original_filename)}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/{document_id}")
def delete_document(document_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = get_document_for_owner(db, document_id, current_user.id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    storage = PrivateStorage()
    file_deleted = storage.delete(doc.file_key, expected_owner_id=current_user.id)
    reports_deleted = storage.delete_document_reports(current_user.id, doc.id)
    vectors_deleted = False
    try:
        get_vector_store().delete_document_vectors(owner_id=current_user.id, document_id=doc.id)
        vectors_deleted = True
    except Exception as exc:
        logger.warning("Vector cleanup failed for doc=%s owner=%s: %s", doc.id, current_user.id, exc)
        vectors_deleted = False
    delete_document_for_owner(db, doc.id, current_user.id)
    return {
        "deleted": True,
        "document_id": document_id,
        "file_deleted": file_deleted,
        "reports_deleted": reports_deleted,
        "vectors_deleted": vectors_deleted,
    }
