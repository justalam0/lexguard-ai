# Release Notes — LexGuard AI `v1.0.0`

**Release Date:** 2026-12-25  
**Author:** Mohd Mehtab Alam  
**Repository:** https://github.com/justalam0/lexguard-ai

First complete working release of **LexGuard AI** — a citation-grounded legal & policy intelligence MVP built across a 10-day engineering sprint with daily testing, verification, and clean commit history.

---

## Highlights Included in `v1.0.0`
- **Day 01 — Foundation & Dataset:** FastAPI `/health`, SQLAlchemy + Alembic migrations, `scrypt` + HS256 JWT auth, owner-scoped private storage, synthetic `dev`/`test` fixtures with zero overlap, rubric & manifest.
- **Day 02 — PDF Ingestion & Clause Citations:** Safe PDF validation, PyMuPDF line/bbox extractor, multi-column reading order, OCR routing with explicit uncertainty flags, cross-page clause chunker, edge-case fixtures.
- **Day 03 — Dense Retrieval & RAG Baseline:** Normalized cached embeddings (`BAAI/bge-m3` or deterministic offline `local_hash_legal_v1_384`), Qdrant UUID5 idempotent indexing with mismatch guard, structured LLM adapter & `/documents/{id}/chat`.
- **Day 04 — Hybrid Search & Reranking:** Legal tokenizer, `BM25Plus`, exact RRF (`k=60`), reranker adapter, unified hybrid pipeline with exception-neighbor expansion and token budgeting.
- **Day 05 — Risk Auditing & Verification:** Indian domain rule checklists (`rental`, `employment`, `insurance`), prompt-injection detection/fencing, fail-closed citation verifier (IDs, dates, INR/amounts, negations, provisos), full-clause batch risk engine.
- **Day 06 — Async Jobs & Official Policy KB:** Celery/Redis worker lifecycle (+ `TASK_EAGER=true` local fallback), `/status`, `/retry`, `/citations/{id}`, `409` not-ready guards, versioned Indian policy corpus & `/policy-compare`.
- **Day 07 — Next.js Workspace:** Auth/login, document dashboard, drag-and-drop upload, polling status, self-hosted PDF.js viewer with bbox citation highlights, document-scoped Q&A chat history with smooth auto-scroll, short-lived signed PDF URLs with automatic refresh.
- **Day 08 — PDF Reports, Security & CI:** `fpdf2` audit report export + frontend download button, signed report URLs, sliding-window rate limiting, global security headers, full deletion cleanup (PDF + reports + vectors + DB), production secret guard, `docs/threat_model.md`, Dockerfiles, full `compose.yaml`, `.github/workflows/ci.yml`.
- **Day 09 — Evaluation & Benchmarks:** Frozen `dev`/`test` risk & evidence labels, pure metric library, reproducible `evaluation/run.py`, raw predictions & JSON/MD reports, `GET /evaluation/benchmark`, `/evaluation` dashboard page.
- **Day 10 — Release & Documentation:** Complete `README.md`, `docs/architecture.md`, `docs/deploy.md`, `docs/demo.md`, version `1.0.0`, final gate verification, and `v1.0.0` release tag.

## Verified Metrics (`v1.0.0` Offline Benchmark)
- **Test suite:** **44 passed, 0 failed** (unit, integration, security, and hand-calculated metric tests)
- **Frontend production build:** Next.js 15 compiled cleanly across all 6 routes (`/`, `/login`, `/documents/[id]`, `/policy`, `/evaluation`, `/_not-found`)
- **Held-out `test` split (`3` docs, `4` Q&A pairs, `0` doc overlap with `dev`):**
  - `hybrid_rerank_verify`: `Recall@5 = 1.000`, `MRR = 1.000`, `Citation Accuracy = 1.000`, `Unsupported Claim Rate = 0.000`, `Abstention Accuracy = 1.000`, `p95 Latency = 15.25 ms`
  - `direct_llm` (no retrieval): `Recall@5 = N/A`, `Citation Accuracy = N/A`, `Unsupported Claim Rate = 1.000`
- **Risk Audit F1:** `dev = 1.000` (`TP=9, FP=0, FN=0`), held-out `test = 0.923` (`TP=6, FP=1, FN=0`)
- **Adversarial Citation Verifier:** `5/5` attacks blocked/flagged

## Known Limitations
1. Benchmark corpus is intentionally small (6 synthetic PDFs, 1–2 pages each) using offline adapters (`local_hash` embeddings, `extractive_local` generation). Live `bge-m3` / LLM / Ragas LLM-as-a-judge scores require API keys / GPU and were **not** run offline.
2. One real false positive on held-out `test` (`test_rental_01` flagged `rent_security_deposit` due to keyword fallback) — preserved untouched without test-set tuning.
3. **Phase 1 hardening applied:** `flipped_negation` and swapped-number attacks are now rejected directly as `unsupported` by the upgraded citation verifier; global `/policy/sources` writes require `role == "admin"` (Alembic `0007_phase1_user_role`); uploads stream with a hard `413` byte cap; `PrivateStorage` enforces `Path.is_relative_to()`; PDF.js worker is self-hosted locally (`/pdf.worker.min.mjs`).
4. Docker is not installed on the local development machine, so `compose.yaml` was verified by YAML schema parsing; run a full `docker compose up --build` rehearsal on a Docker-enabled host before production use.
5. Automated screening flags are **not legal advice**; human legal review is mandatory for real contracts.
