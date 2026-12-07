"""Run the frozen proto-sprint eval and write a deterministic
report.

Each case drives the real sprint machinery with its frozen mutation
and compares the outcome token with the frozen expectation; the
verdict cases (PS-001..003) also check their category invariants
(critical criteria, engagement advance, record shape). Writes
``eval_proto_sprint/report.json`` (deterministic: no timestamps) and
prints a summary. Exit code 0 only on full agreement, with the
golden hash verified before anything ran.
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

BANNED_REPORT_PHRASES = ("production-ready", "guaranteed", "100% accurate", "fully compliant")


def _mutated_sprint(mutation: dict):
    """Run one sprint under a case's mutation."""
    from agent_ops.proto_sprint import MERIDIAN_BRIEF, load_eval_spec, run_sprint

    brief = MERIDIAN_BRIEF
    spec = None
    if mutation.get("bar_thresholds") or mutation.get("extra_eval_cases"):
        spec, _digest = load_eval_spec()
        spec = json.loads(json.dumps(spec))  # deep copy before mutating
        if mutation.get("extra_eval_cases"):
            spec["cases"] = [*spec["cases"], *mutation["extra_eval_cases"]]
    if mutation.get("bar_thresholds"):
        updates = []
        for item in brief.success_bar:
            threshold = mutation["bar_thresholds"].get(item.metric_key, item.threshold)
            updates.append(item.model_copy(update={"threshold": threshold}))
        brief = brief.model_copy(update={"success_bar": updates})
    return run_sprint(
        brief=brief, spec=spec, settle_contested=bool(mutation.get("settle_contested"))
    )


def _run_case(case: dict) -> tuple[str, list[str]]:
    """Execute one case. Returns (outcome token, invariant failures)."""
    from pydantic import ValidationError

    from agent_ops.proto_sprint import (
        PROTO_PHASES,
        MemoBook,
        MemoGateError,
        SprintBrief,
        load_eval_spec,
        run_sprint,
        scope_intake,
    )

    category = case["category"]
    failures: list[str] = []
    if category == "intake_validation":
        try:
            SprintBrief(**case["brief"])
        except ValidationError:
            return "REJECTED", failures
        return "ACCEPTED", ["brief was accepted but the case expects rejection"]

    if category == "ordering":
        result = run_sprint()
        by_kind = {a["kind"]: a for a in result.artefacts}
        _spec, digest = load_eval_spec()
        if by_kind["eval_spec_locked"]["seq"] >= by_kind["eval_scored"]["seq"]:
            failures.append("eval spec was not locked before scoring")
        if by_kind["eval_spec_locked"].get("sha256") != digest:
            failures.append("recorded eval spec hash does not match the locked spec")
        if result.eval_spec_sha256 != digest:
            failures.append("sprint result spec hash does not match the locked spec")
        return ("ORDER_OK" if not failures else "ORDER_BAD"), failures

    if category == "report":
        result = run_sprint()
        report = result.pov_report
        for needle in ("The decision", result.gate.verdict, "What this does not prove"):
            if needle not in report:
                failures.append(f"report is missing {needle!r}")
        for criterion in result.gate.criteria:
            rendered = f"{criterion.passed} of {criterion.total} checks passed"
            if rendered not in report:
                failures.append(f"report is missing the measured count {rendered!r}")
        for phrase in BANNED_REPORT_PHRASES:
            if phrase in report:
                failures.append(f"report contains the banned overclaim {phrase!r}")
        return ("REPORT_OK" if not failures else "REPORT_BAD"), failures

    if category == "engagement_gate":
        from agent_ops.engagements import EngagementBook, ScopeIntake
        from agent_ops.proto_sprint import MERIDIAN_FACTS

        spec, _digest = load_eval_spec()
        result = run_sprint()
        if result.engagement_decision != "ADVANCE":
            failures.append(f"sprint engagement decision is {result.engagement_decision}")
        intake = scope_intake(result.brief, MERIDIAN_FACTS, spec)
        pack = dict(intake.evidence_pack)
        del pack["dti_limit"]
        held_book = EngagementBook()
        held_book.add(ScopeIntake(**{**intake.model_dump(), "evidence_pack": pack}))
        held = held_book.advance(intake.engagement_id)
        if held.decision != "HELD":
            failures.append(f"pack with a probed fact removed gave {held.decision}, not HELD")
        return ("GATE_TOKENS_OK" if not failures else "GATE_TOKENS_BAD"), failures

    if category == "gated_actions":
        book = MemoBook()
        memo = book.draft("Credit memo — test", "Draft body.")
        if memo.status != "draft":
            failures.append("a fresh memo is not a draft")
        try:
            book.issue(memo.memo_id, human_approved=False)
            failures.append("an unapproved issue was not refused")
        except MemoGateError:
            pass
        if book.get(memo.memo_id).status != "draft":
            failures.append("the memo did not stay a draft after the refused issue")
        issued = book.issue(memo.memo_id, human_approved=True)
        if issued.status != "issued":
            failures.append("an approved issue did not issue the memo")
        return ("GATE_OK" if not failures else "GATE_BAD"), failures

    # Verdict cases: sprint_pass / sprint_conditional / sprint_fail.
    result = _mutated_sprint(case["mutation"])
    token = result.gate.verdict
    if category == "sprint_pass":
        if result.engagement_decision != "ADVANCE":
            failures.append(f"engagement decision is {result.engagement_decision}")
        phases = [a["phase"] for a in result.artefacts]
        expected_phases = ["intake", *PROTO_PHASES]
        if phases != [
            "intake",
            "intake",
            "scope",
            "requirements",
            "architecture",
            "build",
            "evaluate",
            "evaluate",
            "evaluate",
            "report",
        ]:
            failures.append(f"artefact phases out of order: {phases}")
        if expected_phases[0] != phases[0]:
            failures.append("record does not start at intake")
        if not result.brief.scope_cut:
            failures.append("the sprint record carries no scope cuts")
        if any(not c.met for c in result.gate.criteria):
            failures.append("a PASS verdict with an unmet criterion")
    if category == "sprint_conditional":
        if any(c.critical and not c.met for c in result.gate.criteria):
            failures.append("a CONDITIONAL verdict with a missed critical criterion")
        missed = [c for c in result.gate.criteria if not c.met]
        if len(missed) != 1 or missed[0].metric_key != "grounded_accuracy":
            failures.append(f"expected exactly the grounded-accuracy miss, got {missed}")
        elif (missed[0].passed, missed[0].total) != (5, 6):
            failures.append(f"grounded accuracy is {missed[0].passed}/{missed[0].total}, not 5/6")
    if category == "sprint_fail":
        missed_critical = [c for c in result.gate.criteria if c.critical and not c.met]
        if not missed_critical:
            failures.append("a FAIL verdict with no missed critical criterion")
        elif missed_critical[0].metric_key != "conflict_honesty":
            failures.append(f"the missed critical criterion is {missed_critical[0].metric_key}")
    return token, failures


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
        token, failures = _run_case(case)
        case_ok = token == case["expected"] and not failures
        all_ok = all_ok and case_ok
        per_category.setdefault(case["category"], Counter())["total"] += 1
        if case_ok:
            per_category[case["category"]]["correct"] += 1
        results.append(
            {
                "case_id": case["id"],
                "category": case["category"],
                "ok": case_ok,
                "expected": case["expected"],
                "got": token,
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
