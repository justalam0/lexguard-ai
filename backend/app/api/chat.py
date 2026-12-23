"""Day 4 — Document-scoped hybrid RAG Q&A endpoint (/documents/{id}/chat)."""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.config import get_settings
from app.db import get_db
from app.intelligence.llm import LLMAdapter
from app.models.entities import User
from app.repositories.documents import get_document_for_owner
from app.retrieval.pipeline import retrieve_evidence
from app.retrieval.vector_store import ModelMismatchError
from app.schemas.answer import AnswerResponse, ChatRequest, CitationOut, ClaimOut

router = APIRouter(tags=["chat"])


@router.post("/documents/{document_id}/chat", response_model=AnswerResponse)
def chat_with_document(
    document_id: str,
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = get_document_for_owner(db, document_id, current_user.id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")

    settings = get_settings()
    t0 = time.perf_counter()
    try:
        evidence, ret_meta = retrieve_evidence(
            db,
            query=payload.question.strip(),
            owner_id=current_user.id,
            document_id=doc.id,
            mode=payload.retrieval_mode,
            dense_k=settings.retrieval_dense_k,
            bm25_k=settings.retrieval_bm25_k,
            rrf_k=settings.rrf_k,
            rerank_candidates_k=settings.rerank_candidates_k,
            top_k=payload.top_k,
            max_evidence_tokens=settings.max_evidence_tokens,
        )
    except ModelMismatchError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    adapter = LLMAdapter()
    draft, warning = adapter.answer_question(payload.question.strip(), evidence)
    warnings = list(ret_meta.get("warnings", []))
    if warning:
        warnings.append(warning)

    by_id = {it["chunk_id"]: it for it in evidence}
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    meta = {
        **ret_meta,
        "llm_model": adapter.model_id,
        "total_latency_ms": elapsed_ms,
    }

    if draft.status == "insufficient_evidence" or not draft.claims:
        return AnswerResponse(
            status="abstained",
            answer=draft.summary or "Insufficient evidence in this document to answer this question.",
            claims=[],
            citations=[],
            warnings=warnings,
            meta=meta,
        )

    valid_claims: list[ClaimOut] = []
    cited_ids: list[str] = []
    for cl in draft.claims:
        scoped_ids = [eid for eid in cl.evidence_ids if eid in by_id]
        if not scoped_ids:
            warnings.append(f"Dropped claim referencing unknown evidence_ids: {cl.evidence_ids}.")
            continue
        valid_claims.append(ClaimOut(text=cl.text, evidence_ids=scoped_ids, support_status="supported"))
        for eid in scoped_ids:
            if eid not in cited_ids:
                cited_ids.append(eid)

    if not valid_claims:
        return AnswerResponse(
            status="abstained",
            answer="Insufficient verified evidence in this document to answer this question.",
            claims=[],
            citations=[],
            warnings=warnings,
            meta=meta,
        )

    citations: list[CitationOut] = []
    for eid in cited_ids:
        item = by_id[eid]
        spans = item.get("spans") or []
        first = spans[0] if spans else {"page": 1, "start_line": 1, "end_line": 1}
        citations.append(
            CitationOut(
                evidence_id=eid,
                page=int(first.get("page", 1)),
                start_line=int(first.get("start_line", 1)),
                end_line=int(first.get("end_line", 1)),
                raw_quote=item.get("raw_text", "")[:1200],
                spans=spans,
                ocr_uncertain=bool(item.get("has_uncertain_ocr", False)),
            )
        )

    return AnswerResponse(
        status="supported",
        answer=" ".join(c.text for c in valid_claims),
        claims=valid_claims,
        citations=citations,
        warnings=warnings,
        meta=meta,
    )
