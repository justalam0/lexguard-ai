# LexGuard AI — Phase 2 Live Gemini LLM Evaluation

**Prepared by:** Mohd Mehtab Alam  
**Generated at:** `2026-12-27T18:24:42.400327+00:00`  
**Live LLM Model:** `gemini-3.5-flash-lite` (via `x-goog-api-key` header)  
**Embeddings / Reranker:** `local_hash_legal_v1_384` / `local_lexical_cross_v1`  

> **NO FALSE NUMBERS / HONEST CAVEATS:** Scores below were produced by actually calling the live Gemini API on the frozen `dev` + held-out `test` synthetic fixtures. Because both generation and judging used the same model family (`single-family judge`) on a small 6-PDF synthetic corpus, treat these scores as an initial live-LLM sanity check — not a final production guarantee.

## 1. Aggregate Live Results (`hybrid_rerank_verify` + Gemini)

| Split | Queries | Faithfulness (Judge) | Answer Relevancy (Judge) | Context Recall (Judge) | Citation Acc. | Unsupported Rate | Abstention Acc. | Verifier Drops | Remote Fallbacks | Median Latency | p95 Latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `dev` | 4 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 | 1.000 | 0 | 0 | 1160.8 ms | 1448.41 ms |
| `test` | 4 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 | 1.000 | 0 | 0 | 1136.8 ms | 1309.09 ms |
| `all` | 8 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 | 1.000 | 0 | 0 | 1136.8 ms | 1436.21 ms |

## 2. Per-Query Live Outputs & Judge Notes

| Split | ID | Answerable | Status | Faith. | Rel. | CtxRec | Latency | Fallback? | Judge Note |
| --- | --- | :---: | --- | ---: | ---: | ---: | ---: | :---: | --- |
| `dev` | `dev_q1` | `True` | `supported` | 1.000 | 1.000 | 1.000 | 1488.4 ms | `False` | The answer accurately provides the security deposit amount and refund timeline based entirely on the provided context. |
| `dev` | `dev_q2` | `False` | `abstained` | 1.000 | 1.000 | 1.000 | 1027.4 ms | `False` | The system correctly abstained because the context does not contain any information about pets. |
| `dev` | `dev_q3` | `True` | `supported` | 1.000 | 1.000 | 1.000 | 1099.8 ms | `False` | The answer accurately and completely addresses the question using only the provided context. |
| `dev` | `dev_q4` | `True` | `supported` | 1.000 | 1.000 | 1.000 | 1221.8 ms | `False` | The answer directly and accurately states the room rent cap provided in the context. |
| `test` | `test_q1` | `True` | `supported` | 1.000 | 1.000 | 1.000 | 1113.4 ms | `False` | The answer directly and accurately states the lock-in period based on the provided context. |
| `test` | `test_q2` | `False` | `abstained` | 1.000 | 1.000 | 1.000 | 1135.7 ms | `False` | The answer correctly abstains because the context lacks information about commercial use. |
| `test` | `test_q3` | `True` | `supported` | 1.000 | 1.000 | 1.000 | 1137.9 ms | `False` | The answer directly and accurately reflects the provided context stating that personal open-source projects remain employee property. |
| `test` | `test_q4` | `True` | `supported` | 1.000 | 1.000 | 1.000 | 1339.3 ms | `False` | The answer directly and accurately states the 15% co-payment percentage found in the context. |

## 3. Reproducibility

```bash
python evaluation/llm_eval.py
```

- Raw JSONL: `evaluation/baselines/phase2_gemini_raw.jsonl`
- Summary JSON: `evaluation/baselines/phase2_gemini_eval.json`
