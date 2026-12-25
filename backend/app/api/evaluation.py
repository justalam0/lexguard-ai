"""Read-only endpoint exposing the frozen Day 09 benchmark report JSON."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/evaluation", tags=["evaluation"])

_BENCHMARK_PATH = Path(__file__).resolve().parents[3] / "evaluation" / "baselines" / "day9_benchmark.json"


@router.get("/benchmark")
def get_benchmark():
    if not _BENCHMARK_PATH.is_file():
        raise HTTPException(
            status_code=404,
            detail="Benchmark results not found. Run `python evaluation/run.py` first.",
        )
    return json.loads(_BENCHMARK_PATH.read_text(encoding="utf-8"))
