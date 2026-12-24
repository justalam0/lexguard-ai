"""Day 5 — Document-scoped grounded Q&A endpoint using hybrid retrieval + fail-closed verifier."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.config import get_settings
from app.db import get_db
from app.intelligence.generator import generate_grounded_answer
from app.models.entities import User
from app.repositories.documents import get_document_for_owner
from app.retrieval.vector_store import ModelMismatchError
from app.schemas.answer import AnswerResponse, ChatRequest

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
    if doc.status != "ready":
        raise HTTPException(status_code=409, detail=f"Document is not ready for chat (status='{doc.status}').")

    settings = get_settings()
    try:
        return generate_grounded_answer(
            db,
            owner_id=current_user.id,
            document_id=doc.id,
            question=payload.question.strip(),
            retrieval_mode=payload.retrieval_mode,
            top_k=payload.top_k,
            dense_k=settings.retrieval_dense_k,
            bm25_k=settings.retrieval_bm25_k,
            rrf_k=settings.rrf_k,
            rerank_candidates_k=settings.rerank_candidates_k,
            max_evidence_tokens=settings.max_evidence_tokens,
            persist=True,
        )
    except ModelMismatchError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
