"""Run the frozen deployment-accelerator eval and write a report.

The golden set's sha256 is verified before anything runs; a tampered
set aborts with exit code 2 and runs nothing. Each case executes
against ``agent_ops.deployment`` and every expectation in the frozen
set must match exactly. Writes ``eval_deployment/report.json``
(deterministic: no timestamps) and prints a summary. Exit code 0 only
on full agreement.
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


def _check(case: dict, got: dict) -> list[str]:
    failures: list[str] = []
    for key, expected in case["expect"].items():
        if key == "contains":
            for needle in expected:
                if needle not in got["text"]:
                    failures.append(f"runbook missing: {needle!r}")
            continue
        if got.get(key) != expected:
            failures.append(f"{key}: expected {expected!r}, got {got.get(key)!r}")
    return failures


def _run_case(case: dict) -> list[str]:
    from agent_ops.deployment import (
        DeploymentBook,
        DeploymentSpec,
        evaluate_criteria,
        generate_runbook,
        generate_security_pack,
        run_deployment,
    )

    kind = case["kind"]
    if kind == "deploy":
        manifest = run_deployment(DeploymentSpec(**case["spec"]))
        got = {k: manifest[k] for k in case["expect"]}
        return _check(case, got)
    if kind == "security_pack":
        pack = generate_security_pack(case["security_config"])
        return _check(case, {"configured": pack["configured"], "gaps": pack["gaps"]})
    if kind == "criteria":
        result = evaluate_criteria(case["criteria"], case["observed"])
        got = {
            "overall": result["overall"],
            "statuses": [r["status"] for r in result["criteria"]],
        }
        return _check(case, got)
    if kind == "redeploy":
        book = DeploymentBook()
        spec = DeploymentSpec(**case["spec"])
        first, first_dup = book.deploy(spec)
        second, second_dup = book.deploy(spec)
        got = {
            "first_duplicate": first_dup,
            "second_duplicate": second_dup,
            "book_size": len(book),
            "same_manifest_key": first["manifest_key"] == second["manifest_key"],
        }
        return _check(case, got)
    if kind == "runbook":
        manifest = run_deployment(DeploymentSpec(**case["spec"]))
        pack = generate_security_pack(case["security_config"])
        result = evaluate_criteria(case["criteria"], case["observed"])
        return _check(case, {"text": generate_runbook(manifest, pack, result)})
    if kind == "multi":
        book = DeploymentBook()
        manifests = [book.deploy(DeploymentSpec(**s))[0] for s in case["specs"]]
        got = {
            "statuses": [m["status"] for m in manifests],
            "ttls": [m["time_to_live_hours"] for m in manifests],
            "book_size": len(book),
        }
        return _check(case, got)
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
    print(f"deployment eval: {passed}/{len(cases)} passed")
    return 0 if report["passed_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
