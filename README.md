# LexGuard AI — Citation-Grounded Legal & Policy Intelligence System

**Built by:** Mohd Mehtab Alam  
**Version:** `v1.0.0` • **Status:** Released (10 / 10 Sprint Days Complete)

LexGuard AI is an end-to-end **AI Policy & Contract Auditor** tailored for Indian rental agreements, employment offer letters, and health insurance policies. Users upload a PDF and receive:
- **Risky / hidden clause flags** (lock-in periods, steep deposits, notice buyouts, non-competes, room-rent sub-limits, waiting periods, co-pays)
- **Exact page & line citations** with interactive **PDF.js bounding-box highlights**
- **Fail-closed claim verification** blocking fabricated evidence IDs, altered INR amounts/dates, and ungrounded answers (explicit `ABSTAINED` when unsupported)
- **Plain-English explanations** preserving exact numbers and verbatim English quotes
- **Downloadable PDF audit reports** with SHA-256 checksums, clause coverage, OCR/injection warnings, and legal review notice

> **Disclaimer:** LexGuard AI produces automated screening flags only — **not definitive legal advice**. High-risk and uncertain findings require qualified human legal review.

---

## Architecture

```mermaid
flowchart LR
    U["Next.js 15 UI"] --> A["FastAPI API (JWT + Signed URLs + Rate Limit)"]
    A --> P["PDF Parser + OCR Router + Clause Chunker"]
    P --> DB["PostgreSQL / SQLite"]
    P --> Q["Qdrant Vectors"]
    A --> R["Hybrid RAG (BM25Plus + Dense + RRF + Rerank)"]
    R --> V["Fail-Closed Citation Verifier"]
    DB --> E["Full-Clause Risk Engine + Policy KB"]
    E --> V
    V --> REP["fpdf2 Audit Report PDF"]
```

Detailed design: [docs/architecture.md](docs/architecture.md) • Security model: [docs/threat_model.md](docs/threat_model.md) • Deploy guide: [docs/deploy.md](docs/deploy.md) • Demo walkthrough: [docs/demo.md](docs/demo.md)

---

## Real Measured Results (`v1.0.0` Benchmark — No False Numbers)

Generated reproducibly via `python evaluation/run.py` on frozen synthetic fixtures (`3 dev` docs, `3` held-out `test` docs, **`0` document overlap**, offline deterministic adapters `local_hash` + `extractive_local`):

### Held-Out `test` Split

| Architecture | Recall@5 | MRR | Citation Accuracy | Unsupported Rate | Abstention | Overlap Proxy | p95 Latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `direct_llm` *(no retrieval)* | N/A | N/A | N/A | `1.000` | `1.000` | N/A | `0.0 ms` |
| `dense_rag` | `1.000` | `1.000` | `1.000` | `0.000` | `1.000` | `1.000` | `13.47 ms` |
| `hybrid_rag` | `1.000` | `1.000` | `1.000` | `0.000` | `1.000` | `1.000` | `13.93 ms` |
| `hybrid_rerank_verify` | `1.000` | `1.000` | `1.000` | `0.000` | `1.000` | `1.000` | `15.25 ms` |

- **Full-Clause Risk Audit F1:** `dev = 1.000` (`TP=9, FP=0, FN=0`) • held-out **`test = 0.923`** (`TP=6, FP=1, FN=0` — honest FP preserved untouched, zero test-set tuning)
- **Adversarial Verifier Suite:** **`5/5`** attacks caught (fabricated ID, altered INR amount, altered duration, dropped proviso, flipped negation)
- **OCR Uncertainty Detection:** `edge_scanned_rental.pdf` flagged `has_uncertain_ocr=True`
- **Test Suite:** **`44 passed, 0 failed`** (`python -m pytest backend/tests -v`)

