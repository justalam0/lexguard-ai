"""Document-scoped grounded Q&A endpoints with EN/HI toggle and persistent chat history."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.config import get_settings
from app.db import get_db
from app.intelligence.generator import generate_grounded_answer
from app.models.entities import ChatMessage, User
from app.rate_limit import enforce_rate_limit
from app.repositories.documents import get_document_for_owner
from app.retrieval.vector_store import ModelMismatchError
from app.schemas.answer import AnswerResponse, ChatRequest

router = APIRouter(tags=["chat"])


@router.post("/documents/{document_id}/chat", response_model=AnswerResponse)
def chat_with_document(
    document_id: str,
    payload: ChatRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    enforce_rate_limit(request, "heavy")
    doc = get_document_for_owner(db, document_id, current_user.id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    if doc.status != "ready":
        raise HTTPException(status_code=409, detail=f"Document is not ready for chat (status='{doc.status}').")

    db.add(
        ChatMessage(
            document_id=doc.id,
            owner_id=current_user.id,
            role="user",
            language=payload.language,
            content=payload.question.strip(),
            status="supported",
        )
    )
    db.commit()

    settings = get_settings()
    try:
        resp = generate_grounded_answer(
            db,
            owner_id=current_user.id,
            document_id=doc.id,
            question=payload.question.strip(),
            language=payload.language,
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

    db.add(
        ChatMessage(
            document_id=doc.id,
            owner_id=current_user.id,
            role="assistant",
            language=resp.language,
            content=resp.answer_en or resp.answer,
            content_hi=resp.answer_hi,
            status=resp.status,
            claims=[c.model_dump() for c in resp.claims],
            citations=[c.model_dump() for c in resp.citations],
            requires_review=resp.requires_review,
        )
    )
    db.commit()
    return resp


@router.get("/documents/{document_id}/chat")
def get_chat_history(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = get_document_for_owner(db, document_id, current_user.id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    rows = db.execute(
        select(ChatMessage)
        .where(ChatMessage.document_id == doc.id, ChatMessage.owner_id == current_user.id)
        .order_by(ChatMessage.created_at.asc())
    ).scalars().all()
    return [
        {
            "id": m.id,
            "document_id": m.document_id,
            "role": m.role,
            "language": m.language,
            "content": m.content,
            "content_hi": m.content_hi,
            "status": m.status,
            "claims": m.claims or [],
            "citations": m.citations or [],
            "requires_review": m.requires_review,
            "created_at": m.created_at.isoformat(),
        }
        for m in rows
    ]
