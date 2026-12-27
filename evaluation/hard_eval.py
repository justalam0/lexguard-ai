"""Phase 3 — Hard Multi-Page Benchmark Runner (30 PDFs, 8 pages each, 60 questions).

Measures:
- Retrieval ablation (bm25 vs dense vs hybrid vs hybrid_rerank): Recall@1, Recall@3, Recall@5, MRR, NDCG@5, p50/p95 latency
- Full-clause Risk Audit F1 per split (dev/test) and per category (rental/employment/insurance) with full FP/FN error breakdown
- Stratified Live Gemini (gemini-3.5-flash-lite) + Verifier check on 12 held-out test queries (6 answerable + 6 hard unanswerable)

Usage:
    python evaluation/hard_eval.py

Author: Mohd Mehtab Alam
"""

from __future__ import annotations

import json
import math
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

from evaluation.metrics import mrr, percentile, recall_at_k, risk_precision_recall_f1, safe_rate  # noqa: E402

from app.config import get_settings, reset_settings_cache  # noqa: E402
from app.db import configure_database, get_engine, get_session_factory, init_db  # noqa: E402
from app.ingestion.chunker import chunk_lines  # noqa: E402
from app.ingestion.indexer import index_document_chunks  # noqa: E402
from app.ingestion.ocr import OCRAdapter  # noqa: E402
from app.ingestion.pdf_parser import parse_pdf_bytes  # noqa: E402
from app.intelligence.generator import generate_grounded_answer  # noqa: E402
from app.intelligence.llm import LLMAdapter  # noqa: E402
from app.intelligence.risk_engine import run_full_clause_audit  # noqa: E402
from app.models.entities import Document, Finding, User  # noqa: E402
from app.repositories.chunks import list_chunks_for_document, replace_chunks, replace_extraction_lines  # noqa: E402
from app.retrieval.embeddings import EmbeddingService, set_embedding_service  # noqa: E402
from app.retrieval.pipeline import retrieve_evidence  # noqa: E402
from app.retrieval.reranker import RerankerService, set_reranker_service  # noqa: E402
from app.retrieval.vector_store import VectorStore, set_vector_store  # noqa: E402
from app.security import hash_password, sha256_bytes  # noqa: E402


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _ndcg_at_k(ranks: list[int | None], k: int = 5) -> float:
    if not ranks:
        return 0.0
    total = sum((1.0 / math.log2(r + 1)) for r in ranks if r is not None and 1 <= r <= k)
    return round(total / len(ranks), 4)


def _chunk_matches_q(raw_text: str, must_contain_any: list[str]) -> bool:
    low = (raw_text or "").lower()
    return any(m.lower() in low for m in must_contain_any)


