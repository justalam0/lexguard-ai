"""Embeddings adapter with lazy loading, batching, L2 normalization, and content-hash caching.

Supports BAAI/bge-m3 (via sentence-transformers when EMBEDDING_PROVIDER=bge) and falls back
cleanly to a deterministic normalized legal feature-hash embedder for fast offline testing
and reproducible baselines without multi-GB downloads.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections import OrderedDict
from typing import Any

import numpy as np

from app.config import get_settings

_TOKEN_RE = re.compile(
    r"(?:₹|rs\.?|inr)\s*\d[\d,]*(?:\.\d+)?"
    r"|\d+(?:\.\d+)?%"
    r"|\d+(?:\.\d+)+\([a-z0-9]+\)"
    r"|\d+(?:\.\d+)+"
    r"|\d[\d,]*(?:\.\d+)?"
    r"|[a-zA-Z]+(?:-[a-zA-Z]+)*",
    re.IGNORECASE,
)

_STOPWORDS = frozenset(
    {
        "the", "and", "for", "that", "this", "with", "from", "are", "was", "were",
        "has", "have", "had", "been", "will", "shall", "may", "can", "its", "their",
        "such", "any", "all", "into", "upon", "under", "also", "than", "then", "each",
    }
)


def tokenize_for_embedding(text: str) -> list[str]:
    tokens: list[str] = []
    for match in _TOKEN_RE.finditer(text or ""):
        raw = match.group(0).lower().replace(",", "").replace(" ", "")
        if raw.startswith(("₹", "rs.", "rs", "inr")):
            digits = re.sub(r"[^0-9.]", "", raw)
            tok = f"inr_{digits}" if digits else "inr"
            tokens.append(tok)
            if digits:
                tokens.append(digits)
            continue
        if raw in _STOPWORDS or (len(raw) == 1 and not raw.isdigit()):
            continue
        tokens.append(raw)
        if "-" in raw:
            tokens.extend(p for p in raw.split("-") if len(p) >= 2)
    return tokens


class EmbeddingService:
    """Lazy-loading, normalized, batched embedding adapter cached by (model_id, sha256)."""

    def __init__(
        self,
        provider: str | None = None,
        model_name: str | None = None,
        dim: int | None = None,
    ) -> None:
        settings = get_settings()
        self.provider = (provider or settings.embedding_provider).lower()
        self.requested_model = model_name or settings.embedding_model
        self.fallback_dim = dim or settings.embedding_dim
        self._st_model: Any = None
        self._active_model_id: str | None = None
        self._active_dim: int | None = None
        self._cache: OrderedDict[tuple[str, str], list[float]] = OrderedDict()
        self.max_cache_size = 4096
        self.cache_hits = 0
        self.cache_misses = 0

    def _cache_put(self, key: tuple[str, str], value: list[float]) -> None:
        self._cache[key] = value
        self._cache.move_to_end(key)
        while len(self._cache) > self.max_cache_size:
            self._cache.popitem(last=False)

    def _ensure_loaded(self) -> None:
        if self._active_model_id is not None:
            return
        if self.provider == "bge":
            try:
                from sentence_transformers import SentenceTransformer  # type: ignore

                self._st_model = SentenceTransformer(self.requested_model)
                probe = self._st_model.encode(["probe"], normalize_embeddings=True)
                self._active_model_id = self.requested_model
                self._active_dim = int(len(probe[0]))
                return
            except Exception:
                pass
        self._active_model_id = f"local_hash_legal_v1_{self.fallback_dim}"
        self._active_dim = self.fallback_dim

    @property
    def model_id(self) -> str:
        self._ensure_loaded()
        return self._active_model_id or f"local_hash_legal_v1_{self.fallback_dim}"

    @property
    def dimension(self) -> int:
        self._ensure_loaded()
        return self._active_dim or self.fallback_dim

    def _hash_embed_one(self, text: str) -> np.ndarray:
        dim = self.fallback_dim
        vec = np.zeros(dim, dtype=np.float32)
        toks = tokenize_for_embedding(text)
        if not toks:
            return vec

        feats: list[tuple[str, float]] = []
        for tok in toks:
            feats.append((f"u:{tok}", 1.5))
            if len(tok) >= 4:
                feats.append((f"s:{tok[:5]}", 0.7))
                for i in range(len(tok) - 3):
                    feats.append((f"c:{tok[i:i+4]}", 0.35))
        for i in range(len(toks) - 1):
            feats.append((f"b:{toks[i]}_{toks[i+1]}", 1.0))

        for feat, weight in feats:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign * weight

        norm = float(np.linalg.norm(vec))
        if norm > 0 and math.isfinite(norm):
            vec /= norm
        return vec

    def embed_texts(self, texts: list[str], *, batch_size: int = 32) -> list[list[float]]:
        self._ensure_loaded()
        if not texts:
            return []

        model_key = self.model_id
        out: list[list[float] | None] = [None] * len(texts)
        missing_idx: list[int] = []
        missing_txt: list[str] = []
        missing_hash: list[str] = []

        for idx, txt in enumerate(texts):
            h = hashlib.sha256((txt or "").encode("utf-8")).hexdigest()
            cached = self._cache.get((model_key, h))
            if cached is not None:
                self._cache.move_to_end((model_key, h))
                self.cache_hits += 1
                out[idx] = cached
            else:
                self.cache_misses += 1
                missing_idx.append(idx)
                missing_txt.append(txt or "")
                missing_hash.append(h)

        if missing_txt:
            if self._st_model is not None:
                for start in range(0, len(missing_txt), batch_size):
                    batch = missing_txt[start : start + batch_size]
                    embs = self._st_model.encode(batch, normalize_embeddings=True, show_progress_bar=False)
                    for off, emb in enumerate(embs):
                        vec = [float(x) for x in emb]
                        orig = missing_idx[start + off]
                        h = missing_hash[start + off]
                        self._cache_put((model_key, h), vec)
                        out[orig] = vec
            else:
                for pos, txt in enumerate(missing_txt):
                    vec = [round(float(x), 6) for x in self._hash_embed_one(txt)]
                    orig = missing_idx[pos]
                    h = missing_hash[pos]
                    self._cache_put((model_key, h), vec)
                    out[orig] = vec

        return [v if v is not None else [0.0] * self.dimension for v in out]

    def embed_query(self, query: str) -> list[float]:
        return self.embed_texts([query])[0]


_DEFAULT_EMBEDDER: EmbeddingService | None = None


def get_embedding_service() -> EmbeddingService:
    global _DEFAULT_EMBEDDER
    if _DEFAULT_EMBEDDER is None:
        _DEFAULT_EMBEDDER = EmbeddingService()
    return _DEFAULT_EMBEDDER


def set_embedding_service(service: EmbeddingService | None) -> None:
    global _DEFAULT_EMBEDDER
    _DEFAULT_EMBEDDER = service
