# LexGuard AI — System Architecture

**Prepared by:** Mohd Mehtab Alam  
**Release:** `v1.0.0`

LexGuard AI is a **citation-grounded, owner-isolated legal & policy intelligence platform** built for Indian rental agreements, employment offer letters, and health insurance policies. Every generated risk flag and Q&A claim must resolve back to verifiable page/line spans and bounding boxes inside the user's private PDF.

---

## 1. High-Level Pipeline

```mermaid
flowchart TD
    UI["Next.js 15 Frontend (PDF.js Viewer, Risk Audit, EN/HI Chat, /evaluation)"]
    API["FastAPI Backend (JWT Auth, Signed URLs, Rate Limit, Security Headers)"]
    STORE["Private Storage (owners/{owner_id}/docs & reports)"]
    DB["PostgreSQL / SQLite (SQLAlchemy + Alembic 0001-0006)"]
    QDRANT["Qdrant Vector Store (UUID5 IDs, owner_id + doc_id filter)"]
    WORKER["Celery / Redis Worker (TASK_EAGER=true fallback locally)"]

    INGEST["PDF Validator -> PyMuPDF Lines/BBoxes -> OCR Router -> Clause Chunker"]
    RETRIEVE["Hybrid Retrieval: BM25Plus + Dense BGE/Hash -> RRF (k=60) -> Reranker"]
    VERIFY["Fail-Closed Citation Verifier (IDs, Dates, INR/Numbers, Negations, Provisos)"]
    AUDIT["Full-Clause Batch Risk Engine (risk_rules.yaml) + Policy KB Compare"]
    REPORT["fpdf2 Audit Report Renderer (Quotes, P:L Citations, Warnings, Disclaimer)"]

    UI <--> API
    API <--> STORE
    API <--> DB
    API --> WORKER
    WORKER --> INGEST
    INGEST --> DB
    INGEST --> QDRANT
    API --> RETRIEVE
    RETRIEVE <--> QDRANT
    RETRIEVE <--> DB
    RETRIEVE --> VERIFY
    WORKER --> AUDIT
    AUDIT --> VERIFY
    AUDIT --> DB
    API --> REPORT
    REPORT --> STORE
```

## 2. Core Components

| Layer | Directory / Files | Responsibility |
| --- | --- | --- |
| API & Auth | `backend/app/api/`, `security.py`, `rate_limit.py` | Register/login (`scrypt` + HS256 JWT), short-lived HMAC-signed URLs (`300s`), sliding-window rate limits, global security headers, strict `owner_id` scoping. |
| Storage | `backend/app/storage.py` | Owner-isolated local private storage (`owners/{owner_id}/docs` and `reports`); path-traversal guards; swappable for S3/MinIO. |
| Ingestion & OCR | `backend/app/ingestion/` | Signature/size/encryption/page-cap validation, PyMuPDF line extraction with bounding boxes, two-column reading order, OCR router with explicit uncertainty flags, cross-page clause chunker. |
| Retrieval | `backend/app/retrieval/` | Legal-aware tokenizer, `BM25Plus`, normalized cached embeddings (`BAAI/bge-m3` or deterministic `local_hash_legal_v1_384`), Qdrant store with dimension/model mismatch guard, RRF (`k=60`), reranker adapter, exception-neighbor expansion. |
| Intelligence & Verification | `backend/app/intelligence/` | Prompt-injection fencing/detection, structured LLM adapter (+ `extractive_local` fallback), fail-closed citation verifier, full-clause batch risk engine (`config/risk_rules.yaml`), EN/HI translator preserving exact numbers, policy comparison. |
| Policy KB | `backend/app/legal/`, `data/policy_sources/sources.json` | Versioned Indian policy references with provenance checksums, validity status (`verified` / `superseded` / `unknown`), applicability checks. |
| Background Jobs | `backend/app/workers/` | Celery/Redis lifecycle (`queued -> parsing -> indexing -> ready -> auditing -> complete/failed`), progress tracking, retries, idempotency, `TASK_EAGER=true` local mode. |
| PDF Reports | `backend/app/reports/render.py`, `api/report.py` | Downloadable `fpdf2` audit PDF with original quotes, `P{page}:L{start}-{end}` citations, coverage metrics, OCR/injection warnings, and non-legal-advice disclaimer. |
| Evaluation | `evaluation/`, `reports/benchmark.md` | Frozen `dev`/`test` splits (zero overlap), pure metric library, reproducible 4-pipeline benchmark, risk F1, adversarial verifier checks, JSON/JSONL/Markdown artifacts. |
| Frontend | `frontend/app/`, `frontend/components/` | Next.js 15 + TypeScript + Tailwind UI: Dashboard, Upload, Processing Status, PDF.js bounding-box highlighter, Risk Audit cards, Grounded Q&A chat with EN/HI toggle, Policy Sources viewer, Evaluation dashboard. |

## 3. Data Model & Migrations
Alembic migrations `0001_initial` through `0006_day7_chat_history_and_hi` manage:
- `users`
- `documents` (owner-scoped metadata, job status, progress, OCR warnings, checksum)
- `extraction_lines` (exact `line_id`, page, reading order, bbox, OCR confidence)
- `chunks` (clause heading/number, `line_ids`, multi-page `spans`, content hash)
- `audits` & `findings` (coverage metrics, prompt-injection flags, severity, `support_status`, `requires_review`, Hindi rationale, policy comparison)
- `claims` & `citations` (authoritative evidence references linked to bboxes/spans)
- `legal_sources` (versioned official Indian policy corpus)
- `chat_messages` (document-scoped EN/HI conversation history)

## 4. Security & Isolation Invariants
1. **Zero cross-owner leakage:** Every DB query, storage path, vector query/delete, citation lookup, chat history read, and PDF export enforces `owner_id`. Cross-user probes return `404` or `401`.
2. **Untrusted PDF content:** Document text is fenced inside `<untrusted_document_evidence>` and scanned for prompt injection; the deterministic verifier runs independently of model output.
3. **Full deletion cleanup:** `DELETE /documents/{id}` removes the source PDF, cached exported report PDFs, Qdrant vectors, and cascades DB deletion across lines, chunks, audits, findings, claims, citations, and chat messages.
4. **Fail-closed production startup:** `validate_security_config()` refuses to start when `APP_ENV=production` with a weak/default `SECRET_KEY` or wildcard `*` CORS origin.
