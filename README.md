# LexGuard AI — Citation-Grounded Legal & Policy Intelligence System

**Prepared by:** Mohd Mehtab Alam  
**Current Sprint Status:** **Day 02 / 10 — PDF Ingestion and Clause Extraction**

We are building LexGuard AI **day by day** following the 10-day sprint plan, testing every module's completion gate before committing and pushing.

## Completed Days
- **Day 01:** Git repo, `.env.example`, `compose.yaml`, FastAPI `/health`, Next.js starter, SQLAlchemy + Alembic initial migration, `scrypt`/JWT auth, owner-scoped storage, starter synthetic dataset & rubric.
- **Day 02:**
  - Safe PDF validator (signature, size, page limit, encryption, corruption) in `backend/app/ingestion/pdf_parser.py`
  - PyMuPDF line + bounding-box extractor with multi-column reading order & stable IDs (`p{page}_l{line}`)
  - Page router (`digital` / `scanned` / `mixed` / `empty`) + pluggable OCR adapter (`PaddleOCR` / `Tesseract` / explicit uncertainty fallback)
  - Clause-aware chunker preserving numbering, headings, overlap, **cross-page spans**, and **exceptions**
  - Alembic migration `0002_day2_ingestion_fields` + owner-scoped `GET /documents/{id}/lines` & `GET /documents/{id}/chunks`
  - Edge fixtures (`multipage`, `two-column`, `scanned`, `empty`, `corrupt`) + line-ID evidence annotations (`evaluation/datasets/evidence_annotations.jsonl`)

## Run Locally
```bash
python scripts/generate_starter_dataset.py
python scripts/generate_day2_fixtures.py
cd backend && alembic upgrade head
uvicorn app.main:app --reload --port 8000
python -m pytest backend/tests -v
```
