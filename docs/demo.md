# LexGuard AI — 2–3 Minute Demo Script

**Prepared by:** Mohd Mehtab Alam  
**Release:** `v1.0.0`

Use **strictly synthetic fixtures** from `data/fixtures/` (zero private data).

---

## Pre-Demo Setup (30 seconds)
1. Backend running on `http://localhost:8000` (`alembic upgrade head && uvicorn app.main:app --port 8000`).
2. Frontend running on `http://localhost:3000` (`cd frontend && npm run dev`).
3. Verify `GET http://localhost:8000/health` returns `"status": "ok"`, `"version": "1.0.0"`.

## Demo Walkthrough

### Step 1 — Auth & Private Workspace (20s)
- Open `http://localhost:3000/login` → register or sign in.
- Point out private owner-scoped dashboard (users never see each other's PDFs, vectors, chats, or reports).

### Step 2 — Upload Rental Agreement & Risk Audit (45s)
- Upload [`data/fixtures/dev_rental_bengaluru.pdf`](../data/fixtures/dev_rental_bengaluru.pdf) (`Category: Rental`, `Jurisdiction: Karnataka`).
- Show status reaching `READY (100%)`.
- Click **Risk Audit** tab → show **100% clause coverage**, **3 risk flags** (`rent_lock_in`, `rent_security_deposit`, `rent_escalation`), and the non-legal-advice review disclaimer.
- Click a citation chip (`P1:L...`) → show **PDF.js bounding-box highlight** jumping directly to the exact clause line on the PDF.

### Step 3 — Grounded Q&A, Abstention & Hindi Toggle (45s)
- Switch to **Grounded Q&A** tab and ask:
  1. `What is the security deposit and refund timeline?` → returns `SUPPORTED` with `INR 1,80,000`, `30 days`, and clickable `P1:L5-8`.
  2. `Does the agreement allow pets?` → returns **`ABSTAINED`** (never hallucinates absent clauses).
- Toggle language to **हिंदी (Hindi)** → confirm numbers (`1,80,000`, `30`, `10%`, `6`) and verbatim English quotes remain preserved.

### Step 4 — Export Verified PDF Audit Report (20s)
- Click **Export PDF Report** → opens downloaded PDF via short-lived signed URL (`300s`).
- Show SHA-256 checksum, clause coverage, original quotes, `P1:L...` citations, warning box, and legal review notice.

### Step 5 — Multi-Page Exception & OCR Uncertainty (25s)
- Optional quick highlight:
  - [`data/fixtures/edge_multipage_clause.pdf`](../data/fixtures/edge_multipage_clause.pdf) → ask `Is there an exception to the lock-in period?` (links page 1 lock-in to page 2 job-transfer proviso).
  - [`data/fixtures/edge_scanned_rental.pdf`](../data/fixtures/edge_scanned_rental.pdf) → shows explicit `has_uncertain_ocr` warning instead of fabricating text.

### Step 6 — Policy KB & Real Benchmark Results (25s)
- Open **Policy Sources** (`/policy`) → show versioned Indian policy corpus with provenance checksums & validity tags.
- Open **Evaluation** (`/evaluation`) → show real Day 09 benchmark results (`dev` vs held-out `test`, `direct_llm` vs `dense_rag` vs `hybrid_rag` vs `hybrid_rerank_verify`, honest `FP=1` on `test`, `5/5` adversarial verifier checks, and offline-adapter limitations).
