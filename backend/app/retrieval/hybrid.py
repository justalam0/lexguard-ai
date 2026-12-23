"""Reciprocal Rank Fusion (RRF) with k=60, deduplication, and deterministic tie-breaking."""

from __future__ import annotations

from typing import Any


def reciprocal_rank_fusion(
    rankings: list[list[dict[str, Any]]],
    *,
    k: int = 60,
    top_n: int = 15,
) -> list[dict[str, Any]]:
    """Fuse ranked candidate lists via RRF: score(d) = sum(1 / (k + rank_i)).

    Ranks are 1-indexed. Duplicate chunk_ids within a single ranking list are counted
    once at their earliest (highest) rank. Ties break deterministically by best_rank then chunk_id.
    """
    if k <= 0:
        raise ValueError("RRF constant k must be positive.")

    scores: dict[str, float] = {}
    sources: dict[str, set[str]] = {}
    best_rank: dict[str, int] = {}

    for ranking in rankings:
        seen: set[str] = set()
        rank = 0
        for hit in ranking:
            cid = str(hit["chunk_id"])
            if cid in seen:
                continue
            seen.add(cid)
            rank += 1
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)
            sources.setdefault(cid, set()).add(str(hit.get("source", "unknown")))
            best_rank[cid] = min(best_rank.get(cid, rank), rank)

    fused = sorted(
        (
            {
                "chunk_id": cid,
                "score": round(score, 8),
                "rrf_score": round(score, 8),
                "sources": sorted(sources[cid]),
                "best_rank": best_rank[cid],
            }
            for cid, score in scores.items()
        ),
        key=lambda item: (-item["score"], item["best_rank"], item["chunk_id"]),
    )
    return fused[:top_n]
