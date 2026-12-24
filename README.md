# LexGuard AI — Citation-Grounded Legal & Policy Intelligence System

**Prepared by:** Mohd Mehtab Alam  
**Current Sprint Status:** **Day 06 / 10 — Backend Orchestration & Official Policy Sources**

We are building LexGuard AI **day by day** following the 10-day sprint plan, testing every module's completion gate before committing and pushing.

## Completed Days
- **Day 01:** Git repo, `.env.example`, `compose.yaml`, FastAPI `/health`, Next.js starter, SQLAlchemy + Alembic `0001_initial`, `scrypt`/JWT auth, owner-scoped storage, starter synthetic dataset & rubric.
- **Day 02:** Safe PDF validator, PyMuPDF line/bbox extractor, multi-column reading order, OCR router + adapter with uncertainty marking, clause-aware multi-page chunker, migration `0002`, edge fixtures & line-ID annotations.
- **Day 03:** Cached normalized embeddings (`BAAI/bge-m3` / `local_hash_legal_v1_384`), Qdrant store with UUID5 IDs & mismatch guard, idempotent indexer, structured LLM adapter, `/documents/{id}/chat`, migration `0003`, dev baseline.
- **Day 04:** Legal tokenizer, `BM25Plus`, exact RRF (`k=60`), reranker adapter, unified hybrid pipeline (+ exception neighbors, token budget & scoped BM25 fallback), dev retrieval eval (`R@5=1.000`, `MRR=1.000`, `p95=11.93 ms`).
- **Day 05:** Risk rules (`rental`, `employment`, `insurance`), prompt-injection fencing/detection, fail-closed citation verifier, full-clause batch risk engine, migration `0004`, `/documents/{id}/audit` & `/audits/{id}`.
- **Day 06:**
  - Celery/Redis worker tasks (`backend/app/workers/tasks.py`) with `queued -> parsing -> indexing -> ready -> auditing -> complete/failed`, progress, bounded retries, idempotency & eager local fallback
  - Full backend API surface: `/documents/{id}/status`, `/documents/{id}/retry`, `/citations/{id}`, `/policy/sources`, `/policy/sources/{id}/review`, `/documents/{id}/policy-compare` (+ `409` guard on not-ready docs)
  - Curated versioned Indian policy KB (`data/policy_sources/sources.json`, `backend/app/legal/`) separating verified/superseded/unknown sources with checksums & effective dates
  - Separate contract vs official policy comparison (`backend/app/intelligence/policy_compare.py`) + migration `0005_day6_jobs_and_policy`

## Run Locally
```bash
python scripts/generate_starter_dataset.py
python scripts/generate_day2_fixtures.py
cd backend && alembic upgrade head
uvicorn app.main:app --reload --port 8000
python -m pytest backend/tests -v
```
