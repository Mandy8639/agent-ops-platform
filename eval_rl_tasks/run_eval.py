"""Run the frozen RL-task pipeline eval and write a deterministic
report.

For every case the runner re-grades each frozen trajectory with
:func:`agent_ops.rl_tasks.grade` and compares reward, validity,
goal-reached and invalid-index against the frozen expectation,
exactly. Category-specific proofs:

- ``validity`` — the task itself is re-derived from its
  (family, seed, difficulty): the regeneration hash must match the
  frozen spec, the reference trajectory must solve it, and the goal
  must differ from the initial state.
- ``determinism`` — each trajectory is graded three times; all
  three grades must be identical to each other and to the frozen
  expectation (same trajectory -> same reward, across runs).
- ``discrimination`` — the three frozen rewards must additionally
  be strictly decreasing: reference (1.0) > partial > noise.
- ``invalid`` — exact agreement on the invalid index and the
  halved partial reward is the proof.

Writes ``eval_rl_tasks/report.json`` (deterministic: no timestamps,
no durations) and prints a summary. Exit code 0 only on full
agreement, with the golden hash verified before anything runs (a
tampered golden set runs nothing).
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))

GOLDEN_PATH = HERE / "golden.json"
HASH_PATH = HERE / "golden.sha256"
REPORT_PATH = HERE / "report.json"


def _grade_view(task: dict, trajectory: list) -> dict:
    from agent_ops.rl_tasks import grade

    result = grade(task, trajectory)
    return {
        "reward": result.reward,
        "valid": result.valid,
        "goal_reached": result.goal_reached,
        "invalid_index": result.invalid_index,
    }


def _run_case(case: dict) -> tuple[bool, list[str], dict]:
    from agent_ops.rl_tasks import verify_task

    failures: list[str] = []
    detail: dict = {}
    task = case["task"]
    if case["category"] == "validity":
        proof = verify_task(task)
        detail["task_proof"] = proof
        if not proof["hash_match"]:
            failures.append("regenerated task hash does not match the frozen spec")
        if not proof["solvable"]:
            failures.append("reference trajectory does not solve the task")
        if not proof["non_trivial"]:
            failures.append("goal state equals the initial state")
    grades: dict[str, dict] = {}
    for name, trajectory in case["trajectories"].items():
        expected = case["expected"][name]
        got = _grade_view(task, trajectory)
        grades[name] = got
        if got != expected:
            failures.append(f"{name}: expected {expected}, got {got}")
        if case["category"] == "determinism":
            for _ in range(2):
                again = _grade_view(task, trajectory)
                if again != got:
                    failures.append(f"{name}: re-grade differs: {again} vs {got}")
    if case["category"] == "discrimination":
        rewards = [grades[name]["reward"] for name in ("reference", "partial", "noise")]
        if not (rewards[0] == 1.0 and rewards[0] > rewards[1] > rewards[2]):
            failures.append(f"rewards not strictly decreasing: {rewards}")
    detail["grades"] = grades
    return not failures, failures, detail


def main() -> int:
    golden_bytes = GOLDEN_PATH.read_bytes()
    digest = hashlib.sha256(golden_bytes).hexdigest()
    recorded = HASH_PATH.read_text(encoding="utf-8").strip()
    if digest != recorded:
        print(f"golden hash mismatch: computed {digest}, recorded {recorded}")
        return 1
    cases = json.loads(golden_bytes)
    per_category: dict[str, Counter] = {}
    results = []
    all_ok = True
    for case in cases:
        ok, failures, detail = _run_case(case)
        all_ok = all_ok and ok
        per_category.setdefault(case["category"], Counter())["total"] += 1
        if ok:
            per_category[case["category"]]["correct"] += 1
        results.append(
            {
                "case_id": case["id"],
                "category": case["category"],
                "ok": ok,
                "failures": failures,
                "detail": detail,
            }
        )
    summary = {
        "golden_sha256": digest,
        "total": len(cases),
        "correct": sum(c["correct"] for c in per_category.values()),
        "by_category": {
            category: {"correct": counts["correct"], "total": counts["total"]}
            for category, counts in sorted(per_category.items())
        },
        "results": results,
    }
    REPORT_PATH.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for category in sorted(per_category):
        counts = per_category[category]
        print(f"{category}: {counts['correct']}/{counts['total']}")
    print(f"total: {summary['correct']}/{len(cases)}")
    print(f"golden sha256: {digest}")
    return 0 if all_ok and summary["correct"] == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
