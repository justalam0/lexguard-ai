"""Day 4 development retrieval evaluation: BM25 vs Dense vs Hybrid vs Hybrid+Rerank.

Strictly evaluates on the DEV split (never tunes on held-out test split).
Measures Recall@5, Recall@10, MRR, and median/p95 retrieval latency.
Author: Mohd Mehtab Alam
"""

from __future__ import annotations

import json
import math
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import reset_settings_cache  # noqa: E402
from app.db import configure_database, get_engine, get_session_factory, init_db  # noqa: E402
from app.ingestion.chunker import chunk_lines  # noqa: E402
from app.ingestion.indexer import index_document_chunks  # noqa: E402
from app.ingestion.ocr import OCRAdapter  # noqa: E402
from app.ingestion.pdf_parser import parse_pdf_bytes  # noqa: E402
from app.models.entities import Document, User  # noqa: E402
from app.repositories.chunks import replace_chunks, replace_extraction_lines  # noqa: E402
from app.retrieval.embeddings import EmbeddingService  # noqa: E402
from app.retrieval.pipeline import retrieve_evidence  # noqa: E402
from app.retrieval.reranker import RerankerService  # noqa: E402
from app.retrieval.vector_store import VectorStore  # noqa: E402
from app.security import hash_password, sha256_bytes  # noqa: E402


def _percentile(vals: list[float], pct: float) -> float:
    if not vals:
        return 0.0
    ordered = sorted(vals)
    pos = (len(ordered) - 1) * (pct / 100.0)
    lo, hi = math.floor(pos), math.ceil(pos)
    return round(ordered[lo] if lo == hi else ordered[lo] * (1 - (pos - lo)) + ordered[hi] * (pos - lo), 2)


def _chunk_hits_gt(chunk: dict, gt_line_ids: set[str]) -> bool:
    return bool(set(chunk.get("line_ids", [])) & gt_line_ids)


def run_dev_retrieval_eval() -> dict:
    manifest = [
        json.loads(line)
        for line in (REPO_ROOT / "data" / "manifest.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    dev_docs = {m["doc_id"]: m for m in manifest if m["split"] == "dev"}
    dev_qs = {
        q["id"]: q
        for q in (
            json.loads(line)
            for line in (REPO_ROOT / "evaluation" / "datasets" / "dev_questions.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    }
    annotations = [
        json.loads(line)
        for line in (REPO_ROOT / "evaluation" / "datasets" / "evidence_annotations.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    # Strictly filter to dev split only!
    dev_eval_items = [a for a in annotations if a["split"] == "dev" and a["question_id"] in dev_qs]

    # Add a paraphrase query variant per dev item to verify both exact & paraphrase retrieval.
    paraphrases = {
        "dev_q1": "How much upfront money do I deposit and when is it returned?",
        "dev_q3": "What is the resignation notice duration and buyout cost?",
        "dev_q4": "Is there a daily limit on hospital room charges?",
    }

    with tempfile.TemporaryDirectory(prefix="lexguard_d4_") as tmp:
        db_url = f"sqlite:///{(Path(tmp) / 'd4_eval.db').as_posix()}"
        os.environ["DATABASE_URL"] = db_url
        reset_settings_cache()
        configure_database(db_url)
        init_db()

        emb = EmbeddingService(provider="local_hash", dim=384)
        store = VectorStore(mode="memory", collection_name="day4_dev_eval")
        reranker = RerankerService(provider="local")
        db = get_session_factory()()

        try:
            user = User(email="eval@lexguard.local", full_name="Mohd Mehtab Alam", password_hash=hash_password("EvalPass123!"))
            db.add(user)
            db.commit()
            db.refresh(user)

            id_by_filename: dict[str, str] = {}
            for meta in dev_docs.values():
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
                    status="parsed",
                )
                db.add(doc)
                db.commit()
                db.refresh(doc)
                replace_extraction_lines(db, doc.id, user.id, parsed.lines)
                replace_chunks(db, doc.id, user.id, chunk_lines(parsed.lines))
                index_document_chunks(db, document_id=doc.id, owner_id=user.id, embedder=emb, vector_store=store)
                id_by_filename[meta["filename"]] = doc.id

            queries = []
            for item in dev_eval_items:
                qid = item["question_id"]
                queries.append({"id": qid, "kind": "exact", "filename": item["filename"], "query": dev_qs[qid]["question"], "gt_lines": set(item["ground_truth_line_ids"])})
                if qid in paraphrases:
                    queries.append({"id": f"{qid}_para", "kind": "paraphrase", "filename": item["filename"], "query": paraphrases[qid], "gt_lines": set(item["ground_truth_line_ids"])})

            modes = ["bm25", "dense", "hybrid", "hybrid_rerank"]
            summary: dict[str, dict] = {}
            for mode in modes:
                r5_hits = 0
                r10_hits = 0
                rr_sum = 0.0
                latencies: list[float] = []
                details = []
                for q in queries:
                    doc_id = id_by_filename[q["filename"]]
                    results, meta = retrieve_evidence(
                        db,
                        query=q["query"],
                        owner_id=user.id,
                        document_id=doc_id,
                        mode=mode,
                        dense_k=20,
                        bm25_k=20,
                        rrf_k=60,
                        rerank_candidates_k=15,
                        top_k=10,
                        embedder=emb,
                        vector_store=store,
                        reranker=reranker,
                    )
                    latencies.append(float(meta["latency_ms"]))
                    hit_rank = next(
                        (idx for idx, ch in enumerate(results, start=1) if _chunk_hits_gt(ch, q["gt_lines"])),
                        None,
                    )
                    hit5 = 1 if (hit_rank is not None and hit_rank <= 5) else 0
                    hit10 = 1 if (hit_rank is not None and hit_rank <= 10) else 0
                    rr = (1.0 / hit_rank) if hit_rank is not None else 0.0
                    r5_hits += hit5
                    r10_hits += hit10
                    rr_sum += rr
                    details.append({"id": q["id"], "kind": q["kind"], "hit_rank": hit_rank, "rr": round(rr, 4), "latency_ms": meta["latency_ms"]})

                n = max(1, len(queries))
                summary[mode] = {
                    "queries": len(queries),
                    "recall_at_5": round(r5_hits / n, 4),
                    "recall_at_10": round(r10_hits / n, 4),
                    "mrr": round(rr_sum / n, 4),
                    "median_latency_ms": _percentile(latencies, 50),
                    "p95_latency_ms": _percentile(latencies, 95),
                    "details": details,
                }

            payload = {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "author": "Mohd Mehtab Alam",
                "split": "dev",
                "config": {
                    "rrf_k": 60,
                    "dense_k": 20,
                    "bm25_k": 20,
                    "rerank_candidates_k": 15,
                    "top_k": 5,
                    "embedding_model": emb.model_id,
                    "reranker_model": reranker.model_id,
                },
                "results": summary,
                "note": (
                    "Measured on small dev split (exact + paraphrase queries) using local offline adapters. "
                    "Test split was NOT touched during tuning."
                ),
            }
            out_path = REPO_ROOT / "evaluation" / "baselines" / "day4_retrieval_dev_eval.json"
            out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            print(f"Saved Day 4 dev retrieval eval to {out_path}")
            return payload
        finally:
            db.close()
            get_engine().dispose()
            store.close()


if __name__ == "__main__":
    res = run_dev_retrieval_eval()
    for m, stats in res["results"].items():
        print(f"{m:14s} | R@5={stats['recall_at_5']:.3f} R@10={stats['recall_at_10']:.3f} MRR={stats['mrr']:.3f} p95={stats['p95_latency_ms']}ms")
