"""Owner-scoped database repository for Document records."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Document


def create_document(db: Session, **kwargs) -> Document:
    doc = Document(**kwargs)
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc


def get_document_for_owner(db: Session, document_id: str, owner_id: str) -> Document | None:
    return db.execute(
        select(Document).where(Document.id == document_id, Document.owner_id == owner_id)
    ).scalar_one_or_none()


def list_documents_for_owner(db: Session, owner_id: str) -> list[Document]:
    return list(
        db.execute(
            select(Document).where(Document.owner_id == owner_id).order_by(Document.created_at.desc())
        ).scalars().all()
    )


def delete_document_for_owner(db: Session, document_id: str, owner_id: str) -> Document | None:
    doc = get_document_for_owner(db, document_id, owner_id)
    if doc is None:
        return None
    db.delete(doc)
    db.commit()
    return doc
