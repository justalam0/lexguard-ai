"""Day 1 owner-isolated document upload, listing, private fetch, and delete endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.config import get_settings
from app.db import get_db
from app.models.entities import Document, User
from app.repositories.documents import (
    create_document,
    delete_document_for_owner,
    get_document_for_owner,
    list_documents_for_owner,
)
from app.security import sanitize_filename
from app.storage import PrivateStorage

router = APIRouter(prefix="/documents", tags=["documents"])


def _doc_dict(d: Document) -> dict:
    return {
        "id": d.id,
        "title": d.title,
        "original_filename": d.original_filename,
        "checksum": d.checksum,
        "size_bytes": d.size_bytes,
        "doc_type": d.doc_type,
        "jurisdiction": d.jurisdiction,
        "status": d.status,
    }


def _basic_validate_pdf(content: bytes, max_mb: int) -> None:
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > max_mb * 1024 * 1024:
        raise HTTPException(status_code=400, detail=f"File exceeds {max_mb} MB limit.")
    if not content[:1024].lstrip().startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="Invalid file signature: expected a PDF file.")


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
    _basic_validate_pdf(content, get_settings().max_upload_mb)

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
        doc_type=doc_type.strip().lower(),
        jurisdiction=jurisdiction.strip(),
        status="uploaded",
    )
    return _doc_dict(doc)


@router.get("")
def list_documents(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [_doc_dict(d) for d in list_documents_for_owner(db, current_user.id)]


@router.get("/{document_id}")
def get_document(document_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = get_document_for_owner(db, document_id, current_user.id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return _doc_dict(doc)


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
    delete_document_for_owner(db, doc.id, current_user.id)
    return {"deleted": True, "document_id": document_id, "file_deleted": file_deleted}
