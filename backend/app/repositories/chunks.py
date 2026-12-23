"""Owner-scoped database repository for ExtractionLine and Chunk records."""

from __future__ import annotations

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.entities import Chunk, ExtractionLine


def replace_extraction_lines(
    db: Session,
    document_id: str,
    owner_id: str,
    lines: list[dict],
) -> list[ExtractionLine]:
    """Idempotently replace all extracted lines for a document."""
    db.execute(
        delete(ExtractionLine).where(
            ExtractionLine.document_id == document_id,
            ExtractionLine.owner_id == owner_id,
        )
    )
    records = [
        ExtractionLine(
            document_id=document_id,
            owner_id=owner_id,
            line_id=item["line_id"],
            page=int(item["page"]),
            line_number=int(item["line_number"]),
            reading_order=int(item["reading_order"]),
            block_number=int(item.get("block_number", 0)),
            raw_text=item["raw_text"],
            bbox=item.get("bbox", []),
            page_width=float(item.get("page_width", 595.0)),
            page_height=float(item.get("page_height", 842.0)),
            source_kind=item.get("source_kind", "digital"),
            ocr_confidence=item.get("ocr_confidence"),
            is_uncertain=bool(item.get("is_uncertain", False)),
        )
        for item in lines
    ]
    db.add_all(records)
    db.commit()
    return records


def replace_chunks(
    db: Session,
    document_id: str,
    owner_id: str,
    chunks: list[dict],
) -> list[Chunk]:
    """Idempotently replace all clause chunks for a document."""
    db.execute(
        delete(Chunk).where(
            Chunk.document_id == document_id,
            Chunk.owner_id == owner_id,
        )
    )
    records = [
        Chunk(
            document_id=document_id,
            owner_id=owner_id,
            chunk_id=item["chunk_id"],
            chunk_index=int(item["chunk_index"]),
            clause_heading=item.get("clause_heading"),
            clause_number=item.get("clause_number"),
            line_ids=item.get("line_ids", []),
            spans=item.get("spans", []),
            raw_text=item["raw_text"],
            search_text=item["search_text"],
            token_count=int(item.get("token_count", 0)),
            has_uncertain_ocr=bool(item.get("has_uncertain_ocr", False)),
            content_hash=item.get("content_hash", ""),
            chunk_version=item.get("chunk_version", "v1"),
        )
        for item in chunks
    ]
    db.add_all(records)
    db.commit()
    return records


def list_lines_for_document(db: Session, document_id: str, owner_id: str) -> list[ExtractionLine]:
    stmt = (
        select(ExtractionLine)
        .where(ExtractionLine.document_id == document_id, ExtractionLine.owner_id == owner_id)
        .order_by(ExtractionLine.reading_order.asc())
    )
    return list(db.execute(stmt).scalars().all())


def list_chunks_for_document(db: Session, document_id: str, owner_id: str) -> list[Chunk]:
    stmt = (
        select(Chunk)
        .where(Chunk.document_id == document_id, Chunk.owner_id == owner_id)
        .order_by(Chunk.chunk_index.asc())
    )
    return list(db.execute(stmt).scalars().all())


def count_lines_and_chunks(db: Session, document_id: str, owner_id: str) -> tuple[int, int]:
    line_count = db.execute(
        select(func.count(ExtractionLine.id)).where(
            ExtractionLine.document_id == document_id,
            ExtractionLine.owner_id == owner_id,
        )
    ).scalar_one()
    chunk_count = db.execute(
        select(func.count(Chunk.id)).where(
            Chunk.document_id == document_id,
            Chunk.owner_id == owner_id,
        )
    ).scalar_one()
    return int(line_count), int(chunk_count)
