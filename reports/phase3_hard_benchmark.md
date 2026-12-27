# LexGuard AI — Phase 3 Hard Multi-Page Benchmark Report

**Prepared by:** Mohd Mehtab Alam  
**Generated at:** `2026-12-27T18:29:07.255587+00:00`  
**Corpus:** `30` synthetic 8-page PDFs (`15` dev / `15` held-out test, **`0` overlap**)  
**Average chunks per PDF:** `24.5` (total `734` chunks across 240 pages!)  
**Embeddings / Reranker:** `local_hash_legal_v1_384` / `local_lexical_cross_v1`  

> **Why this benchmark matters:** Unlike the 6 short Day-09 starter PDFs (where `top_k=5` returned every chunk and saturated `Recall@5`), every Phase-3 document spans **8 pages (~25–30 clauses)** with **near-duplicate keyword traps** (parking/utility/security deposits, probation/exit/address notices, ambulance/AYUSH/room-rent limits) and **cross-page exceptions**.

## 1. Retrieval Ablation — Held-Out `test` Split (Answerable Queries)

| Mode | Queries | Recall@1 | Recall@3 | Recall@5 | MRR | NDCG@5 | Median | p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `bm25` | 15 | 0.867 | 1.000 | 1.000 | 0.933 | 0.951 | 2.55 ms | 3.41 ms |
| `dense` | 15 | 0.733 | 0.933 | 0.933 | 0.811 | 0.842 | 15.59 ms | 18.07 ms |
| `hybrid` | 15 | 0.800 | 1.000 | 1.000 | 0.900 | 0.926 | 16.66 ms | 19.77 ms |
| `hybrid_rerank` | 15 | 0.733 | 1.000 | 1.000 | 0.867 | 0.902 | 18.71 ms | 19.93 ms |

## 2. Retrieval Ablation — `dev` Split (Answerable Queries)

| Mode | Queries | Recall@1 | Recall@3 | Recall@5 | MRR | NDCG@5 | Median | p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `bm25` | 15 | 0.867 | 1.000 | 1.000 | 0.933 | 0.951 | 1.94 ms | 2.93 ms |
| `dense` | 15 | 0.667 | 0.867 | 1.000 | 0.800 | 0.850 | 16.02 ms | 17.6 ms |
| `hybrid` | 15 | 0.800 | 1.000 | 1.000 | 0.900 | 0.926 | 16.78 ms | 18.01 ms |
| `hybrid_rerank` | 15 | 0.733 | 1.000 | 1.000 | 0.867 | 0.902 | 18.31 ms | 19.74 ms |

## 3. Full-Clause Risk Audit F1 (30 Multi-Page Docs)

| Split / Category | Docs | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `dev` | 15 | 24 | 9 | 0 | 0.727 | 1.000 | 0.842 |
| `test` | 15 | 24 | 9 | 0 | 0.727 | 1.000 | 0.842 |
| `test_rental` | 5 | 8 | 5 | 0 | 0.615 | 1.000 | 0.762 |
| `test_employment` | 5 | 8 | 1 | 0 | 0.889 | 1.000 | 0.941 |
| `test_insurance` | 5 | 8 | 3 | 0 | 0.727 | 1.000 | 0.842 |

### Top Risk Audit Errors (Held-Out `test`)

- **FP:** `hard_test_emp_04` → `emp_training_bond`
- **FP:** `hard_test_ins_01` → `ins_room_rent_capping`
- **FP:** `hard_test_ins_03` → `ins_room_rent_capping`
- **FP:** `hard_test_ins_05` → `ins_room_rent_capping`
- **FP:** `hard_test_rental_01` → `rent_lock_in`
- **FP:** `hard_test_rental_01` → `rent_security_deposit`
- **FP:** `hard_test_rental_03` → `rent_security_deposit`
- **FP:** `hard_test_rental_05` → `rent_lock_in`
- **FP:** `hard_test_rental_05` → `rent_security_deposit`

## 4. Stratified Live Gemini Check (`gemini-3.5-flash-lite` on Held-Out `test`, `12` Tricky Queries)

| Answerable Correct | Hard Unanswerable Abstained | Verifier Dropped Claims | Remote Fallbacks | Median Latency | p95 Latency |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 6/6 | 6/6 | 0 | 0 | 2711.45 ms | 4798.79 ms |

| Query ID | Kind | Answerable | Status | Fallback | Latency |
| --- | --- | :---: | --- | :---: | ---: |
| `hard_test_rental_01_q1` | `paraphrase_trap` | `True` | `supported` | `False` | 1457.5 ms |
| `hard_test_rental_02_q1` | `cross_page_exception` | `True` | `partially_supported` | `False` | 5068.9 ms |
| `hard_test_rental_01_q2` | `hard_unanswerable` | `False` | `abstained` | `False` | 1290.1 ms |
| `hard_test_rental_02_q2` | `hard_unanswerable` | `False` | `abstained` | `False` | 4565.6 ms |
| `hard_test_emp_01_q1` | `paraphrase_trap` | `True` | `supported` | `False` | 3563.2 ms |
| `hard_test_emp_02_q1` | `paraphrase_trap` | `True` | `supported` | `False` | 1195.9 ms |
| `hard_test_emp_01_q2` | `hard_unanswerable` | `False` | `abstained` | `False` | 751.6 ms |
| `hard_test_emp_02_q2` | `hard_unanswerable` | `False` | `abstained` | `False` | 4130.9 ms |
| `hard_test_ins_01_q1` | `paraphrase_trap` | `True` | `supported` | `False` | 1465.9 ms |
| `hard_test_ins_02_q1` | `paraphrase_trap` | `True` | `supported` | `False` | 4120.0 ms |
| `hard_test_ins_01_q2` | `hard_unanswerable` | `False` | `abstained` | `False` | 1859.7 ms |
| `hard_test_ins_02_q2` | `hard_unanswerable` | `False` | `abstained` | `False` | 4577.8 ms |

## 5. Honest Limitations

- Documents are synthetic (zero private data); real-world noisy 30-page scanned Indian stamp-paper PDFs will still score lower without strong OCR + `BAAI/bge-m3`.
- No tuning was performed on the held-out `test` split — all FPs/FNs are reported verbatim above.
- Live Gemini check ran on a 12-query stratified held-out subset to stay well inside free-tier rate limits.

## 6. Reproducibility

```bash
python scripts/generate_hard_benchmark.py
python evaluation/hard_eval.py
```
