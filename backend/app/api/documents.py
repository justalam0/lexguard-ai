"""Owner-isolated document upload, parsing, line/chunk inspection, private fetch, and delete endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db import get_db
from app.ingestion.chunker import chunk_lines
from app.ingestion.indexer import index_document_chunks
from app.ingestion.pdf_parser import PDFValidationError, parse_pdf_bytes
from app.models.entities import Document, User
from app.repositories.chunks import (
    count_lines_and_chunks,
    list_chunks_for_document,
    list_lines_for_document,
    replace_chunks,
    replace_extraction_lines,
)
from app.repositories.documents import (
    create_document,
    delete_document_for_owner,
    get_document_for_owner,
    list_documents_for_owner,
)
from app.retrieval.vector_store import get_vector_store
from app.security import sanitize_filename
from app.storage import PrivateStorage

router = APIRouter(prefix="/documents", tags=["documents"])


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
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    doc_type: str = Form(default="rental"),
    jurisdiction: str = Form(default="India"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    content = await file.read()
    try:
        parsed = parse_pdf_bytes(content)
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
        page_count=parsed.page_count,
        doc_type=doc_type.strip().lower(),
        jurisdiction=jurisdiction.strip(),
        status="parsed",
        ocr_pages_count=parsed.ocr_pages_count,
        has_uncertain_ocr=parsed.has_uncertain_ocr,
        warnings=parsed.warnings,
    )

    chunks = chunk_lines(parsed.lines)
    replace_extraction_lines(db, doc.id, current_user.id, parsed.lines)
    replace_chunks(db, doc.id, current_user.id, chunks)
    index_document_chunks(db, document_id=doc.id, owner_id=current_user.id)
    db.refresh(doc)
    return _doc_dict(doc, db)


@router.post("/{document_id}/index")
def reindex_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = get_document_for_owner(db, document_id, current_user.id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return index_document_chunks(db, document_id=doc.id, owner_id=current_user.id)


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


@router.get("/{document_id}/file")
def download_document(document_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = get_document_for_owner(db, document_id, current_user.id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    data = PrivateStorage().read_bytes(doc.file_key, expected_owner_id=current_user.id)
    return Response(
        content=data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{sanitize_filename(doc.original_filename)}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/{document_id}")
def delete_document(document_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = get_document_for_owner(db, document_id, current_user.id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    file_deleted = PrivateStorage().delete(doc.file_key, expected_owner_id=current_user.id)
    try:
        get_vector_store().delete_document_vectors(owner_id=current_user.id, document_id=doc.id)
    except Exception:
        pass
    delete_document_for_owner(db, doc.id, current_user.id)
    return {"deleted": True, "document_id": document_id, "file_deleted": file_deleted}
