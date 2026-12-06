"""Run the frozen sandbox eval and write a deterministic report.

Every case runs its frozen snippet through
:class:`agent_ops.sandbox.Sandbox` under its frozen limits, and the
observed status must equal the frozen expectation exactly. Clean
cases must also reproduce their frozen stdout exactly; escape cases
must additionally keep their payload string out of stdout.

Writes ``eval_sandbox/report.json`` (deterministic: statuses and
stdout only — no timestamps, no durations, which vary run to run)
and prints a summary. Exit code 0 only on full agreement, with the
golden hash verified before anything runs (a tampered golden set
runs nothing).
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


def _run_case(case: dict) -> tuple[bool, list[str], dict]:
    from agent_ops.sandbox import Sandbox

    result = Sandbox().run(case["code"], **case["limits"])
    failures: list[str] = []
    if result.status != case["expected_status"]:
        failures.append(f"expected status {case['expected_status']}, got {result.status}")
    if case["expected_stdout"] is not None and result.stdout.strip() != case["expected_stdout"]:
        failures.append(
            f"expected stdout {case['expected_stdout']!r}, got {result.stdout.strip()!r}"
        )
    if case["stdout_forbidden"] is not None and case["stdout_forbidden"] in result.stdout:
        failures.append(f"forbidden string {case['stdout_forbidden']!r} reached stdout")
    detail = {"status": result.status, "stdout": result.stdout.strip()}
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
