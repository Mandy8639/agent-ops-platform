"""Run the frozen engagement-layer eval and write a deterministic
report.

Each case builds a fresh engagement book from its frozen intake and
executes its scripted lifecycle steps; every step's outcome token
must match the frozen expectation. After the steps, three ledger
invariants are checked for the case's engagement:

- the number of billing events equals the frozen expectation;
- every billing event sits on a completed milestone;
- idempotency keys are unique across the ledger (a retry returns the
  original event; it never appends a second one).

Writes ``eval_engagement/report.json`` (deterministic: no timestamps)
and prints a summary. Exit code 0 only on full agreement: every step
token matched, every invariant held, and the golden hash verified
before anything ran (a tampered golden set runs nothing).
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
GOLDEN_PATH = HERE / "golden.json"
HASH_PATH = HERE / "golden.sha256"
REPORT_PATH = HERE / "report.json"


def _run_case(case: dict) -> tuple[list[dict], list[str]]:
    """Execute one case. Returns (step results, invariant failures)."""
    from pydantic import ValidationError

    from agent_ops.engagements import EngagementBook, EngagementError, ScopeIntake

    book = EngagementBook()
    steps_out: list[dict] = []
    failures: list[str] = []
    try:
        intake = ScopeIntake(**case["intake"])
    except ValidationError:
        ok = bool(case["intake_error"])
        steps_out.append(
            {"step": 0, "action": "intake", "expected": "REJECTED", "got": "REJECTED", "ok": ok}
        )
        if not ok:
            failures.append("intake was rejected but the case expects a valid intake")
        return steps_out, failures
    if case["intake_error"]:
        steps_out.append(
            {"step": 0, "action": "intake", "expected": "REJECTED", "got": "ACCEPTED", "ok": False}
        )
        failures.append("intake was accepted but the case expects rejection")
        return steps_out, failures
    engagement = book.add(intake)
    for index, step in enumerate(case["steps"], start=1):
        action = step["action"]
        try:
            if action == "advance":
                got = book.advance(engagement.intake.engagement_id).decision
            elif action == "complete_milestone":
                book.complete_milestone(engagement.intake.engagement_id, step["milestone_id"])
                got = "MILESTONE_COMPLETED"
            elif action == "bill":
                _, duplicate = book.record_billing(
                    engagement.intake.engagement_id,
                    step["milestone_id"],
                    step["amount"],
                    step["key"],
                )
                got = "DUPLICATE" if duplicate else "RECORDED"
            else:  # pragma: no cover - the frozen set is fixed
                got = f"UNKNOWN_ACTION:{action}"
        except EngagementError:
            got = "REJECTED"
        steps_out.append(
            {
                "step": index,
                "action": action,
                "expected": step["expected"],
                "got": got,
                "ok": got == step["expected"],
            }
        )
    events = engagement.ledger.events() if engagement.ledger is not None else []
    if len(events) != case["expected_events"]:
        failures.append(f"expected {case['expected_events']} billing events, got {len(events)}")
    keys = [event.idempotency_key for event in events]
    if len(set(keys)) != len(keys):
        failures.append("duplicate idempotency keys in the ledger")
    completed = {m.spec.milestone_id for m in engagement.milestones if m.status == "completed"}
    for event in events:
        if event.milestone_id not in completed:
            failures.append(f"billing event {event.event_id} sits on an incomplete milestone")
    return steps_out, failures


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
        steps_out, failures = _run_case(case)
        case_ok = all(step["ok"] for step in steps_out) and not failures
        all_ok = all_ok and case_ok
        per_category.setdefault(case["category"], Counter())["total"] += 1
        if case_ok:
            per_category[case["category"]]["correct"] += 1
        results.append(
            {
                "case_id": case["id"],
                "category": case["category"],
                "ok": case_ok,
                "steps": steps_out,
                "invariant_failures": failures,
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
