# LexGuard AI — Day 09 Evaluation & Benchmark Report

**Prepared by:** Mohd Mehtab Alam  
**Generated at:** `2026-12-25T10:08:59.834417+00:00`  
**Config version:** `1.0.0` (`no_test_tuning: True`)  
**Adapters:** embeddings=`local_hash`, reranker=`local`, llm=`extractive_local`, ocr=`none`  

> **NO FALSE NUMBERS NOTICE:** Every metric below was measured by running `python evaluation/run.py` against frozen synthetic fixtures. Ragas LLM-as-a-judge scores were **not run** in this offline run (no external LLM API key configured) and are reported as `N/A`. A small synthetic MVP benchmark is **not** a guarantee of real-world legal accuracy.

## 1. Frozen Dataset Summary

| Split | Documents | Total Questions | Answerable | Unanswerable | Evidence Annotations | Risk Rule Labels |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `dev` | 3 | 4 | 3 | 1 | 3 | 9 |
| `test` (held-out) | 3 | 4 | 3 | 1 | 3 | 6 |

- **Document overlap between `dev` and `test`:** `0` (must be `0`)
- **Hashes (first 16 hex):** manifest=`93f1d380cf97f897`, dev_qs=`ed8b7f1fb633f5ce`, test_qs=`0d306e50181fbb1e`, evidence=`1897aea729c3b34c`, risk=`d38eaeb15c69da71`

## 2.1 Pipeline Comparison — Development Split (`dev`)

| Architecture | Recall@5 | MRR | Citation Accuracy | Unsupported Claim Rate | Abstention Accuracy | Faithfulness (Lexical Proxy) | Median Latency | p95 Latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `direct_llm` | N/A | N/A | N/A | 1.000 | 1.000 | N/A | 0.0 ms | 0.0 ms |
| `dense_rag` | 1.000 | 1.000 | 1.000 | 0.000 | 1.000 | 1.000 | 13.69 ms | 21.99 ms |
| `hybrid_rag` | 1.000 | 1.000 | 1.000 | 0.000 | 1.000 | 1.000 | 13.2 ms | 15.34 ms |
| `hybrid_rerank_verify` | 1.000 | 1.000 | 1.000 | 0.000 | 1.000 | 1.000 | 16.35 ms | 20.54 ms |

## 2.2 Pipeline Comparison — Held-Out Test Split (`test`)

| Architecture | Recall@5 | MRR | Citation Accuracy | Unsupported Claim Rate | Abstention Accuracy | Faithfulness (Lexical Proxy) | Median Latency | p95 Latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `direct_llm` | N/A | N/A | N/A | 1.000 | 1.000 | N/A | 0.0 ms | 0.0 ms |
| `dense_rag` | 1.000 | 1.000 | 1.000 | 0.000 | 1.000 | 1.000 | 11.71 ms | 13.47 ms |
| `hybrid_rag` | 1.000 | 1.000 | 1.000 | 0.000 | 1.000 | 1.000 | 12.69 ms | 13.93 ms |
| `hybrid_rerank_verify` | 1.000 | 1.000 | 1.000 | 0.000 | 1.000 | 1.000 | 13.88 ms | 15.25 ms |

## 3. Full-Clause Risk Audit F1

| Split | Docs | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `dev` | 3 | 9 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| `test` | 3 | 6 | 1 | 0 | 0.857 | 1.000 | 0.923 |

### Risk Audit Error Breakdown

- **FP (`test`):** `test_rental_01` flagged `rent_security_deposit` (not in expected risk labels — inspect rule precision).

## 4. Adversarial Citation Verifier & OCR Edge Check

- **Adversarial verifier catch rate:** `5/5` (`1.000`)
  - `fabricated_evidence_id` → `unsupported` (caught=`True`): Fabricated or out-of-scope evidence_ids rejected: ['chunk_fake_99'].
  - `altered_amount` → `unsupported` (caught=`True`): Numeric mismatch: values ['250000'] absent from cited evidence.
  - `altered_date_or_duration` → `unsupported` (caught=`True`): Numeric mismatch: values ['15'] absent from cited evidence.
  - `dropped_exception_proviso` → `unsupported` (caught=`True`): Negation conflict: claim introduces ['cannot'] absent from cited evidence.
  - `flipped_negation` → `partially_supported` (caught=`True`): Verified against ['chunk_adv_01'] (overlap=1.00). Source contains a modifying exception/proviso — review full clause.
- **OCR edge fixture (`edge_scanned_rental.pdf`):** `has_uncertain_ocr=True` (warnings: 1)

## 5. Manual Subset Review & Honest Limitations

- **Manual check performed:** All 6 synthetic fixture docs and 8 Q&A pairs (`4 dev` + `4 test`) map 1:1 to exact ground-truth lines in `evaluation/datasets/evidence_annotations.jsonl` and `risk_annotations.jsonl`.
- **Corpus size:** Only 6 short synthetic PDFs (1–2 pages each). High scores on a small clean synthetic benchmark will **not** automatically generalize to messy 30-page scanned Indian legal PDFs.
- **Offline adapters:** `local_hash` embeddings and `extractive_local` generation were used so the benchmark is deterministic without paid API keys. Live `BAAI/bge-m3` / `bge-reranker` + Gemini/NVIDIA LLM + Ragas judge scores remain a follow-up experiment once API keys / GPU are configured.
- **Direct LLM row:** Models answering *without* document retrieval cannot produce document citations (`Recall@5 = N/A`, `Citation Accuracy = N/A`) and are scored honestly as abstaining/unsupported on document-specific facts rather than fabricating clauses.
- **Lexical faithfulness proxy:** Measures token overlap between claim and cited evidence; it does not replace semantic entailment judging.

## 6. Reproducibility

```bash
python evaluation/run.py
```

- Raw per-query predictions: `evaluation/baselines/day9_raw_predictions.jsonl`
- Aggregated JSON: `evaluation/baselines/day9_benchmark.json`
