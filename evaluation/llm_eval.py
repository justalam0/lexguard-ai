"""Phase 2 — Live Gemini LLM evaluation + LLM-as-a-judge (faithfulness / relevancy / context recall).

Free-tier friendly: evaluates the frozen dev + held-out test Q&A pairs (8 total) with small
inter-call pacing, saves per-query raw outputs, and records honest single-family judge caveats.

Usage:
    python evaluation/llm_eval.py

Author: Mohd Mehtab Alam
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from evaluation.metrics import percentile, safe_rate  # noqa: E402

from app.config import get_settings, reset_settings_cache  # noqa: E402
from app.db import configure_database, get_engine, get_session_factory, init_db  # noqa: E402
from app.ingestion.chunker import chunk_lines  # noqa: E402
from app.ingestion.indexer import index_document_chunks  # noqa: E402
from app.ingestion.ocr import OCRAdapter  # noqa: E402
from app.ingestion.pdf_parser import parse_pdf_bytes  # noqa: E402
from app.intelligence.generator import generate_grounded_answer  # noqa: E402
from app.intelligence.llm import LLMAdapter  # noqa: E402
from app.models.entities import Document, User  # noqa: E402
from app.repositories.chunks import list_chunks_for_document, replace_chunks, replace_extraction_lines  # noqa: E402
from app.retrieval.embeddings import EmbeddingService, set_embedding_service  # noqa: E402
from app.retrieval.reranker import RerankerService, set_reranker_service  # noqa: E402
from app.retrieval.vector_store import VectorStore, set_vector_store  # noqa: E402
from app.security import hash_password, sha256_bytes  # noqa: E402

_JUDGE_SYSTEM = """You are a strict evaluation judge for a legal RAG system.
Score ONLY using the provided QUESTION, CONTEXT, and ANSWER.
Return STRICT JSON:
{
  "faithfulness": float between 0.0 and 1.0 (every factual claim in ANSWER is directly supported by CONTEXT),
  "answer_relevancy": float between 0.0 and 1.0 (ANSWER directly addresses QUESTION without fluff; 1.0 if abstained correctly on unanswerable question),
  "context_recall": float between 0.0 and 1.0 (CONTEXT contains the facts needed to answer QUESTION; 1.0 if question is genuinely unanswerable),
  "reason": short single sentence
}"""


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _clamp01(val: Any) -> float | None:
    try:
        f = float(val)
        return round(max(0.0, min(1.0, f)), 4)
    except Exception:
        return None


def _judge_one(
    adapter: LLMAdapter,
    *,
    question: str,
    answerable: bool,
    context: str,
    answer: str,
    status: str,
) -> dict[str, Any]:
    prompt = (
        f"QUESTION: {question}\n"
        f"GROUND_TRUTH_ANSWERABLE: {answerable}\n"
        f"SYSTEM_STATUS: {status}\n\n"
        f"CONTEXT:\n{context}\n\n"
        f"ANSWER:\n{answer}\n\n"
        "Return strict JSON only."
    )
    try:
        raw = adapter.generate_json(_JUDGE_SYSTEM, prompt)
        return {
            "faithfulness": _clamp01(raw.get("faithfulness")),
            "answer_relevancy": _clamp01(raw.get("answer_relevancy")),
            "context_recall": _clamp01(raw.get("context_recall")),
            "reason": str(raw.get("reason", ""))[:240],
            "error": None,
        }
    except Exception as exc:
        return {
            "faithfulness": None,
            "answer_relevancy": None,
            "context_recall": None,
            "reason": "",
            "error": f"{type(exc).__name__}: {str(exc)[:140]}",
        }


def _avg(vals: list[float | None]) -> float | None:
    clean = [v for v in vals if v is not None]
    if not clean:
        return None
    return round(sum(clean) / len(clean), 4)


def _render_md(payload: dict[str, Any]) -> str:
    s = payload["summary"]
    lines = [
        "# LexGuard AI — Phase 2 Live Gemini LLM Evaluation",
        "",
        "**Prepared by:** Mohd Mehtab Alam  ",
        f"**Generated at:** `{payload['generated_at']}`  ",
        f"**Live LLM Model:** `{payload['llm_model']}` (via `x-goog-api-key` header)  ",
        f"**Embeddings / Reranker:** `{payload['embedding_model']}` / `{payload['reranker_model']}`  ",
        "",
        "> **NO FALSE NUMBERS / HONEST CAVEATS:** Scores below were produced by actually calling the live Gemini API "
        "on the frozen `dev` + held-out `test` synthetic fixtures. Because both generation and judging used the same model "
        "family (`single-family judge`) on a small 6-PDF synthetic corpus, treat these scores as an initial live-LLM "
        "sanity check — not a final production guarantee.",
        "",
        "## 1. Aggregate Live Results (`hybrid_rerank_verify` + Gemini)",
        "",
        "| Split | Queries | Faithfulness (Judge) | Answer Relevancy (Judge) | Context Recall (Judge) | Citation Acc. | Unsupported Rate | Abstention Acc. | Verifier Drops | Remote Fallbacks | Median Latency | p95 Latency |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    def _fmt(v: Any) -> str:
        return "N/A" if v is None else f"{v:.3f}"

    for sp in ("dev", "test", "all"):
        r = s[sp]
        lines.append(
            f"| `{sp}` | {r['queries']} | {_fmt(r['faithfulness'])} | {_fmt(r['answer_relevancy'])} "
            f"| {_fmt(r['context_recall'])} | {_fmt(r['citation_accuracy'])} | {_fmt(r['unsupported_claim_rate'])} "
            f"| {_fmt(r['abstention_accuracy'])} | {r['verifier_dropped_claims']} | {r['remote_fallbacks']} "
            f"| {r['median_latency_ms']} ms | {r['p95_latency_ms']} ms |"
        )

    lines.extend([
        "",
        "## 2. Per-Query Live Outputs & Judge Notes",
        "",
        "| Split | ID | Answerable | Status | Faith. | Rel. | CtxRec | Latency | Fallback? | Judge Note |",
        "| --- | --- | :---: | --- | ---: | ---: | ---: | ---: | :---: | --- |",
    ])
    for row in payload["rows"]:
        lines.append(
            f"| `{row['split']}` | `{row['question_id']}` | `{row['answerable']}` | `{row['status']}` "
            f"| {_fmt(row['judge']['faithfulness'])} | {_fmt(row['judge']['answer_relevancy'])} "
            f"| {_fmt(row['judge']['context_recall'])} | {row['latency_ms']} ms | `{row['used_fallback']}` "
            f"| {row['judge']['reason'] or row['judge']['error'] or '-'} |"
        )

    lines.extend([
        "",
        "## 3. Reproducibility",
        "",
        "```bash",
        "python evaluation/llm_eval.py",
        "```",
        "",
        "- Raw JSONL: `evaluation/baselines/phase2_gemini_raw.jsonl`",
        "- Summary JSON: `evaluation/baselines/phase2_gemini_eval.json`",
        "",
    ])
    return "\n".join(lines)


def run_live_eval() -> dict[str, Any]:
    reset_settings_cache()
    settings = get_settings()
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is missing in .env; cannot run live Gemini evaluation.")

    manifest = _read_jsonl(REPO_ROOT / "data" / "manifest.jsonl")
    dev_qs = _read_jsonl(REPO_ROOT / "evaluation" / "datasets" / "dev_questions.jsonl")
    test_qs = _read_jsonl(REPO_ROOT / "evaluation" / "datasets" / "test_questions.jsonl")

    # Force live Gemini model & keep embeddings/reranker deterministic local (no Gemini embed endpoint on this key).
    os.environ["LLM_PROVIDER"] = "gemini"
    os.environ["EMBEDDING_PROVIDER"] = "local_hash"
    os.environ["RERANKER_PROVIDER"] = "local"
    os.environ["OCR_PROVIDER"] = "none"

    rows: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="lexguard_p2_") as tmp:
        db_url = f"sqlite:///{(Path(tmp) / 'p2_eval.db').as_posix()}"
        os.environ["DATABASE_URL"] = db_url
        reset_settings_cache()
        configure_database(db_url)
        init_db()

        emb = EmbeddingService(provider="local_hash", dim=384)
        store = VectorStore(mode="memory", collection_name="phase2_live_chunks")
        reranker = RerankerService(provider="local")
        llm = LLMAdapter(provider="gemini")
        set_embedding_service(emb)
        set_vector_store(store)
        set_reranker_service(reranker)

        db = get_session_factory()()
        try:
            user = User(email="p2eval@lexguard.local", full_name="Mohd Mehtab Alam", password_hash=hash_password("EvalPass123!"))
            db.add(user)
            db.commit()
            db.refresh(user)

            doc_db_ids: dict[str, str] = {}
            for meta in manifest:
                raw = (REPO_ROOT / "data" / "fixtures" / meta["filename"]).read_bytes()
                parsed = parse_pdf_bytes(raw, ocr_adapter=OCRAdapter(provider="none"))
                doc = Document(
                    owner_id=user.id,
                    title=meta["filename"],
                    original_filename=meta["filename"],
                    file_key=f"fixture/{meta['filename']}",
                    checksum=sha256_bytes(raw),
                    size_bytes=len(raw),
                    page_count=parsed.page_count,
                    doc_type=meta["category"],
                    jurisdiction=meta["jurisdiction"],
                    status="ready",
                    progress=100,
                )
                db.add(doc)
                db.commit()
                db.refresh(doc)
                replace_extraction_lines(db, doc.id, user.id, parsed.lines)
                replace_chunks(db, doc.id, user.id, chunk_lines(parsed.lines))
                index_document_chunks(db, document_id=doc.id, owner_id=user.id, embedder=emb, vector_store=store)
                doc_db_ids[meta["doc_id"]] = doc.id

            for split, qlist in [("dev", dev_qs), ("test", test_qs)]:
                for q in qlist:
                    doc_id = doc_db_ids[q["doc_id"]]
                    t0 = time.perf_counter()
                    resp = generate_grounded_answer(
                        db,
                        owner_id=user.id,
                        document_id=doc_id,
                        question=q["question"],
                        retrieval_mode="hybrid_rerank",
                        top_k=5,
                        llm_adapter=llm,
                        persist=False,
                    )
                    latency_ms = round((time.perf_counter() - t0) * 1000, 1)
                    used_fallback = any("used safe extractive fallback" in w.lower() for w in resp.warnings)

                    chunk_map = {ch.chunk_id: ch.raw_text for ch in list_chunks_for_document(db, doc_id, user.id)}
                    context_text = "\n\n".join(
                        f"[{c.evidence_id}] {chunk_map.get(c.evidence_id, c.raw_quote)}" for c in resp.citations
                    ) or "\n\n".join(chunk_map.values())

                    # Gentle pacing for free-tier RPM limits.
                    time.sleep(0.8)
                    judge = _judge_one(
                        llm,
                        question=q["question"],
                        answerable=bool(q["answerable"]),
                        context=context_text[:4000],
                        answer=resp.answer,
                        status=resp.status,
                    )

                    rows.append(
                        {
                            "split": split,
                            "question_id": q["id"],
                            "doc_id": q["doc_id"],
                            "question": q["question"],
                            "answerable": bool(q["answerable"]),
                            "status": resp.status,
                            "answer": resp.answer,
                            "claims_verified": int(resp.meta.get("verified_claims", len(resp.claims))),
                            "claims_dropped": int(resp.meta.get("dropped_claims", 0)),
                            "citations_count": len(resp.citations),
                            "citations_valid": sum(1 for c in resp.citations if c.evidence_id in chunk_map and c.page >= 1),
                            "unsupported_claims": sum(1 for cl in resp.claims if cl.support_status == "unsupported"),
                            "used_fallback": used_fallback,
                            "warnings": resp.warnings,
                            "latency_ms": latency_ms,
                            "judge": judge,
                        }
                    )
                    print(
                        f"[{split:4s}] {q['id']} | status={resp.status:19s} | fallback={used_fallback} "
                        f"| F={judge['faithfulness']} R={judge['answer_relevancy']} CR={judge['context_recall']} | {latency_ms}ms"
                    )
        finally:
            db.close()
            get_engine().dispose()
            store.close()
            set_vector_store(None)
            set_embedding_service(None)
            set_reranker_service(None)

    def _agg(subset: list[dict[str, Any]]) -> dict[str, Any]:
        c_tot = sum(r["citations_count"] for r in subset if r["answerable"])
        c_ok = sum(r["citations_valid"] for r in subset if r["answerable"])
        f_tot = sum(r["claims_verified"] for r in subset if r["answerable"])
        f_unsupp = sum(r["unsupported_claims"] for r in subset if r["answerable"])
        u_tot = sum(1 for r in subset if not r["answerable"])
        u_ok = sum(1 for r in subset if not r["answerable"] and r["status"] == "abstained")
        lats = [r["latency_ms"] for r in subset]
        return {
            "queries": len(subset),
            "faithfulness": _avg([r["judge"]["faithfulness"] for r in subset]),
            "answer_relevancy": _avg([r["judge"]["answer_relevancy"] for r in subset]),
            "context_recall": _avg([r["judge"]["context_recall"] for r in subset]),
            "citation_accuracy": safe_rate(c_ok, c_tot),
            "unsupported_claim_rate": safe_rate(f_unsupp, f_tot),
            "abstention_accuracy": safe_rate(u_ok, u_tot),
            "verifier_dropped_claims": sum(r["claims_dropped"] for r in subset),
            "remote_fallbacks": sum(1 for r in subset if r["used_fallback"]),
            "median_latency_ms": percentile(lats, 50),
            "p95_latency_ms": percentile(lats, 95),
        }

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "author": "Mohd Mehtab Alam",
        "llm_model": get_settings().gemini_model,
        "embedding_model": "local_hash_legal_v1_384",
        "reranker_model": "local_lexical_cross_v1",
        "judge_caveat": "Single-family LLM judge (same Gemini model used for generation and evaluation) on 6 synthetic PDFs.",
        "summary": {
            "dev": _agg([r for r in rows if r["split"] == "dev"]),
            "test": _agg([r for r in rows if r["split"] == "test"]),
            "all": _agg(rows),
        },
        "rows": rows,
    }

    baselines = REPO_ROOT / "evaluation" / "baselines"
    reports = REPO_ROOT / "reports"
    baselines.mkdir(parents=True, exist_ok=True)
    reports.mkdir(parents=True, exist_ok=True)

    (baselines / "phase2_gemini_raw.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    (baselines / "phase2_gemini_eval.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    (reports / "phase2_live_llm_benchmark.md").write_text(_render_md(payload), encoding="utf-8")
    print("Saved Phase 2 live Gemini evaluation artifacts.")
    return payload


if __name__ == "__main__":
    run_live_eval()
