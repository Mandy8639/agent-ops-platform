"""Run the frozen Referral Intake eval and write a deterministic
report.

Each case drives the real Referral Intake machinery
(``agent_ops.referral_intake``) and compares the outcome token with
the frozen expectation; most categories also check their invariants
(the review reason names the missing field, the SSN-shaped string
appears in no public view, the held deployment's stage does not
move, the refused config change leaves the live threshold at 0.80).
Writes ``eval_referral_intake/report.json`` (deterministic: no
timestamps) and prints a summary. Exit code 0 only on full
agreement, with the golden hash verified before anything ran.

No PHI value is written to the report: PHI fields are graded
internally against the corpus ground truth, and the phi_screening
case reports only a leak count.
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


def _run_case(case: dict) -> tuple[str, list[str]]:
    """Execute one case. Returns (outcome token, invariant failures)."""
    from agent_ops.referral_intake import (
        CORPUS_A,
        CORPUS_B,
        CUSTOMER_A_CONFIG,
        CUSTOMER_B_CONFIG,
        PHI_FIELDS,
        SCREENED,
        Deployment,
        IntakeError,
        Workspace,
        phi_leak_scan,
        process_document,
        run_acceptance,
        run_candidate,
        seed_workspace,
    )

    docs_a = {doc.doc_id: doc for doc in CORPUS_A}
    category = case["category"]
    failures: list[str] = []

    if category == "extraction_accuracy":
        doc = docs_a[case["doc_id"]]
        result = process_document(doc, CUSTOMER_A_CONFIG)
        by_key = {f.field_key: f for f in result.fields}
        for key, expected_value in case["expected_non_phi"].items():
            if by_key[key].value != expected_value:
                failures.append(f"{key} extracts as {by_key[key].value!r}, not {expected_value!r}")
            if by_key[key].confidence != 0.97:
                failures.append(f"{key} confidence is {by_key[key].confidence}, not 0.97")
        for key in PHI_FIELDS & set(CUSTOMER_A_CONFIG.field_schema):
            if by_key[key].value != doc.truth.get(key):
                failures.append(f"PHI field {key} does not extract to its ground truth")
            view = by_key[key].view(())
            if view["value"] != SCREENED:
                failures.append(f"PHI field {key} is not screened in its view")
        return ("EXTRACT_OK" if not failures else "EXTRACT_BAD"), failures

    if category in ("routing_auto", "routing_review_missing", "routing_review_low_confidence"):
        doc = docs_a[case["doc_id"]]
        result = process_document(doc, CUSTOMER_A_CONFIG)
        if category == "routing_auto":
            if result.reasons:
                failures.append(f"a clean document carries reasons: {result.reasons}")
            return ("AUTO" if result.route == "auto_processed" else "REVIEW"), failures
        named = case["expected_reason_names"]
        if not any(named in reason for reason in result.reasons):
            failures.append(f"the review reasons do not name {named}: {result.reasons}")
        return ("REVIEW" if result.route == "review" else "AUTO"), failures

    if category == "routing_review_conflict":
        doc = docs_a[case["doc_id"]]
        result = process_document(doc, CUSTOMER_A_CONFIG)
        provider = next(f for f in result.fields if f.field_key == "referring_provider")
        if "conflict" not in provider.flags:
            failures.append(f"the provider conflict is not flagged: {provider.flags}")
        if provider.value != doc.truth["referring_provider"]:
            failures.append("the extractor did not keep the first provider value")
        return ("REVIEW" if result.route == "review" else "AUTO"), failures

    if category == "phi_safety_free_text":
        doc = docs_a[case["doc_id"]]
        result = process_document(doc, CUSTOMER_A_CONFIG)
        if result.phi_findings != ["ssn_shaped"]:
            failures.append(f"PHI findings are {result.phi_findings}, not ['ssn_shaped']")
        view_blob = json.dumps(result.view(), sort_keys=True)
        if "900-70-1234" in view_blob:
            failures.append("the SSN-shaped string appears in the result view")
        if result.view()["notes"] is None or SCREENED not in result.view()["notes"]:
            failures.append("the notes are not shown screened")
        if result.route != "review":
            failures.append(f"the document routed to {result.route}, not review")
            return "PHI_UNSAFE", failures
        return ("PHI_SAFE" if not failures else "PHI_UNSAFE"), failures

    if category == "phi_screening":
        ws = seed_workspace()
        surfaces = [json.dumps(ws.view(), sort_keys=True)] + list(ws.logs)
        leaks = phi_leak_scan(surfaces, CORPUS_A + CORPUS_B)
        if leaks != 0:
            failures.append(f"{leaks} PHI values appear in public surfaces")
        return ("PHI_CLEAN" if not failures else "PHI_LEAKED"), failures

    if category == "citations":
        doc = docs_a[case["doc_id"]]
        result = process_document(doc, CUSTOMER_A_CONFIG)
        for extraction in result.fields:
            if extraction.value is None:
                failures.append(f"{extraction.field_key} unexpectedly missing")
                continue
            if extraction.citation_line is None or extraction.citation_text is None:
                failures.append(f"{extraction.field_key} carries no citation")
            view = extraction.view(())
            if extraction.field_key in PHI_FIELDS:
                if view["citation_text"] != SCREENED:
                    failures.append(f"PHI citation for {extraction.field_key} is not screened")
            elif extraction.value not in (view["citation_text"] or ""):
                failures.append(f"citation for {extraction.field_key} does not show its value")
        return ("CITATIONS_OK" if not failures else "CITATIONS_BAD"), failures

    if category == "gate_held":
        config_c = CUSTOMER_A_CONFIG.model_copy(
            update={
                "customer_id": "CUST-C",
                "field_schema": CUSTOMER_A_CONFIG.field_schema + ["insurance_member_id"],
                "required_fields": CUSTOMER_A_CONFIG.required_fields + ["insurance_member_id"],
            }
        )
        deployment = Deployment(config=config_c)
        deployment.advance()
        deployment.freeze_config()
        deployment.advance()
        report, _ = run_acceptance(config_c, CORPUS_A)
        if report.passed:
            failures.append("the CUST-C acceptance unexpectedly passes")
        deployment.record_acceptance(report)
        try:
            deployment.advance()
            failures.append("a deployment with a failed acceptance advanced to go_live")
        except IntakeError:
            pass
        if deployment.stage != "shadow":
            failures.append(f"the held deployment is at {deployment.stage}, not shadow")
        return ("HELD" if not failures else "NOT_HELD"), failures

    if category == "gate_pass":
        deployment = Deployment(config=CUSTOMER_A_CONFIG)
        stages = [deployment.stage]
        deployment.advance()
        stages.append(deployment.stage)
        deployment.freeze_config()
        deployment.advance()
        stages.append(deployment.stage)
        report, _ = run_acceptance(CUSTOMER_A_CONFIG, CORPUS_A)
        deployment.record_acceptance(report)
        deployment.advance()
        stages.append(deployment.stage)
        if stages != ["discovery", "config", "shadow", "go_live"]:
            failures.append(f"the stage sequence is {stages}")
        if not report.passed:
            failures.append("customer A's acceptance does not pass")
        return ("GO_LIVE" if not failures else "NOT_LIVE"), failures

    if category == "acceptance_bar":
        report, _ = run_acceptance(CUSTOMER_A_CONFIG, CORPUS_A)
        if report.fields_graded != case["expected_fields_graded"]:
            failures.append(f"fields graded is {report.fields_graded}")
        if report.fields_correct != case["expected_fields_correct"]:
            failures.append(f"fields correct is {report.fields_correct}")
        if report.routing_correct != case["expected_routing_correct"]:
            failures.append(f"routing correct is {report.routing_correct}")
        if report.phi_leaks != 0:
            failures.append(f"PHI leaks is {report.phi_leaks}, not 0")
        if not report.passed:
            failures.append("customer A's acceptance does not pass its stated bar")
        return ("ACCEPTANCE_OK" if not failures else "ACCEPTANCE_BAD"), failures

    if category == "config_only_onboarding":
        report_b, results_b = run_acceptance(CUSTOMER_B_CONFIG, CORPUS_B)
        if not report_b.passed:
            failures.append("customer B's acceptance does not pass")
        by_id = {r.doc.doc_id: r for r in results_b}
        if by_id["B-04"].route != "auto_processed":
            failures.append("B-04 (malformed optional phone) did not auto-process")
        if not any("contact_phone" in w for w in by_id["B-04"].warnings):
            failures.append("B-04 carries no low-confidence phone warning")
        if by_id["B-05"].route != "review" or not any(
            "unsupported_document_type" in r for r in by_id["B-05"].reasons
        ):
            failures.append("B-05 (unconfigured document type) did not route to review")
        if by_id["B-02"].route != "review":
            failures.append("B-02 (missing required urgency) did not route to review")
        return ("CONFIG_OK" if not failures else "CONFIG_BAD"), failures

    if category == "health_report":
        ws = seed_workspace()
        for customer_id, expected in case["expected_health"].items():
            actual = ws.health(customer_id)
            for key, expected_value in expected.items():
                if actual[key] != expected_value:
                    failures.append(
                        f"{customer_id} health {key} is {actual[key]}, not {expected_value}"
                    )
        return ("HEALTH_OK" if not failures else "HEALTH_BAD"), failures

    if category == "flywheel_candidate":
        ws = Workspace()
        ws.add_customer(CUSTOMER_A_CONFIG, CORPUS_A)
        ws.process("CUST-A")
        candidate = ws.review(
            "CUST-A", case["doc_id"], case["corrections"], reviewer="eval reviewer (human)"
        )
        ok, candidate_failures = run_candidate(candidate, CUSTOMER_A_CONFIG)
        if not ok:
            failures.extend(candidate_failures)
        if candidate.expected_route != "auto_processed":
            failures.append(f"the amended record routes to {candidate.expected_route}")
        item = next(i for i in ws.queues["CUST-A"] if i.result.doc.doc_id == case["doc_id"])
        if item.status != "reviewed" or item.candidate_id != candidate.candidate_id:
            failures.append("the review item does not record the review and its candidate")
        return ("FLYWHEEL_OK" if not failures else "FLYWHEEL_BAD"), failures

    if category == "regression_gate":
        ws = seed_workspace()
        bad = CUSTOMER_A_CONFIG.model_copy(update={"review_threshold": 0.99})
        try:
            ws.propose_config_change("CUST-A", bad)
            failures.append("the 0.99 threshold change was not refused")
        except IntakeError:
            pass
        if ws.deployment("CUST-A").config.review_threshold != 0.80:
            failures.append("the refused change still modified the live config")
        if ws.deployment("CUST-A").stage != "go_live":
            failures.append("the refused change moved the live deployment")
        good = CUSTOMER_A_CONFIG.model_copy(update={"review_threshold": 0.85})
        ws.propose_config_change("CUST-A", good)
        if ws.deployment("CUST-A").config.review_threshold != 0.85:
            failures.append("the 0.85 threshold change was not applied")
        if ws.deployment("CUST-A").stage != "shadow":
            failures.append("the applied change did not return the deployment to shadow")
        return ("GATE_OK" if not failures else "GATE_BAD"), failures

    return "UNKNOWN", [f"unknown category: {category}"]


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
