"""Structured Pydantic schemas for grounded Q&A baseline (Day 3)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class LLMClaimDraft(BaseModel):
    """LLM emits evidence_ids only — never invented page or line numbers."""

    text: str = Field(..., min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)


class LLMAnswerDraft(BaseModel):
    status: Literal["answered", "insufficient_evidence"] = "answered"
    summary: str = ""
    claims: list[LLMClaimDraft] = Field(default_factory=list)


class ClaimOut(BaseModel):
    text: str
    evidence_ids: list[str] = Field(default_factory=list)
    support_status: Literal["supported", "abstained"] = "supported"


class CitationOut(BaseModel):
    evidence_id: str
    page: int
    start_line: int
    end_line: int
    raw_quote: str = ""
    spans: list[dict[str, Any]] = Field(default_factory=list)
    ocr_uncertain: bool = False


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=2000)
    retrieval_mode: Literal["dense", "bm25", "hybrid", "hybrid_rerank"] = "hybrid_rerank"
    top_k: int = Field(default=5, ge=1, le=12)


class AnswerResponse(BaseModel):
    status: Literal["supported", "abstained"]
    answer: str
    claims: list[ClaimOut] = Field(default_factory=list)
    citations: list[CitationOut] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    meta: dict[str, Any] = Field(default_factory=dict)
