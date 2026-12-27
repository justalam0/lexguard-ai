"""Async ingestion & audit worker tasks with progress, bounded retries, and idempotency.

Lifecycle states:
  Document: queued -> parsing -> indexing -> ready (or failed)
  Audit:    queued -> running -> complete (or failed)
"""

from __future__ import annotations

from uuid import uuid4

from app.config import get_settings
from app.db import get_session_factory
from app.ingestion.chunker import chunk_lines
from app.ingestion.indexer import index_document_chunks
from app.ingestion.pdf_parser import PDFValidationError, parse_pdf_bytes
from app.intelligence.risk_engine import run_full_clause_audit
from app.repositories.audits import get_audit_for_owner
from app.repositories.chunks import replace_chunks, replace_extraction_lines
from app.repositories.documents import get_document_for_owner
from app.storage import PrivateStorage
from app.workers.celery_app import celery_app


def _set_doc_state(db, document_id: str, owner_id: str, *, status: str, progress: int, **extra) -> None:
    doc = get_document_for_owner(db, document_id, owner_id)
    if doc is None:
        return
    doc.status = status
    doc.progress = max(0, min(100, int(progress)))
    for k, v in extra.items():
        if hasattr(doc, k):
            setattr(doc, k, v)
    db.commit()


def execute_ingest_pipeline(document_id: str, owner_id: str, *, force: bool = False) -> dict:
    """Idempotently parse PDF -> persist lines/chunks -> index Qdrant -> mark ready."""
    db = get_session_factory()()
    try:
        doc = get_document_for_owner(db, document_id, owner_id)
        if doc is None:
            return {"status": "missing"}
        if doc.status == "ready" and not force:
            return {"document_id": document_id, "status": "ready", "skipped": True}

        _set_doc_state(db, document_id, owner_id, status="parsing", progress=25, error_message="")
        try:
            pdf_bytes = PrivateStorage().read_bytes(doc.file_key, expected_owner_id=owner_id)
            parsed = parse_pdf_bytes(pdf_bytes)
        except PDFValidationError as exc:
            _set_doc_state(db, document_id, owner_id, status="failed", progress=100, error_message=str(exc))
            raise
        except Exception as exc:
            _set_doc_state(db, document_id, owner_id, status="failed", progress=100, error_message=f"Parse error: {exc}")
            raise

        chunks = chunk_lines(parsed.lines)
        replace_extraction_lines(db, document_id, owner_id, parsed.lines)
        replace_chunks(db, document_id, owner_id, chunks)

        _set_doc_state(
            db,
            document_id,
            owner_id,
            status="indexing",
            progress=70,
            page_count=parsed.page_count,
            ocr_pages_count=parsed.ocr_pages_count,
            has_uncertain_ocr=parsed.has_uncertain_ocr,
            warnings=parsed.warnings,
        )

        try:
            index_document_chunks(db, document_id=document_id, owner_id=owner_id)
        except Exception as exc:
            _set_doc_state(db, document_id, owner_id, status="failed", progress=100, error_message=f"Index error: {exc}")
            raise

        _set_doc_state(db, document_id, owner_id, status="ready", progress=100, error_message="")
        return {
            "document_id": document_id,
            "status": "ready",
            "page_count": parsed.page_count,
            "line_count": len(parsed.lines),
            "chunk_count": len(chunks),
        }
    finally:
        db.close()


def execute_audit_pipeline(document_id: str, owner_id: str, audit_id: str, *, batch_size: int = 8) -> dict:
    """Idempotently execute full-clause audit without creating duplicate findings."""
    db = get_session_factory()()
    try:
        existing = get_audit_for_owner(db, audit_id, owner_id)
        if existing is not None and existing.status == "complete":
            return {"audit_id": audit_id, "status": "complete", "skipped": True}

        doc = get_document_for_owner(db, document_id, owner_id)
        if doc is None:
            return {"status": "missing"}

        prev_status = doc.status
        _set_doc_state(db, document_id, owner_id, status="auditing", progress=90)
        try:
            audit = run_full_clause_audit(
                db,
                document_id=document_id,
                owner_id=owner_id,
                batch_size=batch_size,
                existing_audit_id=audit_id,
            )
            # Attach separate official policy comparison evidence when available.
            from app.intelligence.policy_compare import attach_policy_references
            from app.repositories.audits import list_findings_for_audit

            findings = list_findings_for_audit(db, audit.id, owner_id)
            attach_policy_references(db, doc, findings)
            db.commit()
        except Exception as exc:
            # Persist explicit failure state on the audit record while returning doc to ready.
            failed_audit = get_audit_for_owner(db, audit_id, owner_id)
            if failed_audit is not None:
                failed_audit.status = "failed"
                failed_audit.summary = f"Audit failed: {type(exc).__name__}. Please retry."
                db.commit()
            raise
        finally:
            _set_doc_state(db, document_id, owner_id, status=prev_status if prev_status == "ready" else "ready", progress=100)

        return {"audit_id": audit.id, "status": audit.status, "findings_count": audit.findings_count}
    finally:
        db.close()


if celery_app is not None:

    @celery_app.task(bind=True, max_retries=2, default_retry_delay=3, name="lexguard.ingest_document")
    def ingest_document_task(self, document_id: str, owner_id: str, force: bool = False) -> dict:
        try:
            return execute_ingest_pipeline(document_id, owner_id, force=force)
        except PDFValidationError:
            raise
        except Exception as exc:
            if self.request.retries < self.max_retries:
                raise self.retry(exc=exc)
            raise

    @celery_app.task(bind=True, max_retries=2, default_retry_delay=3, name="lexguard.audit_document")
    def audit_document_task(self, document_id: str, owner_id: str, audit_id: str, batch_size: int = 8) -> dict:
        try:
            return execute_audit_pipeline(document_id, owner_id, audit_id, batch_size=batch_size)
        except Exception as exc:
            if self.request.retries < self.max_retries:
                raise self.retry(exc=exc)
            raise


def enqueue_ingest_job(document_id: str, owner_id: str, *, force: bool = False) -> str:
    settings = get_settings()
    if celery_app is not None and not settings.task_eager:
        res = ingest_document_task.delay(document_id, owner_id, force)
        return str(res.id)
    job_id = f"sync_ingest_{uuid4().hex[:12]}"
    execute_ingest_pipeline(document_id, owner_id, force=force)
    return job_id


def enqueue_audit_job(document_id: str, owner_id: str, audit_id: str, *, batch_size: int = 8) -> str:
    settings = get_settings()
    if celery_app is not None and not settings.task_eager:
        res = audit_document_task.delay(document_id, owner_id, audit_id, batch_size)
        return str(res.id)
    job_id = f"sync_audit_{uuid4().hex[:12]}"
    execute_audit_pipeline(document_id, owner_id, audit_id, batch_size=batch_size)
    return job_id