Full report, hashes & honest limitations: [reports/benchmark.md](reports/benchmark.md) • Raw JSONL: [evaluation/baselines/day9_raw_predictions.jsonl](evaluation/baselines/day9_raw_predictions.jsonl)

### Phase 2 & 3 — Live Gemini (`gemini-3.5-flash-lite`) + Hard 30-PDF Multi-Page Benchmark

Across **`30` synthetic 8-page PDFs (`240` pages, `734` chunks, `15 dev` / `15` held-out `test`, `0` overlap)** with near-duplicate keyword traps and cross-page exceptions:

| Retrieval Mode (Held-out `test`, 15 queries) | Recall@1 | Recall@3 | Recall@5 | MRR | NDCG@5 | p95 Latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `bm25` (`BM25Plus`) | `0.867` | `1.000` | `1.000` | `0.933` | `0.951` | `3.41 ms` |
| `dense` (`local_hash_legal_v1_384`) | `0.733` | `0.933` | `0.933` | `0.811` | `0.842` | `18.07 ms` |
| `hybrid` (RRF `k=60`) | `0.800` | `1.000` | `1.000` | `0.900` | `0.926` | `19.77 ms` |
| `hybrid_rerank` (`local_lexical_cross_v1`) | `0.733` | `1.000` | `1.000` | `0.867` | `0.902` | `19.93 ms` |

- **Multi-Page Risk Audit F1 (`test`):** `P=0.727, R=1.000, F1=0.842` (`TP=24, FP=9, FN=0` — FPs caused by negated safe clauses like *"no minimum stay"* / *"no proportionate deductions"*)
- **Live Gemini (`gemini-3.5-flash-lite`, `x-goog-api-key` header) on 12 tricky held-out `test` queries:** **`6/6`** answerable supported, **`6/6`** hard unanswerables properly **`ABSTAINED`**, **`0`** verifier drops, **`0`** fallbacks (`p95 = 4798.79 ms`)
- **Live LLM Judge sanity check (Phase 2 starter set):** [reports/phase2_live_llm_benchmark.md](reports/phase2_live_llm_benchmark.md) • **Hard Benchmark Report:** [reports/phase3_hard_benchmark.md](reports/phase3_hard_benchmark.md)

---

## Quick Start (Local — No Docker Required)

```bash
# 1. Configure environment
cp .env.example .env

# 2. Backend (Terminal 1)
cd backend
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# 3. Frontend (Terminal 2)
cd frontend
npm ci
npm run dev
```

Open **http://localhost:3000** (API docs: **http://localhost:8000/docs**).

### Run Tests & Benchmark
```bash
python -m pytest backend/tests -v
python evaluation/run.py
cd frontend && npm run build
```

For full-stack **Docker Compose** (Postgres + Qdrant + Redis + Celery + Backend + Frontend), see [docs/deploy.md](docs/deploy.md).

---

## Key API Endpoints

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Service & database health check |
| `POST` | `/auth/register`, `/auth/login`, `GET /auth/me` | `scrypt` + HS256 JWT authentication |
| `POST` / `GET` | `/documents`, `/documents/{id}`, `DELETE /documents/{id}` | Upload, list, inspect & cascade-delete (PDF, reports, vectors, DB) |
| `GET` / `POST` | `/documents/{id}/status`, `/retry`, `/index`, `/lines`, `/chunks` | Async lifecycle, retry, re-index & citation line/chunk lookup |
| `GET` | `/documents/{id}/signed-url`, `/documents/{id}/file` | Short-lived HMAC-signed private PDF access (`300s`) |
| `POST` / `GET` | `/documents/{id}/audit`, `/audits`, `/audits/{id}` | Full-clause risk audit & verified findings |
| `GET` | `/audits/{id}/report`, `/report/signed-url`, `/documents/{id}/report` | Downloadable `fpdf2` PDF audit report |
| `POST` / `GET` | `/documents/{id}/chat` | Document-scoped grounded Q&A & persistent chat history |
| `GET` | `/citations/{id}` | Owner-isolated citation resolution with bounding boxes |
| `GET` / `POST` | `/policy/sources`, `/documents/{id}/policy-compare` | Versioned Indian policy KB & comparison |
| `GET` | `/evaluation/benchmark` | Real Day 09 benchmark metrics JSON |

