"""Structured Pydantic schemas for verified claims, citations, and grounded Q&A."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

SupportStatus = Literal["supported", "partially_supported", "unsupported", "abstained"]


class LLMClaimDraft(BaseModel):
    """LLM emits evidence_ids only — never invented page or line numbers."""

    text: str = Field(..., min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)
    quote: str | None = None


class LLMAnswerDraft(BaseModel):
    status: Literal["answered", "insufficient_evidence"] = "answered"
    summary: str = ""
    claims: list[LLMClaimDraft] = Field(default_factory=list)
    requires_review: bool = False


class ClaimOut(BaseModel):
    text: str
    evidence_ids: list[str] = Field(default_factory=list)
    support_status: SupportStatus = "supported"
    verification_reason: str = ""


class CitationOut(BaseModel):
    citation_id: str | None = None
    evidence_id: str
    page: int
    start_line: int
    end_line: int
    raw_quote: str = ""
    bboxes: list[list[float]] = Field(default_factory=list)
    spans: list[dict[str, Any]] = Field(default_factory=list)
    ocr_uncertain: bool = False


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=2000)
    language: Literal["en", "hi"] = "en"
    retrieval_mode: Literal["dense", "bm25", "hybrid", "hybrid_rerank"] = "hybrid_rerank"
    top_k: int = Field(default=5, ge=1, le=12)


class AnswerResponse(BaseModel):
    status: SupportStatus
    answer: str
    answer_en: str = ""
    answer_hi: str | None = None
    language: Literal["en", "hi"] = "en"
    claims: list[ClaimOut] = Field(default_factory=list)
    citations: list[CitationOut] = Field(default_factory=list)
    requires_review: bool = False
    warnings: list[str] = Field(default_factory=list)
    meta: dict[str, Any] = Field(default_factory=dict)
