# LexGuard AI — Threat Model & Security Controls

**Prepared by:** Mohd Mehtab Alam  
**Milestone:** Day 08 — Reports, Security & Deployment Rehearsal  
**Scope:** Bounded demo release covering FastAPI backend, private file storage, Qdrant vector store, PostgreSQL/SQLite database, Celery/Redis worker, and Next.js frontend.

---

## 1. Protected Assets
1. **User credentials & session tokens:** `scrypt` password hashes, HS256 JWTs, short-lived HMAC-signed download tokens.
2. **Uploaded legal documents:** Private PDFs (rental agreements, offer letters, insurance policies) stored outside public web roots.
3. **Derived evidence artifacts:** Extracted lines, bounding boxes, clause chunks, vector embeddings, risk audits, findings, claims, citations, chat messages, and exported PDF audit reports.
4. **Provider credentials:** `SECRET_KEY`, `GEMINI_API_KEY`, `NVIDIA_API_KEY`, `QDRANT_API_KEY`, database and Redis passwords.

## 2. Trust Boundaries
- **Public Browser ↔ Next.js / FastAPI API:** All protected endpoints require Bearer JWT or resource-scoped HMAC-signed URLs (`ttl=300s`).
- **User A ↔ User B (Multi-Tenant Isolation):** Every DB query, storage read/write/delete, vector upsert/search/delete, citation lookup, chat history read, and audit PDF export filters strictly on `owner_id`.
- **Untrusted PDF Content ↔ LLM / Risk Engine:** Uploaded document text is treated strictly as inert data inside `<untrusted_document_evidence>` tags and never as executable instructions.
- **API Process ↔ Infrastructure (DB / Qdrant / Redis):** Internal Docker network only; secrets injected via environment variables.

## 3. Threats, Mitigations & Residual Risks

| Threat | Category | Mitigation Implemented | Residual Risk / Follow-up |
| --- | --- | --- | --- |
| Cross-user document/audit/citation/report/vector access (IDOR) | Spoofing / Tampering / Info Disclosure | Strict `owner_id` filtering on every repository query, Qdrant filter payload (`owner_id` + `document_id`), storage path prefix check (`owners/{owner_id}/...`), and signed-token `rt`/`rid`/`oid` validation. Cross-user requests fail closed (`404` / `401`). | Add automated multi-replica RBAC if org/team sharing is introduced later. |
| Bearer JWT leakage in browser URLs or logs | Info Disclosure | PDF.js viewer and report downloads use short-lived (`300s`) HMAC-signed URLs bound to a single `(resource_type, resource_id, owner_id)`. Responses carry `Cache-Control: private, no-store` and `Referrer-Policy: no-referrer`. | Rotate signing keys periodically in production deployments. |
| Path traversal & malicious filename injection | Tampering | `sanitize_filename()` strips directories, control chars, and non-safe characters, forces `.pdf` suffix, and limits length. `PrivateStorage._safe_resolve()` verifies resolved paths remain inside `STORAGE_LOCAL_ROOT`. | Virus/malware scanning (e.g., ClamAV) recommended before public multi-user launch. |
| Malformed, empty, encrypted, or oversized PDFs (DoS) | Denial of Service | `validate_pdf_bytes()` checks non-empty bytes, size cap (`MAX_UPLOAD_MB`), `%PDF-` signature, PyMuPDF readability, encryption flag, zero-page check, and `MAX_PDF_PAGES`. | Run PDF parsing in sandboxed worker containers with CPU/memory limits. |
| Prompt injection embedded in contracts | Tampering / Integrity | `detect_prompt_injection()` flags instruction-like payloads and records them in `audit.prompt_injection_flags` and exported reports. Delimiter tags are escaped. All claims pass deterministic `citation_verifier` checks independently of model output. | Advanced paraphrased injections may evade regex detection; verifier remains primary safety net. |
| Fabricated legal claims / hallucinated citations | Integrity | Fail-closed citation verifier checks numeric, date, percentage, negation, and proviso/exception alignment against source chunks. Unsupported claims are dropped (`abstained` / `dropped_claims_count`). | Human legal review remains mandatory; disclaimer shown in UI and PDF reports. |
| OCR / provider failure silent fabrication | Integrity / Availability | Scanned or low-confidence pages explicitly set `has_uncertain_ocr=True` and add warning notices to document status and PDF reports. When `OCR_PROVIDER=none`, unreadable pages are flagged instead of inventing text. | Configure Tesseract/cloud OCR with monitoring in production. |
| Brute force & costly API abuse | Denial of Service | Sliding-window rate limiter (`app/rate_limit.py`) enforces per-minute caps on `auth`, `upload`, and `heavy` (audit/chat/report) routes, returning `429` + `Retry-After`. | Replace in-memory limiter with Redis-backed limiter for multi-replica deployments. |
| Incomplete artifact deletion | Privacy | `DELETE /documents/{id}` deletes private PDF file, cached exported report PDFs, Qdrant vectors (filtered by `owner_id` + `document_id`), and cascades DB deletion across lines, chunks, audits, findings, claims, citations, and chat messages. | Add scheduled orphan-sweep job for failed transient vector-store deletes. |
| Default secrets in production | Misconfiguration | `validate_security_config()` refuses to start when `APP_ENV=production` with weak/default `SECRET_KEY` or wildcard `*` CORS origin. Security headers (`nosniff`, `DENY`, `no-referrer`, `Permissions-Policy`) added globally. | Enforce TLS termination and secret manager (Vault / KMS) at ingress. |

## 4. Explicit Fallback & Failure Behavior
- **LLM unavailable / unconfigured (`LLM_PROVIDER=auto` without API keys):** Falls back explicitly to `extractive_local` grounded extraction so claims remain strictly copied from retrieved chunks.
- **OCR unavailable (`OCR_PROVIDER=none` or engine missing):** Marks scanned pages with explicit uncertainty warnings (`has_uncertain_ocr=True`) and refuses to fabricate clause text.
- **Embedding mismatch:** Raises explicit `ModelMismatchError` (`HTTP 409`) instead of silently searching across incompatible vector spaces.
- **Document not ready:** Audit, chat, and policy-compare routes return `HTTP 409` until background ingestion reaches `status="ready"`.
- **Celery/Redis unavailable in local dev:** `TASK_EAGER=true` executes the exact same task pipeline deterministically in-process.