---

## Honest Limitations
- Small synthetic benchmark (`6` short PDFs) evaluated with offline adapters (`local_hash` embeddings, `extractive_local` generation). Live `BAAI/bge-m3` / `bge-reranker` / Gemini / NVIDIA / Ragas LLM-as-a-judge evaluations require API keys or GPU and were **not** run offline.
- One false positive remains on held-out `test` (`test_rental_01` → `rent_security_deposit`), documented transparently rather than tuning on `test`.
- Single-host rate limiting is in-memory; swap to Redis for multi-replica production deployments.
- Automated checks support human review — **not** a substitute for a qualified lawyer.

---

## 10-Day Build Sprint Summary

| Day | Module | Key Output |
| --- | --- | --- |
| 01 | Foundation & Dataset | FastAPI `/health`, Alembic `0001`, JWT auth, private storage, synthetic `dev`/`test` fixtures |
| 02 | PDF Ingestion & Citations | PyMuPDF line/bbox parser, two-column reading order, OCR uncertainty routing, multi-page chunker |
| 03 | Dense RAG Baseline | Cached embeddings, Qdrant UUID5 indexing, structured LLM adapter, `/chat` baseline |
| 04 | Hybrid Search & Reranking | Legal tokenizer, `BM25Plus`, exact RRF (`k=60`), reranker adapter, exception neighbors |
| 05 | Risk Audit & Verification | Indian domain rules, prompt-injection detection, fail-closed verifier, batch risk engine |
| 06 | Jobs & Policy KB | Celery/Redis worker (+ eager fallback), `/status`, `/retry`, versioned policy KB |
| 07 | Frontend Product | Next.js 15 dashboard, PDF.js bbox highlighter, Q&A chat history, EN/HI toggle, signed URLs |
| 08 | Reports & Security | `fpdf2` audit PDF export, rate limiter, security headers, full delete cleanup, Docker & CI |
| 09 | Evaluation | Frozen `dev`/`test` labels, 4-pipeline runner, risk F1, adversarial verifier, `/evaluation` UI |
| 10 | Release (`v1.0.0`) | Full docs, demo script, release notes, final gates & GitHub `v1.0.0` release tag |

---

## Portfolio Highlights (Measured)
- **Built LexGuard AI**, a full-stack legal & policy auditor (FastAPI, Next.js 15, Qdrant, SQLAlchemy/Alembic, Celery/Redis, `fpdf2`) combining `BM25Plus` + dense retrieval, RRF (`k=60`), reranking, and deterministic citation verification with bounding-box PDF.js highlights.
- **Engineered fail-closed grounding & security:** multi-tenant `owner_id` isolation across DB/storage/vectors/reports, admin RBAC on global policy writes, streaming upload size caps (`413`), short-lived HMAC-signed URLs, prompt-injection fencing, sliding-window rate limiting (no blind `X-Forwarded-For` trust), and cascade deletion cleanup — validated by **44 automated tests** (including security & integration suites).
- **Shipped reproducible evaluation harness** across frozen `dev`/`test` splits (`0` doc overlap), measuring `Recall@5 = 1.000`, `Citation Accuracy = 1.000`, `Abstention = 1.000`, `Risk F1 = 0.923` (held-out `test`, `FP=1` disclosed), `5/5` adversarial verifier checks, and `15.25 ms` `p95` retrieval+QA latency on offline adapters.

## License & Author
Created by **Mohd Mehtab Alam** (`https://github.com/justalam0/lexguard-ai`).  
Synthetic fixtures in `data/fixtures/` are CC0-1.0 (zero private data).
