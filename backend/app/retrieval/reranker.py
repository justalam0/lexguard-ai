"""Cross-encoder reranker adapter with BGE support and fast legal-aware fallback."""

from __future__ import annotations

import math
from typing import Any

from app.config import get_settings
from app.retrieval.tokenizer import extract_numbers_and_currencies, tokenize_legal


class RerankerService:
    """Reranks top fused candidates (e.g. top-15 -> top-5)."""

    def __init__(self, provider: str | None = None, model_name: str | None = None) -> None:
        settings = get_settings()
        self.provider = (provider or settings.reranker_provider).lower()
        self.requested_model = model_name or settings.reranker_model
        self._cross_encoder: Any = None
        self._active_model_id: str | None = None

    def _ensure_loaded(self) -> None:
        if self._active_model_id is not None:
            return
        if self.provider == "bge":
            try:
                from sentence_transformers import CrossEncoder  # type: ignore

                self._cross_encoder = CrossEncoder(self.requested_model)
                self._active_model_id = self.requested_model
                return
            except Exception:
                pass
        self._active_model_id = "local_lexical_cross_v1"

    @property
    def model_id(self) -> str:
        self._ensure_loaded()
        return self._active_model_id or "local_lexical_cross_v1"

    def _fallback_score(self, query: str, text: str, base_score: float) -> float:
        q_toks = tokenize_legal(query, remove_stopwords=True)
        d_toks = tokenize_legal(text, remove_stopwords=True)
        if not q_toks or not d_toks:
            return round(base_score * 0.1, 6)

        q_set, d_set = set(q_toks), set(d_toks)
        coverage = len(q_set & d_set) / max(1, len(q_set))

        q_bi = {(q_toks[i], q_toks[i + 1]) for i in range(len(q_toks) - 1)}
        d_bi = {(d_toks[i], d_toks[i + 1]) for i in range(len(d_toks) - 1)}
        bi_bonus = (len(q_bi & d_bi) / max(1, len(q_bi))) if q_bi else 0.0

        q_nums = extract_numbers_and_currencies(query)
        d_nums = extract_numbers_and_currencies(text)
        num_bonus = 0.25 if (q_nums and (q_nums & d_nums)) else 0.0

        low = text.lower()
        q_clean = " ".join(query.lower().split())
        phrase_bonus = 0.20 if len(q_clean) >= 6 and q_clean in low else 0.0
        exc_bonus = 0.06 if any(w in low for w in ("provided that", "except", "however", "notwithstanding", "subject to")) else 0.0

        raw = 0.55 * coverage + 0.20 * bi_bonus + num_bonus + phrase_bonus + exc_bonus + 0.35 * base_score
        return round(1.0 / (1.0 + math.exp(-3.0 * (raw - 0.35))), 6)

    def rerank(self, query: str, candidates: list[dict[str, Any]], *, top_k: int = 5) -> list[dict[str, Any]]:
        self._ensure_loaded()
        if not candidates:
            return []

        rescored: list[dict[str, Any]] = []
        if self._cross_encoder is not None:
            pairs = [(query, c.get("raw_text", "")) for c in candidates]
            preds = self._cross_encoder.predict(pairs)
            for cand, sc in zip(candidates, preds, strict=True):
                item = dict(cand)
                item["rerank_score"] = round(float(sc), 6)
                item["reranker_model"] = self.model_id
                rescored.append(item)
        else:
            for cand in candidates:
                item = dict(cand)
                item["rerank_score"] = self._fallback_score(
                    query,
                    cand.get("raw_text", ""),
                    float(cand.get("rrf_score", cand.get("score", 0.0))),
                )
                item["reranker_model"] = self.model_id
                rescored.append(item)

        rescored.sort(key=lambda x: (-x["rerank_score"], x["chunk_id"]))
        return rescored[:top_k]


_DEFAULT_RERANKER: RerankerService | None = None


def get_reranker_service() -> RerankerService:
    global _DEFAULT_RERANKER
    if _DEFAULT_RERANKER is None:
        _DEFAULT_RERANKER = RerankerService()
    return _DEFAULT_RERANKER


def set_reranker_service(service: RerankerService | None) -> None:
    global _DEFAULT_RERANKER
    _DEFAULT_RERANKER = service
