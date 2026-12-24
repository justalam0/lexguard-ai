"""Pydantic schemas for full-clause risk audit findings and verification metadata."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.answer import CitationOut


class AuditRequest(BaseModel):
    batch_size: int = Field(default=8, ge=1, le=32)


class FindingOut(BaseModel):
    id: str
    rule_id: str
    title: str
    finding_type: str
    severity: str
    rationale: str
    rationale_hi: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    citation_ids: list[str] = Field(default_factory=list)
    citations: list[CitationOut] = Field(default_factory=list)
    raw_quote: str = ""
    support_status: str
    verification_reason: str
    requires_review: bool
    policy_comparison: dict | None = None


class AuditOut(BaseModel):
    id: str
    document_id: str
    status: str
    clauses_total: int
    clauses_scanned: int
    coverage_ratio: float
    findings_count: int
    high_risk_count: int
    dropped_claims_count: int
    prompt_injection_flags: list[str] = Field(default_factory=list)
    summary: str
    summary_hi: str | None = None
    disclaimer: str = (
        "Automated screening flags only — NOT definitive legal advice. "
        "High-risk and uncertain findings require qualified human review."
    )
    findings: list[FindingOut] = Field(default_factory=list)
    created_at: datetime
    completed_at: datetime | None = None
