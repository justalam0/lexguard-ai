"""Day 09 evaluation tests: hand-calculated metrics, zero split leakage, and benchmark API."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from evaluation.metrics import (  # noqa: E402
    mrr,
    percentile,
    recall_at_k,
    risk_precision_recall_f1,
    safe_rate,
    token_overlap_faithfulness,
)


def test_metrics_match_hand_calculated_values():
    ranks = [1, 2, 6, None]
    assert recall_at_k(ranks, k=5) == 0.5
    assert recall_at_k(ranks, k=10) == 0.75
    # MRR = (1 + 0.5 + 1/6 + 0) / 4 = 1.666666... / 4 = 0.4167
    assert mrr(ranks) == 0.4167
    assert percentile([10.0, 20.0, 30.0, 40.0], 50) == 25.0
    assert percentile([10.0, 20.0, 30.0, 40.0], 95) == 38.5
    assert safe_rate(0, 0) is None
    assert safe_rate(3, 4) == 0.75

    # Risk P/R/F1: TP=2, FP=1, FN=1 -> P=2/3, R=2/3, F1=2/3
    rf = risk_precision_recall_f1(
        predicted={("d1", "r1"), ("d1", "r2"), ("d2", "r_extra")},
        expected={("d1", "r1"), ("d1", "r2"), ("d2", "r_missed")},
    )
    assert rf["tp"] == 2 and rf["fp"] == 1 and rf["fn"] == 1
    assert rf["precision"] == 0.6667
    assert rf["recall"] == 0.6667
    assert rf["f1"] == 0.6667

    assert token_overlap_faithfulness("deposit INR 180000 30 days", "Security deposit INR 180000 refundable within 30 days") == 1.0
    assert token_overlap_faithfulness("pets allowed", "Security deposit refundable in 30 days") == 0.0


def test_benchmark_outputs_split_isolation_and_endpoint():
    bench_path = REPO_ROOT / "evaluation" / "baselines" / "day9_benchmark.json"
    raw_path = REPO_ROOT / "evaluation" / "baselines" / "day9_raw_predictions.jsonl"
    md_path = REPO_ROOT / "reports" / "benchmark.md"

    assert bench_path.is_file(), "Run python evaluation/run.py first"
    assert raw_path.is_file()
    assert md_path.is_file()

    bench = json.loads(bench_path.read_text(encoding="utf-8"))
    assert bench["dataset"]["split_overlap_count"] == 0
    assert bench["config"]["no_test_tuning"] is True
    assert bench["author"] == "Mohd Mehtab Alam"

    # Raw prediction row count must equal sum of queries across splits and pipelines.
    raw_rows = [json.loads(line) for line in raw_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    expected_rows = sum(
        m["queries"]
        for split in ("dev", "test")
        for m in bench["pipelines"][split].values()
    )
    assert len(raw_rows) == expected_rows

    # Direct LLM must report N/A (None) for retrieval-only metrics.
    assert bench["pipelines"]["test"]["direct_llm"]["recall_at_5"] is None
    assert bench["pipelines"]["test"]["direct_llm"]["citation_accuracy"] is None

    # API endpoint serves the real benchmark JSON cleanly.
    from app.main import create_app

    with TestClient(create_app()) as tc:
        resp = tc.get("/evaluation/benchmark")
        assert resp.status_code == 200
        assert resp.json()["dataset"]["split_overlap_count"] == 0
