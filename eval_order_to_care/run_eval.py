"""Run the frozen Order-to-Care eval and write a report.

The golden set's sha256 is verified before anything runs; a tampered
set aborts with exit code 2 and runs nothing. Each case executes
against ``agent_ops.order_to_care`` and every expectation in the
frozen set must match exactly. Writes
``eval_order_to_care/report.json`` (deterministic: no timestamps)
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


def _compare(case_id: str, expect: dict, got: dict) -> list[str]:
    failures: list[str] = []
    for key, expected in expect.items():
        if got.get(key) != expected:
            failures.append(f"{key}: expected {expected!r}, got {got.get(key)!r}")
    return failures


def _run_case(case: dict) -> list[str]:
    from agent_ops.order_to_care import (
        FanoutBook,
        IntakeError,
        diagnose_rollout,
        evaluate_payer_rules,
        intake,
    )

    kind = case["kind"]
    if kind == "intake_ok":
        return _compare(case["id"], case["expect"], {"record": intake(case["message"])})
    if kind == "intake_error":
        try:
            intake(case["message"])
        except IntakeError as exc:
            ok = case["expect"]["error_contains"] in str(exc)
            return (
                []
                if ok
                else [f"error {exc!r} does not contain {case['expect']['error_contains']!r}"]
            )
        return ["intake accepted a message the case expects to be rejected"]
    if kind == "rules":
        result = evaluate_payer_rules(case["order"], case["payer_config"])
        got = {k: result[k] for k in ("status", "route", "missing_fields")}
        return _compare(case["id"], case["expect"], got)
    if kind == "fanout":
        report = FanoutBook().deliver(case["order"], case["targets"])
        got = {"overall": report["overall"], "statuses": [r["status"] for r in report["receipts"]]}
        return _compare(case["id"], case["expect"], got)
    if kind == "fanout_retry":
        book = FanoutBook()
        first = book.deliver(case["order"], case["first_targets"])
        retry = book.deliver(case["order"], case["retry_targets"])
        got = {
            "first_overall": first["overall"],
            "retry_overall": retry["overall"],
            "retry_statuses": [r["status"] for r in retry["receipts"]],
            "retry_duplicates": [r["duplicate"] for r in retry["receipts"]],
            "ledger_size": len(book),
        }
        return _compare(case["id"], case["expect"], got)
    if kind == "diagnose":
        result = diagnose_rollout(case["layers"])
        got = {k: result[k] for k in ("verdict", "layer", "healthy_before")}
        return _compare(case["id"], case["expect"], got)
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
    print(f"order-to-care eval: {passed}/{len(cases)} passed")
    return 0 if report["passed_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
