# LexGuard AI — Citation-Grounded Legal & Policy Intelligence System

**Prepared by:** Mohd Mehtab Alam  
**Current Sprint Status:** **Day 05 / 10 — Risk Auditing and Citation Verification**

We are building LexGuard AI **day by day** following the 10-day sprint plan, testing every module's completion gate before committing and pushing.

## Completed Days
- **Day 01:** Git repo, `.env.example`, `compose.yaml`, FastAPI `/health`, Next.js starter, SQLAlchemy + Alembic `0001_initial`, `scrypt`/JWT auth, owner-scoped storage, starter synthetic dataset & rubric.
- **Day 02:** Safe PDF validator, PyMuPDF line/bbox extractor, multi-column reading order, OCR router + adapter with uncertainty marking, clause-aware multi-page chunker, migration `0002_day2_ingestion_fields`, edge fixtures & line-ID annotations.
- **Day 03:** Cached normalized embeddings (`BAAI/bge-m3` / `local_hash_legal_v1_384`), Qdrant store with UUID5 IDs & mismatch guard, idempotent indexer, structured LLM adapter, `/documents/{id}/chat`, migration `0003_day3_index_metadata`, dev baseline.
- **Day 04:** Legal tokenizer, `BM25Plus`, exact RRF (`k=60`), reranker adapter, unified hybrid pipeline (+ exception neighbors, token budget & scoped BM25 fallback), dev retrieval eval (`R@5=1.000`, `MRR=1.000`, `p95=11.93 ms`).
- **Day 05:**
  - Domain risk checklists (`rental`, `employment`, `insurance`) in `backend/app/config/risk_rules.yaml`
  - Untrusted-text prompt templates & prompt-injection detector (`backend/app/intelligence/prompts.py`)
  - Fail-closed citation & claim verifier (`backend/app/intelligence/citation_verifier.py`) checking ID scope, exact numbers/dates, negation flips, quote match (with 1 repair), entailment & hidden exceptions
  - Full-clause bounded batch risk engine (`backend/app/intelligence/risk_engine.py`) + verified Q&A generator (`backend/app/intelligence/generator.py`)
  - Alembic migration `0004_day5_audit_verification` + owner-scoped `POST /documents/{id}/audit`, `GET /audits/{id}`, `GET /documents/{id}/audits`

## Run Locally
```bash
python scripts/generate_starter_dataset.py
python scripts/generate_day2_fixtures.py
cd backend && alembic upgrade head
uvicorn app.main:app --reload --port 8000
python -m pytest backend/tests -v
```
