# LexGuard AI — Citation-Grounded Legal & Policy Intelligence System

**Prepared by:** Mohd Mehtab Alam  
**Current Sprint Status:** **Day 07 / 10 — Frontend & End-to-End Product**

We are building LexGuard AI **day by day** following the 10-day sprint plan, testing every module's completion gate before committing and pushing.

## Completed Days
- **Day 01:** Git repo, `.env.example`, `compose.yaml`, FastAPI `/health`, Next.js starter, SQLAlchemy + Alembic `0001_initial`, `scrypt`/JWT auth, owner-scoped storage, starter synthetic dataset & rubric.
- **Day 02:** Safe PDF validator, PyMuPDF line/bbox extractor, multi-column reading order, OCR router + adapter with uncertainty marking, clause-aware multi-page chunker, migration `0002`, edge fixtures & line-ID annotations.
- **Day 03:** Cached normalized embeddings (`BAAI/bge-m3` / `local_hash_legal_v1_384`), Qdrant store with UUID5 IDs & mismatch guard, idempotent indexer, structured LLM adapter, `/documents/{id}/chat`, migration `0003`, dev baseline.
- **Day 04:** Legal tokenizer, `BM25Plus`, exact RRF (`k=60`), reranker adapter, unified hybrid pipeline (+ exception neighbors, token budget & scoped BM25 fallback), dev retrieval eval (`R@5=1.000`, `MRR=1.000`, `p95=11.93 ms`).
- **Day 05:** Risk rules (`rental`, `employment`, `insurance`), prompt-injection fencing/detection, fail-closed citation verifier, full-clause batch risk engine, migration `0004`, `/documents/{id}/audit` & `/audits/{id}`.
- **Day 06:** Celery/Redis worker tasks (+ eager local fallback), `/status`, `/retry`, `/citations/{id}`, versioned Indian policy KB (`/policy/sources`, `/policy-compare`), `409` not-ready guards & migration `0005`.
- **Day 07:**
  - Full Next.js + TypeScript + Tailwind workspace (`frontend/app/`, `components/`, `lib/`)
  - Auth/login, private document dashboard, drag/drop upload with privacy/size notice, polling status with backoff & retry/delete
  - Risk summary/filter cards, **PDF.js viewer** with bounding-box viewport highlights & multi-page evidence navigation
  - Document-scoped Q&A chat panel with persistent history (`chat_messages`), explicit abstention & **English/Hindi toggle** preserving numbers/original quotes
  - Short-lived signed PDF URLs (`GET /documents/{id}/signed-url`) & migration `0006_day7_chat_history_and_hi`

## Run Locally
```bash
# Backend
cd backend && alembic upgrade head
uvicorn app.main:app --reload --port 8000

# Frontend (separate terminal)
cd frontend && npm install && npm run dev

# Tests
python -m pytest backend/tests -v
```
