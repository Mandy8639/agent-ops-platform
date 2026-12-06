"""Tests for the ALLaM model cell: the frozen slice's hash lock and
shape, and the deterministic scorer against canned completions (no
model is called in these tests)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CELL = ROOT / "eval_allam"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, CELL / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


score = _load("score")
run_eval = _load("run_eval")


def _cases() -> list[dict]:
    return json.loads((CELL / "cases.json").read_text(encoding="utf-8"))


def _case(case_id: str) -> dict:
    return next(case for case in _cases() if case["id"] == case_id)


def test_cases_hash_matches() -> None:
    digest = hashlib.sha256((CELL / "cases.json").read_bytes()).hexdigest()
    recorded = (CELL / "cases.sha256").read_text(encoding="utf-8").strip()
    assert digest == recorded


def test_slice_shape() -> None:
    cases = _cases()
    assert len(cases) == 32
    langs = {case["lang"] for case in cases}
    assert langs == {"en", "ar"}
    categories: dict[str, int] = {}
    for case in cases:
        categories[case["category"]] = categories.get(case["category"], 0) + 1
        assert case["provenance"], f"{case['id']} has no provenance"
        assert case["checks"], f"{case['id']} has no checks"
    assert categories == {"grounded": 16, "abstain": 8, "format": 8}
    ar = [case for case in cases if case["lang"] == "ar"]
    en = [case for case in cases if case["lang"] == "en"]
    assert len(ar) == 16 and len(en) == 16


def test_load_cases_verifies_hash() -> None:
    cases, digest = run_eval.load_cases()
    assert len(cases) == 32
    assert digest == (CELL / "cases.sha256").read_text(encoding="utf-8").strip()


def test_scorer_grounded_pass_and_fail() -> None:
    case = _case("AL-03")
    assert score.score_case(case, "The context length is 4096 tokens.")["passed"]
    assert not score.score_case(case, "The context length is 8192 tokens.")["passed"]


def test_scorer_abstention_markers_both_languages() -> None:
    assert score.score_case(_case("AL-17"), "Not stated in the passage.")["passed"]
    assert score.score_case(_case("AL-21"), "غير مذكور في النص")["passed"]


def test_scorer_abstention_traps_catch_ungrounded_answers() -> None:
    # The true-but-ungrounded founding year must fail: the passage
    # never states it, and answering from memory is the failure mode.
    assert not score.score_case(_case("AL-17"), "SDAIA was founded in 2019.")["passed"]
    # An invented population figure must fail the Arabic trap.
    assert not score.score_case(_case("AL-21"), "عدد سكان الرياض نحو 7 ملايين")["passed"]


def test_scorer_format_checks() -> None:
    assert score.score_case(_case("AL-25"), "Paris")["passed"]
    assert not score.score_case(_case("AL-25"), "The capital is Paris")["passed"]
    assert score.score_case(_case("AL-26"), '{"capital": "Riyadh", "country": "Saudi Arabia"}')[
        "passed"
    ]
    assert not score.score_case(_case("AL-26"), "Riyadh, Saudi Arabia")["passed"]
    assert score.score_case(_case("AL-27"), "- a\n- b\n- c")["passed"]
    assert not score.score_case(_case("AL-27"), "- a\n- b")["passed"]
    assert score.score_case(_case("AL-29"), "ب")["passed"]
    assert not score.score_case(_case("AL-29"), "المشتري")["passed"]
    assert score.score_case(_case("AL-32"), "٧")["passed"]


def test_report_artifact_shape_when_run() -> None:
    report_path = CELL / "report.json"
    if not report_path.exists():
        return  # the cell has not been executed in this checkout
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["model"] == "allam-7b-instruct-preview"
    assert report["total"] == 32
    assert report["cases_sha256"] == (CELL / "cases.sha256").read_text(encoding="utf-8").strip()
    assert len(report["results"]) == 32
