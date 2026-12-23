# LexGuard AI — Citation-Grounded Legal & Policy Intelligence System

**Prepared by:** Mohd Mehtab Alam  
**Current Sprint Status:** **Day 03 / 10 — Dense Retrieval and RAG Baseline**

We are building LexGuard AI **day by day** following the 10-day sprint plan, testing every module's completion gate before committing and pushing.

## Completed Days
- **Day 01:** Git repo, `.env.example`, `compose.yaml`, FastAPI `/health`, Next.js starter, SQLAlchemy + Alembic migration `0001_initial`, `scrypt`/JWT auth, owner-scoped storage, synthetic starter dataset & rubric.
- **Day 02:** Safe PDF validator, PyMuPDF line/bbox extractor, multi-column reading order, OCR router + adapter with uncertainty marking, clause-aware multi-page chunker, migration `0002_day2_ingestion_fields`, edge fixtures & line-ID annotations.
- **Day 03:**
  - Cached, normalized, batched embeddings adapter (`BAAI/bge-m3` / `local_hash_legal_v1_384`) in `backend/app/retrieval/embeddings.py`
  - Owner/doc-scoped Qdrant store with cosine distance, deterministic UUID5 point IDs & model-mismatch guard in `backend/app/retrieval/vector_store.py`
  - Idempotent indexer (`backend/app/ingestion/indexer.py`) + dense top-k retrieval (`backend/app/retrieval/dense.py`)
  - Structured LLM provider adapter with timeout/retry/fallback (`backend/app/intelligence/llm.py`) + `POST /documents/{id}/chat` (`backend/app/api/chat.py`)
  - Alembic migration `0003_day3_index_metadata` + raw reproducible dev baseline saved to `evaluation/baselines/day3_dense_dev_baseline.json`

## Run Locally
```bash
python scripts/generate_starter_dataset.py
python scripts/generate_day2_fixtures.py
python scripts/run_day3_baseline.py
cd backend && alembic upgrade head
uvicorn app.main:app --reload --port 8000
python -m pytest backend/tests -v
```