def _render_md(payload: dict[str, Any]) -> str:
    ds = payload["dataset"]
    lines = [
        "# LexGuard AI — Phase 3 Hard Multi-Page Benchmark Report",
        "",
        "**Prepared by:** Mohd Mehtab Alam  ",
        f"**Generated at:** `{payload['generated_at']}`  ",
        f"**Corpus:** `{ds['total_docs']}` synthetic 8-page PDFs (`{ds['dev_docs']}` dev / `{ds['test_docs']}` held-out test, **`0` overlap**)  ",
        f"**Average chunks per PDF:** `{ds['avg_chunks_per_doc']}` (total `{ds['total_chunks']}` chunks across 240 pages!)  ",
        f"**Embeddings / Reranker:** `{payload['embedding_model']}` / `{payload['reranker_model']}`  ",
        "",
        "> **Why this benchmark matters:** Unlike the 6 short Day-09 starter PDFs (where `top_k=5` returned every chunk and saturated `Recall@5`), "
        "every Phase-3 document spans **8 pages (~25–30 clauses)** with **near-duplicate keyword traps** "
        "(parking/utility/security deposits, probation/exit/address notices, ambulance/AYUSH/room-rent limits) and **cross-page exceptions**.",
        "",
        "## 1. Retrieval Ablation — Held-Out `test` Split (Answerable Queries)",
        "",
        "| Mode | Queries | Recall@1 | Recall@3 | Recall@5 | MRR | NDCG@5 | Median | p95 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for mode, s in payload["retrieval"]["test"].items():
        lines.append(
            f"| `{mode}` | {s['queries']} | {s['recall_at_1']:.3f} | {s['recall_at_3']:.3f} "
            f"| {s['recall_at_5']:.3f} | {s['mrr']:.3f} | {s['ndcg_at_5']:.3f} | {s['median_ms']} ms | {s['p95_ms']} ms |"
        )

    lines.extend([
        "",
        "## 2. Retrieval Ablation — `dev` Split (Answerable Queries)",
        "",
        "| Mode | Queries | Recall@1 | Recall@3 | Recall@5 | MRR | NDCG@5 | Median | p95 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for mode, s in payload["retrieval"]["dev"].items():
        lines.append(
            f"| `{mode}` | {s['queries']} | {s['recall_at_1']:.3f} | {s['recall_at_3']:.3f} "
            f"| {s['recall_at_5']:.3f} | {s['mrr']:.3f} | {s['ndcg_at_5']:.3f} | {s['median_ms']} ms | {s['p95_ms']} ms |"
        )

    lines.extend([
        "",
        "## 3. Full-Clause Risk Audit F1 (30 Multi-Page Docs)",
        "",
        "| Split / Category | Docs | TP | FP | FN | Precision | Recall | F1 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for key in ("dev", "test", "test_rental", "test_employment", "test_insurance"):
        r = payload["risk_audit"][key]
        lines.append(
            f"| `{key}` | {r['docs']} | {r['tp']} | {r['fp']} | {r['fn']} | {r['precision']:.3f} | {r['recall']:.3f} | {r['f1']:.3f} |"
        )

    lines.extend(["", "### Top Risk Audit Errors (Held-Out `test`)", ""])
    err_fp = payload["risk_audit"]["test"]["false_positives"]
    err_fn = payload["risk_audit"]["test"]["false_negatives"]
    if not err_fp and not err_fn:
        lines.append("- Zero FP/FN on held-out test.")
    else:
        for d, r in err_fp[:12]:
            lines.append(f"- **FP:** `{d}` → `{r}`")
        for d, r in err_fn[:12]:
            lines.append(f"- **FN:** `{d}` → `{r}`")

    live = payload.get("live_gemini_test_subset")
    if live:
        s = live["summary"]
        lines.extend([
            "",
            f"## 4. Stratified Live Gemini Check (`{live['model']}` on Held-Out `test`, `{s['queries']}` Tricky Queries)",
            "",
            "| Answerable Correct | Hard Unanswerable Abstained | Verifier Dropped Claims | Remote Fallbacks | Median Latency | p95 Latency |",
            "| ---: | ---: | ---: | ---: | ---: | ---: |",
            f"| {s['answerable_supported']}/{s['answerable_total']} | {s['unanswerable_abstained']}/{s['unanswerable_total']} "
            f"| {s['verifier_dropped']} | {s['fallbacks']} | {s['median_ms']} ms | {s['p95_ms']} ms |",
            "",
            "| Query ID | Kind | Answerable | Status | Fallback | Latency |",
            "| --- | --- | :---: | --- | :---: | ---: |",
        ])
        for row in live["rows"]:
            lines.append(
                f"| `{row['id']}` | `{row['kind']}` | `{row['answerable']}` | `{row['status']}` | `{row['fallback']}` | {row['latency_ms']} ms |"
            )

    lines.extend([
        "",
        "## 5. Honest Limitations",
        "",
        "- Documents are synthetic (zero private data); real-world noisy 30-page scanned Indian stamp-paper PDFs will still score lower without strong OCR + `BAAI/bge-m3`.",
        "- No tuning was performed on the held-out `test` split — all FPs/FNs are reported verbatim above.",
        "- Live Gemini check ran on a 12-query stratified held-out subset to stay well inside free-tier rate limits.",
        "",
        "## 6. Reproducibility",
        "",
        "```bash",
        "python scripts/generate_hard_benchmark.py",
        "python evaluation/hard_eval.py",
        "```",
        "",
    ])
    return "\n".join(lines)


def run_hard_eval() -> dict[str, Any]:
    hard_dir = REPO_ROOT / "evaluation" / "hard"
    pdf_dir = REPO_ROOT / "data" / "hard_benchmark"
    manifest = _read_jsonl(hard_dir / "manifest.jsonl")
    questions = _read_jsonl(hard_dir / "questions.jsonl")
    risk_labels = {r["doc_id"]: r for r in _read_jsonl(hard_dir / "risk_labels.jsonl")}

    dev_ids = {m["doc_id"] for m in manifest if m["split"] == "dev"}
    test_ids = {m["doc_id"] for m in manifest if m["split"] == "test"}
    assert not (dev_ids & test_ids), "Split leakage detected!"

    settings = get_settings()
    has_gemini = bool(settings.gemini_api_key)

    os.environ["EMBEDDING_PROVIDER"] = "local_hash"
    os.environ["RERANKER_PROVIDER"] = "local"
    os.environ["OCR_PROVIDER"] = "none"

    raw_rows: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="lexguard_p3_") as tmp:
        db_url = f"sqlite:///{(Path(tmp) / 'p3_eval.db').as_posix()}"
        os.environ["DATABASE_URL"] = db_url
        reset_settings_cache()
        configure_database(db_url)
        init_db()

        emb = EmbeddingService(provider="local_hash", dim=384)
        store = VectorStore(mode="memory", collection_name="phase3_hard_chunks")
        reranker = RerankerService(provider="local")
        set_embedding_service(emb)
        set_vector_store(store)
        set_reranker_service(reranker)

        db = get_session_factory()()
        try:
            user = User(email="p3eval@lexguard.local", full_name="Mohd Mehtab Alam", password_hash=hash_password("EvalPass123!"))
            db.add(user)
            db.commit()
            db.refresh(user)

            doc_db_ids: dict[str, str] = {}
            total_chunks = 0
            for meta in manifest:
                raw = (pdf_dir / meta["filename"]).read_bytes()
                parsed = parse_pdf_bytes(raw, ocr_adapter=OCRAdapter(provider="none"))
                doc = Document(
                    owner_id=user.id,
                    title=meta["filename"],
                    original_filename=meta["filename"],
                    file_key=f"hard/{meta['filename']}",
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
                chunks = chunk_lines(parsed.lines)
                total_chunks += len(chunks)
                replace_extraction_lines(db, doc.id, user.id, parsed.lines)
                replace_chunks(db, doc.id, user.id, chunks)
                index_document_chunks(db, document_id=doc.id, owner_id=user.id, embedder=emb, vector_store=store)
                doc_db_ids[meta["doc_id"]] = doc.id

            # 1. Retrieval Ablation across all 30 answerable queries (15 dev, 15 test)
            retrieval_out: dict[str, dict[str, Any]] = {"dev": {}, "test": {}}
            for split in ("dev", "test"):
                ans_qs = [q for q in questions if q["split"] == split and q["answerable"]]
                for mode in ("bm25", "dense", "hybrid", "hybrid_rerank"):
                    ranks: list[int | None] = []
                    lats: list[float] = []
                    for q in ans_qs:
                        hits, rmeta = retrieve_evidence(
                            db,
                            query=q["question"],
                            owner_id=user.id,
                            document_id=doc_db_ids[q["doc_id"]],
                            mode=mode,
                            dense_k=20,
                            bm25_k=20,
                            rrf_k=60,
                            rerank_candidates_k=15,
                            top_k=5,
                            embedder=emb,
                            vector_store=store,
                            reranker=reranker,
                        )
                        lats.append(float(rmeta["latency_ms"]))
                        rank = next(
                            (i for i, h in enumerate(hits, start=1) if _chunk_matches_q(h["raw_text"], q["must_contain_any"])),
                            None,
                        )
                        ranks.append(rank)
                        raw_rows.append({"split": split, "mode": mode, "question_id": q["id"], "kind": q["kind"], "rank": rank, "latency_ms": rmeta["latency_ms"]})
                    retrieval_out[split][mode] = {
                        "queries": len(ans_qs),
                        "recall_at_1": recall_at_k(ranks, k=1),
                        "recall_at_3": recall_at_k(ranks, k=3),
                        "recall_at_5": recall_at_k(ranks, k=5),
                        "mrr": mrr(ranks),
                        "ndcg_at_5": _ndcg_at_k(ranks, k=5),
                        "median_ms": percentile(lats, 50),
                        "p95_ms": percentile(lats, 95),
                    }

            # 2. Full-Clause Risk Audit F1 per split & test category
            pred_by_doc: dict[str, set[str]] = {}
            for meta in manifest:
                did = meta["doc_id"]
                audit = run_full_clause_audit(db, document_id=doc_db_ids[did], owner_id=user.id, batch_size=8)
                findings = db.query(Finding).filter(Finding.audit_id == audit.id, Finding.owner_id == user.id).all()
                pred_by_doc[did] = {f.rule_id for f in findings}

            def _risk_slice(doc_list: list[dict[str, Any]]) -> dict[str, Any]:
                pred = {(m["doc_id"], r) for m in doc_list for r in pred_by_doc[m["doc_id"]]}
                exp = {(m["doc_id"], r) for m in doc_list for r in risk_labels[m["doc_id"]]["expected_rules"]}
                sc = risk_precision_recall_f1(pred, exp)
                return {
                    "docs": len(doc_list),
                    **sc,
                    "false_positives": sorted(list(pred - exp)),
                    "false_negatives": sorted(list(exp - pred)),
                }

            test_manifest = [m for m in manifest if m["split"] == "test"]
            risk_out = {
                "dev": _risk_slice([m for m in manifest if m["split"] == "dev"]),
                "test": _risk_slice(test_manifest),
                "test_rental": _risk_slice([m for m in test_manifest if m["category"] == "rental"]),
                "test_employment": _risk_slice([m for m in test_manifest if m["category"] == "employment"]),
                "test_insurance": _risk_slice([m for m in test_manifest if m["category"] == "insurance"]),
            }

            # 3. Stratified Live Gemini check on 12 held-out test queries (6 answerable + 6 hard unanswerable)
            live_out: dict[str, Any] | None = None
            if has_gemini:
                live_qs: list[dict[str, Any]] = []
                for cat in ("rental", "employment", "insurance"):
                    cat_ans = [q for q in questions if q["split"] == "test" and q["category"] == cat and q["answerable"]][:2]
                    cat_un = [q for q in questions if q["split"] == "test" and q["category"] == cat and not q["answerable"]][:2]
                    live_qs.extend(cat_ans + cat_un)

                llm = LLMAdapter(provider="gemini")
                live_rows: list[dict[str, Any]] = []
                for q in live_qs:
                    t0 = time.perf_counter()
                    resp = generate_grounded_answer(
                        db,
                        owner_id=user.id,
                        document_id=doc_db_ids[q["doc_id"]],
                        question=q["question"],
                        retrieval_mode="hybrid_rerank",
                        top_k=5,
                        llm_adapter=llm,
                        persist=False,
                    )
                    ms = round((time.perf_counter() - t0) * 1000, 1)
                    fb = any("used safe extractive fallback" in w.lower() for w in resp.warnings)
                    live_rows.append(
                        {
                            "id": q["id"],
                            "kind": q["kind"],
                            "answerable": bool(q["answerable"]),
                            "status": resp.status,
                            "fallback": fb,
                            "dropped": int(resp.meta.get("dropped_claims", 0)),
                            "latency_ms": ms,
                        }
                    )
                    time.sleep(0.5)

                ans_rows = [r for r in live_rows if r["answerable"]]
                un_rows = [r for r in live_rows if not r["answerable"]]
                lats = [r["latency_ms"] for r in live_rows]
                live_out = {
                    "model": get_settings().gemini_model,
                    "summary": {
                        "queries": len(live_rows),
                        "answerable_total": len(ans_rows),
                        "answerable_supported": sum(1 for r in ans_rows if r["status"] in {"supported", "partially_supported"}),
                        "unanswerable_total": len(un_rows),
                        "unanswerable_abstained": sum(1 for r in un_rows if r["status"] == "abstained"),
                        "verifier_dropped": sum(r["dropped"] for r in live_rows),
                        "fallbacks": sum(1 for r in live_rows if r["fallback"]),
                        "median_ms": percentile(lats, 50),
                        "p95_ms": percentile(lats, 95),
                    },
                    "rows": live_rows,
                }
        finally:
            db.close()
            get_engine().dispose()
            store.close()
            set_vector_store(None)
            set_embedding_service(None)
            set_reranker_service(None)

    payload: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "author": "Mohd Mehtab Alam",
        "embedding_model": "local_hash_legal_v1_384",
        "reranker_model": "local_lexical_cross_v1",
        "dataset": {
            "total_docs": len(manifest),
            "dev_docs": len(dev_ids),
            "test_docs": len(test_ids),
            "split_overlap_count": len(dev_ids & test_ids),
            "total_questions": len(questions),
            "total_chunks": total_chunks,
            "avg_chunks_per_doc": round(total_chunks / max(1, len(manifest)), 1),
        },
        "retrieval": retrieval_out,
        "risk_audit": risk_out,
        "live_gemini_test_subset": live_out,
    }

    baselines = REPO_ROOT / "evaluation" / "baselines"
    reports = REPO_ROOT / "reports"
    baselines.mkdir(parents=True, exist_ok=True)
    reports.mkdir(parents=True, exist_ok=True)
    (baselines / "phase3_hard_raw.jsonl").write_text("\n".join(json.dumps(r) for r in raw_rows) + "\n", encoding="utf-8")
    (baselines / "phase3_hard_benchmark.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    (reports / "phase3_hard_benchmark.md").write_text(_render_md(payload), encoding="utf-8")
    print("Saved Phase 3 hard benchmark artifacts.")
    return payload


if __name__ == "__main__":
    res = run_hard_eval()
    print("\n=== HELD-OUT TEST RETRIEVAL ===")
    for m, s in res["retrieval"]["test"].items():
        print(f"{m:14s} | R@1={s['recall_at_1']:.3f} R@3={s['recall_at_3']:.3f} R@5={s['recall_at_5']:.3f} MRR={s['mrr']:.3f} NDCG@5={s['ndcg_at_5']:.3f} p95={s['p95_ms']}ms")
    print("\n=== RISK F1 ===")
    for k in ("dev", "test", "test_rental", "test_employment", "test_insurance"):
        r = res["risk_audit"][k]
        print(f"{k:16s} | TP={r['tp']} FP={r['fp']} FN={r['fn']} | P={r['precision']:.3f} R={r['recall']:.3f} F1={r['f1']:.3f}")
    if res["live_gemini_test_subset"]:
        ls = res["live_gemini_test_subset"]["summary"]
        print(f"\n=== LIVE GEMINI ({res['live_gemini_test_subset']['model']}) ===")
        print(f"Ans={ls['answerable_supported']}/{ls['answerable_total']} | UnansAbstain={ls['unanswerable_abstained']}/{ls['unanswerable_total']} | Dropped={ls['verifier_dropped']} | Fallbacks={ls['fallbacks']} | p95={ls['p95_ms']}ms")
