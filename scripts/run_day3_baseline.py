"""Save reproducible Day 3 dense-only RAG dev baseline outputs, config IDs, and latency.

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
from app.intelligence.llm import LLMAdapter  # noqa: E402
from app.models.entities import Document, User  # noqa: E402
from app.repositories.chunks import replace_chunks, replace_extraction_lines  # noqa: E402
from app.retrieval.dense import dense_retrieve  # noqa: E402
from app.retrieval.embeddings import EmbeddingService  # noqa: E402
from app.retrieval.vector_store import VectorStore  # noqa: E402
from app.security import hash_password, sha256_bytes  # noqa: E402


def main() -> None:
    manifest = [
        json.loads(line)
        for line in (REPO_ROOT / "data" / "manifest.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    dev_docs = {m["doc_id"]: m for m in manifest if m["split"] == "dev"}
    dev_qs = [
        json.loads(line)
        for line in (REPO_ROOT / "evaluation" / "datasets" / "dev_questions.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    with tempfile.TemporaryDirectory(prefix="lexguard_d3_") as tmp:
        db_url = f"sqlite:///{(Path(tmp) / 'dev_base.db').as_posix()}"
        os.environ["DATABASE_URL"] = db_url
        reset_settings_cache()
        configure_database(db_url)
        init_db()

        emb = EmbeddingService(provider="local_hash", dim=384)
        store = VectorStore(mode="memory", collection_name="day3_dev_baseline")
        llm = LLMAdapter(provider="extractive_local")
        db = get_session_factory()()

        try:
            user = User(email="dev@lexguard.local", full_name="Mohd Mehtab Alam", password_hash=hash_password("DevPass123!"))
            db.add(user)
            db.commit()
            db.refresh(user)

            id_map: dict[str, str] = {}
            for doc_key, meta in dev_docs.items():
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
                id_map[doc_key] = doc.id

            outputs = []
            for q in dev_qs:
                t0 = time.perf_counter()
                evidence, ret_meta = dense_retrieve(
                    db,
                    query=q["question"],
                    owner_id=user.id,
                    document_id=id_map[q["doc_id"]],
                    top_k=5,
                    embedder=emb,
                    vector_store=store,
                )
                draft, warning = llm.answer_question(q["question"], evidence)
                latency_ms = round((time.perf_counter() - t0) * 1000, 2)
                outputs.append(
                    {
                        "id": q["id"],
                        "doc_id": q["doc_id"],
                        "question": q["question"],
                        "answerable": q["answerable"],
                        "status": "abstained" if draft.status == "insufficient_evidence" else "supported",
                        "answer": draft.summary,
                        "evidence_ids": [c.evidence_ids for c in draft.claims],
                        "top_retrieved": [e["chunk_id"] for e in evidence],
                        "latency_ms": latency_ms,
                        "warning": warning,
                    }
                )

            out_dir = REPO_ROOT / "evaluation" / "baselines"
            out_dir.mkdir(parents=True, exist_ok=True)
            payload = {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "author": "Mohd Mehtab Alam",
                "split": "dev",
                "mode": "dense_only_baseline",
                "embedding_model": emb.model_id,
                "embedding_dim": emb.dimension,
                "llm_model": llm.model_id,
                "top_k": 5,
                "case_count": len(outputs),
                "outputs": outputs,
            }
            out_file = out_dir / "day3_dense_dev_baseline.json"
            out_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            print(f"Saved Day 3 dev baseline ({len(outputs)} cases) to {out_file}")
        finally:
            db.close()
            get_engine().dispose()
            store.close()


if __name__ == "__main__":
    main()
