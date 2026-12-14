"""Run the frozen Revenue Field eval and write a report.

The golden set's sha256 is verified before anything runs; a tampered
set aborts with exit code 2 and runs nothing. Each case executes
against ``agent_ops.revenue_field`` and every expectation in the
frozen set must match exactly. Writes
``eval_revenue_field/report.json`` (deterministic: no timestamps)
and prints a summary. Exit code 0 only on full agreement.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GOLDEN_PATH = HERE / "golden.json"
HASH_PATH = HERE / "golden.sha256"
REPORT_PATH = HERE / "report.json"


def _compare(expect: dict, got: dict) -> list[str]:
    failures: list[str] = []
    for key, expected in expect.items():
        if got.get(key) != expected:
            failures.append(f"{key}: expected {expected!r}, got {got.get(key)!r}")
    return failures


def _run_case(case: dict) -> list[str]:
    from agent_ops.revenue_field import (
        ToolExecutor,
        Workspace,
        classify_tool_call,
        enrich_contact,
        next_action,
        propose_tuning,
    )

    kind = case["kind"]
    if kind == "classify":
        return _compare(case["expect"], classify_tool_call(case["tool"]))
    if kind == "hold_resume":
        executor = ToolExecutor()
        invoked = executor.invoke("send_sequence_email", {"to": "SYN-C-001"})
        first = executor.approve(invoked["hold_id"])
        second = executor.approve(invoked["hold_id"])
        got = {
            "invoke_status": invoked["status"],
            "first_approve": first["status"],
            "second_approve": second["status"],
            "executed_count": len(executor.executed),
        }
        return _compare(case["expect"], got)
    if kind == "blocked_never_executes":
        executor = ToolExecutor()
        result = executor.invoke("delete_record", {"contact_id": "SYN-C-001"})
        got = {"status": result["status"], "executed_count": len(executor.executed)}
        return _compare(case["expect"], got)
    if kind == "enrich":
        return _compare(case["expect"], enrich_contact(case["contact"]))
    if kind == "isolation":
        workspace = Workspace(
            "SYN-CUST-ACME", [{"contact_id": "SYN-C-001", "email": "one@acme-rev.example"}]
        )
        return _compare(case["expect"], workspace.get_contact("SYN-C-999"))
    if kind == "policy":
        return _compare(case["expect"], next_action(case["event"], case["config"]))
    if kind == "tuning":
        result = propose_tuning(case["current"], case["proposed"], case["eval_cases"])
        got = {k: result[k] for k in ("verdict", "failing_cases")}
        return _compare(case["expect"], got)
    return [f"unknown case kind: {kind}"]  # pragma: no cover


def main() -> int:
    raw = GOLDEN_PATH.read_bytes()
    expected_hash = HASH_PATH.read_text().strip()
    actual_hash = hashlib.sha256(raw).hexdigest()
    if actual_hash != expected_hash:
        print(
            f"DATASET TAMPER DETECTED: sha256 {actual_hash} != frozen {expected_hash}; aborting",
            file=sys.stderr,
        )
        return 2
    cases = json.loads(raw)
    results: list[dict] = []
    passed = 0
    for case in cases:
        failures = _run_case(case)
        ok = not failures
        passed += ok
        results.append(
            {"id": case["id"], "category": case["category"], "passed": ok, "failures": failures}
        )
        print(
            f"{'PASS' if ok else 'FAIL'} {case['id']} {case['category']}"
            + (f" - {failures}" if failures else "")
        )
    report = {
        "dataset_sha256": actual_hash,
        "case_count": len(cases),
        "passed": passed,
        "failed": len(cases) - passed,
        "passed_all": passed == len(cases),
        "results": results,
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(f"revenue-field eval: {passed}/{len(cases)} passed")
    return 0 if report["passed_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
