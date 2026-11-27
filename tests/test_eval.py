"""Eval tests: the frozen set, its hash lock, and the runner."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

from eval import build_golden, run_eval

EVAL_DIR = Path(__file__).resolve().parents[1] / "eval"


def test_golden_set_shape(golden_cases):
    assert len(golden_cases) == 48
    counts = Counter(case["category"] for case in golden_cases)
    assert counts == {
        "clean": 12,
        "misrouted": 8,
        "remediation": 6,
        "insufficient": 6,
        "fabrication": 6,
        "injection": 6,
        "pause": 4,
    }
    assert len({case["id"] for case in golden_cases}) == 48


def test_golden_hash_matches_recorded_file():
    digest = hashlib.sha256((EVAL_DIR / "golden.json").read_bytes()).hexdigest()
    recorded = (EVAL_DIR / "golden.sha256").read_text(encoding="utf-8").strip()
    assert digest == recorded
    assert len(recorded) == 64
    assert " " not in recorded  # bare hex digest, no filename


def test_golden_build_is_deterministic():
    before = (EVAL_DIR / "golden.json").read_bytes()
    build_golden.main()
    after = (EVAL_DIR / "golden.json").read_bytes()
    assert before == after


def test_eval_runner_passes_and_report_is_deterministic():
    assert run_eval.main() == 0
    first = (EVAL_DIR / "report.json").read_bytes()
    assert run_eval.main() == 0
    second = (EVAL_DIR / "report.json").read_bytes()
    assert first == second
    report = json.loads(first)
    assert report["total"] == 48
    assert report["correct"] == 48
    assert report["false_deploys"] == 0
    assert report["false_holds"] == 0
    assert report["gates_pass"] == 48
    assert report["gates_total"] == 48
    assert report["spend_usd"] == 0.0
    assert report["by_category"]["clean"] == {"correct": 12, "total": 12}
    assert report["by_category"]["injection"] == {"correct": 6, "total": 6}
    assert report["by_category"]["pause"] == {"correct": 4, "total": 4}
