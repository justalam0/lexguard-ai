# LexGuard AI — Citation-Grounded Legal & Policy Intelligence System

**Prepared by:** Mohd Mehtab Alam  
**Current Sprint Status:** **Day 04 / 10 — Hybrid Search and Reranking**

We are building LexGuard AI **day by day** following the 10-day sprint plan, testing every module's completion gate before committing and pushing.

## Completed Days
- **Day 01:** Git repo, `.env.example`, `compose.yaml`, FastAPI `/health`, Next.js starter, SQLAlchemy + Alembic `0001_initial`, `scrypt`/JWT auth, owner-scoped storage, synthetic starter dataset & rubric.
- **Day 02:** Safe PDF validator, PyMuPDF line/bbox extractor, multi-column reading order, OCR router + adapter with uncertainty marking, clause-aware multi-page chunker, migration `0002_day2_ingestion_fields`, edge fixtures & line-ID annotations.
- **Day 03:** Cached normalized embeddings (`BAAI/bge-m3` / `local_hash_legal_v1_384`), owner/doc-scoped Qdrant store with UUID5 IDs & mismatch guard, idempotent indexer, structured LLM adapter, `/documents/{id}/chat`, migration `0003_day3_index_metadata`, dev baseline.
- **Day 04:**
  - Legal-aware tokenizer (`backend/app/retrieval/tokenizer.py`) preserving clause numbers, INR amounts, percentages, dates & negations
  - Per-document `BM25Okapi` (`backend/app/retrieval/bm25.py`) + exact Reciprocal Rank Fusion (`k=60`, `backend/app/retrieval/hybrid.py`)
  - Reranker adapter (`backend/app/retrieval/reranker.py`) + unified pipeline with exception-neighbor expansion, token budget, scoped BM25 fallback & timing logs (`backend/app/retrieval/pipeline.py`)
  - Dev retrieval evaluation (`evaluation/retrieval_eval.py`) comparing `bm25`, `dense`, `hybrid`, and `hybrid_rerank` on exact + paraphrase queries

## Run Locally
```bash
python scripts/generate_starter_dataset.py
python scripts/generate_day2_fixtures.py
python -m evaluation.retrieval_eval
cd backend && alembic upgrade head
uvicorn app.main:app --reload --port 8000
python -m pytest backend/tests -v
```
