"""Grounded answer generator uniting hybrid retrieval, LLM, fail-closed verifier, and DB citations."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.intelligence.citation_verifier import verify_claim
from app.intelligence.llm import LLMAdapter
from app.intelligence.prompts import SYSTEM_GROUNDED_QA, build_qa_user_prompt, detect_prompt_injection
from app.intelligence.translator import to_hindi_explanation
from app.repositories.audits import create_citation_from_chunk, record_claim
from app.retrieval.pipeline import retrieve_evidence
from app.schemas.answer import AnswerResponse, CitationOut, ClaimOut


def generate_grounded_answer(
    db: Session,
    *,
    owner_id: str,
    document_id: str,
    question: str,
    language: str = "en",
    retrieval_mode: str = "hybrid_rerank",
    top_k: int = 5,
    dense_k: int = 20,
    bm25_k: int = 20,
    rrf_k: int = 60,
    rerank_candidates_k: int = 15,
    max_evidence_tokens: int = 1600,
    llm_adapter: LLMAdapter | None = None,
    persist: bool = True,
) -> AnswerResponse:
    evidence, ret_meta = retrieve_evidence(
        db,
        query=question,
        owner_id=owner_id,
        document_id=document_id,
        mode=retrieval_mode,
        dense_k=dense_k,
        bm25_k=bm25_k,
        rrf_k=rrf_k,
        rerank_candidates_k=rerank_candidates_k,
        top_k=top_k,
        max_evidence_tokens=max_evidence_tokens,
    )
    warnings: list[str] = list(ret_meta.get("warnings", []))

    if not evidence:
        msg_en = "Insufficient evidence in this document to answer this question."
        msg_hi = to_hindi_explanation(msg_en)
        return AnswerResponse(
            status="abstained",
            answer=msg_hi if language == "hi" else msg_en,
            answer_en=msg_en,
            answer_hi=msg_hi,
            language="hi" if language == "hi" else "en",
            claims=[],
            citations=[],
            requires_review=False,
            warnings=warnings,
            meta=ret_meta,
        )

    for item in evidence:
        inj = detect_prompt_injection(item.get("raw_text", ""))
        if inj:
            warnings.append(f"Ignored instruction-like content detected in {item['chunk_id']}.")

    adapter = llm_adapter or LLMAdapter()
    user_prompt = build_qa_user_prompt(question, evidence)
    draft, llm_warning = adapter.answer_question(question, evidence, system_prompt=SYSTEM_GROUNDED_QA, user_prompt=user_prompt)
    if llm_warning:
        warnings.append(llm_warning)

    meta = {**ret_meta, "llm_model": adapter.model_id}
    if draft.status == "insufficient_evidence" or not draft.claims:
        msg_en = draft.summary or "Insufficient evidence in this document to answer this question."
        msg_hi = to_hindi_explanation(msg_en)
        return AnswerResponse(
            status="abstained",
            answer=msg_hi if language == "hi" else msg_en,
            answer_en=msg_en,
            answer_hi=msg_hi,
            language="hi" if language == "hi" else "en",
            claims=[],
            citations=[],
            requires_review=False,
            warnings=warnings,
            meta=meta,
        )

    allowed = {it["chunk_id"]: it for it in evidence}
    verified_claims: list[ClaimOut] = []
    cited_ids: list[str] = []
    dropped = 0
    requires_review = bool(draft.requires_review)

    for cl in draft.claims:
        res = verify_claim(cl, allowed_chunks=allowed, allow_repair=True)
        if not res.is_supported:
            dropped += 1
            warnings.append(f"Dropped unverified claim: {res.reason}")
            continue
        requires_review = requires_review or res.requires_review
        verified_claims.append(
            ClaimOut(
                text=cl.text,
                evidence_ids=res.valid_evidence_ids,
                support_status=res.support_status,  # type: ignore[arg-type]
                verification_reason=res.reason,
            )
        )
        for eid in res.valid_evidence_ids:
            if eid not in cited_ids:
                cited_ids.append(eid)
        if persist:
            record_claim(
                db,
                document_id=document_id,
                owner_id=owner_id,
                text=cl.text,
                evidence_ids=res.valid_evidence_ids,
                support_status=res.support_status,
                verification_reason=res.reason,
            )

    meta["dropped_claims"] = dropped
    meta["verified_claims"] = len(verified_claims)

    if not verified_claims:
        return AnswerResponse(
            status="abstained",
            answer="Insufficient verified evidence in this document (unverified claims were dropped).",
            claims=[],
            citations=[],
            requires_review=True,
            warnings=warnings,
            meta=meta,
        )

    citations: list[CitationOut] = []
    for eid in cited_ids:
        item = allowed[eid]
        spans = item.get("spans") or []
        first = spans[0] if spans else {"page": 1, "start_line": 1, "end_line": 1, "bboxes": []}
        cit_id = None
        if persist:
            cit_row = create_citation_from_chunk(db, owner_id, document_id, item)
            cit_id = cit_row.id
        citations.append(
            CitationOut(
                citation_id=cit_id,
                evidence_id=eid,
                page=int(first.get("page", 1)),
                start_line=int(first.get("start_line", 1)),
                end_line=int(first.get("end_line", 1)),
                raw_quote=item.get("raw_text", "")[:1200],
                bboxes=first.get("bboxes", []),
                spans=spans,
                ocr_uncertain=bool(item.get("has_uncertain_ocr", False)),
            )
        )
    if persist:
        db.commit()

    status = "partially_supported" if any(c.support_status == "partially_supported" for c in verified_claims) else "supported"
    answer_en = " ".join(c.text for c in verified_claims)
    answer_hi = to_hindi_explanation(answer_en)
    return AnswerResponse(
        status=status,  # type: ignore[arg-type]
        answer=answer_hi if language == "hi" else answer_en,
        answer_en=answer_en,
        answer_hi=answer_hi,
        language="hi" if language == "hi" else "en",
        claims=verified_claims,
        citations=citations,
        requires_review=requires_review,
        warnings=warnings,
        meta=meta,
    )
