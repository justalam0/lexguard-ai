# LexGuard AI — Citation-Grounded Legal & Policy Intelligence System

**Prepared by:** Mohd Mehtab Alam  
**Current Sprint Status:** **Day 01 / 10 — Foundation and Dataset**

We are building LexGuard AI **day by day** following the 10-day sprint plan, testing every module's completion gate before committing and pushing.

## Day 01 Checklist
- [x] Git repo initialized, `.gitignore`, `.env.example`, `compose.yaml` (Postgres, Qdrant, Redis)
- [x] FastAPI `/health` + Next.js starter UI
- [x] SQLAlchemy models & Alembic initial migration (`users`, `documents`, `extraction_lines`, `chunks`, `audits`, `findings`, `claims`, `citations`)
- [x] scrypt password hashing + HS256 JWT auth (`/auth/register`, `/auth/login`, `/auth/me`)
- [x] Owner-scoped document repository + private local storage adapter + basic PDF validation
- [x] Synthetic rental/employment/insurance PDFs, `data/manifest.jsonl`, rubric & initial `dev`/`test` questions

## Run Locally (Day 1)
```bash
# 1. Generate synthetic starter fixtures
python scripts/generate_starter_dataset.py

# 2. Run Alembic migration
cd backend && alembic upgrade head

# 3. Start FastAPI backend
uvicorn app.main:app --reload --port 8000

# 4. Run Day 1 tests
python -m pytest backend/tests -v
```
