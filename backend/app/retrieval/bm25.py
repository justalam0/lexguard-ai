"""Per-document BM25 sparse retrieval using legal-aware tokenization."""

from __future__ import annotations

from typing import Any

from rank_bm25 import BM25Plus

from app.retrieval.tokenizer import tokenize_legal


def bm25_search(query: str, chunks: list[Any], *, top_k: int = 20) -> list[dict[str, Any]]:
    """Score normalized document chunks via BM25Plus (strictly positive IDF on small docs),
    preserving exact clause numbers, currency amounts, and legal terms.
    """
    if not query or not chunks:
        return []

    query_tokens = tokenize_legal(query, remove_stopwords=True)
    if not query_tokens:
        return []

    corpus_tokens: list[list[str]] = []
    chunk_ids: list[str] = []
    for ch in chunks:
        text = ch.search_text if hasattr(ch, "search_text") else ch.get("search_text", ch.get("raw_text", ""))
        cid = ch.chunk_id if hasattr(ch, "chunk_id") else ch["chunk_id"]
        corpus_tokens.append(tokenize_legal(text, remove_stopwords=True))
        chunk_ids.append(str(cid))

    if not any(corpus_tokens):
        return []

    # Require at least one matching token in a chunk before returning it as a BM25 hit.
    q_set = set(query_tokens)
    bm25 = BM25Plus(corpus_tokens)
    scores = bm25.get_scores(query_tokens)

    ranked = sorted(
        (
            {"chunk_id": chunk_ids[i], "score": round(float(scores[i]), 6), "source": "bm25"}
            for i in range(len(chunk_ids))
            if (q_set & set(corpus_tokens[i])) and float(scores[i]) > 0.0
        ),
        key=lambda item: (-item["score"], item["chunk_id"]),
    )
    return ranked[:top_k]
