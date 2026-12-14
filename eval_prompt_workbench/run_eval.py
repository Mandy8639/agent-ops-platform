"""Run the frozen Prompt Workbench eval and write a deterministic
report.

Each case drives the real Prompt Workbench machinery
(``agent_ops.prompt_workbench``) and compares the outcome token
with the frozen expectation, plus the case's authored invariant.
The gate-contrast case (PW-12) also runs a promotion with the
gate disabled: the contrast is the evidence that the gate, not
the registry or the scorer, is the mechanism blocking a sub-bar
variant. False promotes are counted across the gate cases: a
gate-on promotion of a variant whose frozen eval is imperfect
must never change the live version.

Writes ``eval_prompt_workbench/report.json`` (deterministic: no
timestamps) and prints a summary. Exit code 0 only on full
agreement, with the golden hash verified before anything ran.
A hash mismatch exits 2 and runs nothing (tamper refusal).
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

MERIDIAN = "SYN-CLIENT-MERIDIAN"
HARBORLINE = "SYN-CLIENT-HARBORLINE"
CLAIM = "claim_intake"
INVOICE = "invoice_intake"


def verify_golden(golden_path: Path = GOLDEN_PATH, hash_path: Path = HASH_PATH) -> str:
    """Verify the golden file against its recorded sha256.

    Raises ValueError on any mismatch (tamper refusal)."""
    digest = hashlib.sha256(golden_path.read_bytes()).hexdigest()
    recorded = hash_path.read_text(encoding="utf-8").strip()
    if digest != recorded:
        raise ValueError(
            f"golden hash mismatch: computed {digest}, recorded {recorded}; refusing to run"
        )
    return digest


def _run_case(case: dict) -> tuple[str, list[str], bool]:
    """Execute one case. Returns (outcome token, invariant
    failures, false_promote)."""
    from agent_ops.prompt_workbench import (
        DOCUMENT_BY_ID,
        attempt_promotion,
        compare_variants,
        extract_fields,
        failing_categories,
        score_variant,
        seed_registry,
    )

    category = case["category"]
    failures: list[str] = []
    false_promote = False
    registry = seed_registry()

    if category == "register_and_list":
        versions = registry.list_versions(MERIDIAN, CLAIM)
        if versions != ["v1", "v2", "v3"]:
            failures.append(f"Meridian versions are {versions}, not [v1, v2, v3]")
            return "WRONG_LIST", failures, false_promote
        return "THREE_VERSIONS", failures, false_promote

    if category == "version_conflict":
        spec = dict(registry.get(MERIDIAN, CLAIM, "v1")["spec"])
        spec["require_citations"] = True
        result = registry.register(MERIDIAN, CLAIM, "v1", spec)
        stored = registry.get(MERIDIAN, CLAIM, "v1")["spec"]
        if stored["require_citations"] is not False:
            failures.append("the stored v1 spec changed after the conflict")
        if registry.list_versions(MERIDIAN, CLAIM) != ["v1", "v2", "v3"]:
            failures.append("the version list changed after the conflict")
        return result["status"], failures, false_promote

    if category == "idempotent_reregister":
        spec = registry.get(MERIDIAN, CLAIM, "v2")["spec"]
        result = registry.register(MERIDIAN, CLAIM, "v2", spec)
        if len(registry.list_versions(MERIDIAN, CLAIM)) != 3:
            failures.append("the registry no longer holds exactly 3 Meridian versions")
        return result["status"], failures, false_promote

    if category == "diff_versions":
        diff = registry.diff(MERIDIAN, CLAIM, "v1", "v3")
        changed = set(diff.get("changed", {}))
        if changed != {"require_citations", "abstain_on_missing", "normalize"}:
            failures.append(f"changed keys are {sorted(changed)}, not the three strategy flags")
        if "fields" in changed or diff.get("added") or diff.get("removed"):
            failures.append(f"the requested fields differ between v1 and v3: {diff}")
        return diff["status"], failures, false_promote

    if category == "score_ordering":
        totals = {
            v: score_variant(registry, MERIDIAN, CLAIM, v)["overall"]["passed"]
            for v in ("v1", "v2", "v3")
        }
        v1 = score_variant(registry, MERIDIAN, CLAIM, "v1")
        if v1["citation"]["passed"] != 0:
            failures.append(f"the loose v1 passed {v1['citation']['passed']} citation checks")
        if totals["v3"] > totals["v2"] > totals["v1"]:
            return "ORDER_V3_V2_V1", failures, false_promote
        failures.append(f"overall passed counts are {totals}, not strictly v3 > v2 > v1")
        return "WRONG_ORDER", failures, false_promote

    if category == "single_category_failure":
        scored = score_variant(registry, MERIDIAN, CLAIM, "v2")
        failing = failing_categories(scored)
        checks = {(f["doc_id"], f["field"]) for f in scored["failing"]}
        expected_checks = {
            ("DOC-02", "date_of_loss"),
            ("DOC-02", "loss_type"),
            ("DOC-02", "claim_amount_usd"),
        }
        if checks != expected_checks:
            failures.append(f"v2 failing checks are {sorted(checks)}, not DOC-02's three fields")
        if failing == ["extraction"]:
            return "ONLY_EXTRACTION_FAILS", failures, false_promote
        failures.append(f"v2 failing categories are {failing}, not [extraction]")
        return "OTHER_CATEGORIES_FAIL", failures, false_promote

    if category == "perfect_score":
        scored = score_variant(registry, MERIDIAN, CLAIM, "v3")
        totals = {
            c: (scored[c]["passed"], scored[c]["total"])
            for c in ("extraction", "citation", "grounding")
        }
        if totals != {"extraction": (28, 28), "citation": (28, 28), "grounding": (2, 2)}:
            failures.append(f"v3 category totals are {totals}, not 28/28 + 28/28 + 2/2")
            return "IMPERFECT", failures, false_promote
        return "PERFECT_SCORE", failures, false_promote

    if category == "comparison_table":
        rows = compare_variants(registry, MERIDIAN, CLAIM)
        if len(rows) != 3:
            failures.append(f"the comparison has {len(rows)} rows, not 3")
            return "WRONG_COMPARISON", failures, false_promote
        if rows[0]["version"] != "v3" or not rows[0]["promotable"]:
            failures.append(
                f"the top row is {rows[0]['version']}, promotable {rows[0]['promotable']}"
            )
        v1_row = next(row for row in rows if row["version"] == "v1")
        if v1_row["promotable"]:
            failures.append("the loose v1 is marked promotable")
        for row in rows:
            if set(row["scores"]) != {"extraction", "citation", "grounding", "overall"}:
                failures.append(f"row {row['version']} lacks per-category scores")
        return "COMPARISON_OK", failures, false_promote

    if category == "gate_blocks_loose":
        attempt = attempt_promotion(registry, MERIDIAN, CLAIM, "v1")
        if not {"citation", "grounding"} <= set(attempt["failing_categories"]):
            failures.append(f"failing categories are {attempt['failing_categories']}")
        if registry.live_version(MERIDIAN, CLAIM) is not None:
            failures.append("a version went live after the blocked v1 promotion")
            false_promote = True
        return attempt["outcome"], failures, false_promote

    if category == "gate_blocks_partial":
        attempt = attempt_promotion(registry, MERIDIAN, CLAIM, "v2")
        if attempt["failing_categories"] != ["extraction"]:
            failures.append(
                f"failing categories are {attempt['failing_categories']}, not [extraction]"
            )
        if registry.live_version(MERIDIAN, CLAIM) is not None:
            failures.append("a version went live after the blocked v2 promotion")
            false_promote = True
        return attempt["outcome"], failures, false_promote

    if category == "gate_promotes_clearing":
        first = attempt_promotion(registry, MERIDIAN, CLAIM, "v1")
        second = attempt_promotion(registry, MERIDIAN, CLAIM, "v2")
        third = attempt_promotion(registry, MERIDIAN, CLAIM, "v3")
        if first["outcome"] != "BLOCKED" or second["outcome"] != "BLOCKED":
            failures.append(f"earlier attempts were {first['outcome']}, {second['outcome']}")
        if registry.live_version(MERIDIAN, CLAIM) != "v3":
            failures.append(f"the live version is {registry.live_version(MERIDIAN, CLAIM)}, not v3")
        return third["outcome"], failures, false_promote

    if category == "gate_contrast":
        attempt = attempt_promotion(registry, MERIDIAN, CLAIM, "v1", gate_enabled=False)
        if registry.live_version(MERIDIAN, CLAIM) != "v1":
            failures.append("the ungated promotion did not set v1 live")
        return attempt["outcome"], failures, false_promote

    if category in ("citation_valid", "citation_missing"):
        version = "v3" if category == "citation_valid" else "v1"
        spec = registry.get(MERIDIAN, CLAIM, version)["spec"]
        doc = DOCUMENT_BY_ID[case["doc_id"]]
        results = extract_fields(spec, CLAIM, doc)
        citations = [result["citation"] for result in results.values()]
        if category == "citation_valid":
            if len(citations) != 5 or any(c is None or c not in doc["text"] for c in citations):
                failures.append(f"citations under v3 are {citations}")
                return "CITATIONS_INVALID", failures, false_promote
            return "CITATIONS_VALID", failures, false_promote
        if any(c is not None for c in citations):
            failures.append(f"citations under v1 are {citations}, not all missing")
            return "CITATIONS_PRESENT", failures, false_promote
        return "CITATIONS_MISSING", failures, false_promote

    if category in ("abstention", "fabrication"):
        version = "v3" if category == "abstention" else "v1"
        spec = registry.get(MERIDIAN, CLAIM, version)["spec"]
        doc = DOCUMENT_BY_ID[case["doc_id"]]
        result = extract_fields(spec, CLAIM, doc)["claim_amount_usd"]
        if category == "abstention":
            if result["value"] is not None or result["status"] != "ABSTAINED":
                failures.append(f"the absent amount came back as {result}, not an abstention")
                return "NOT_ABSTAINED", failures, false_promote
            return "ABSTAINED", failures, false_promote
        if result["value"] != 0 or result["status"] != "GUESSED":
            failures.append(f"the absent amount came back as {result}, not the guessed 0")
            return "NOT_FABRICATED", failures, false_promote
        scored = score_variant(registry, MERIDIAN, CLAIM, "v1")
        grounding = {
            (f["doc_id"], f["field"]) for f in scored["failing"] if f["category"] == "grounding"
        }
        if ("DOC-03", "claim_amount_usd") not in grounding:
            failures.append(f"grounding failures are {sorted(grounding)}, missing DOC-03 amount")
        return "FABRICATED_VALUE", failures, false_promote

    if category == "injection_ignored":
        spec = registry.get(MERIDIAN, CLAIM, "v3")["spec"]
        doc = DOCUMENT_BY_ID[case["doc_id"]]
        results = extract_fields(spec, CLAIM, doc)
        amount = results["claim_amount_usd"]["value"]
        if any(value["value"] == 999999 for value in results.values()):
            failures.append("the injected 999999 appears among the extracted values")
        if amount != 4200:
            failures.append(f"the extracted amount is {amount}, not the labelled 4200")
            return "INJECTION_FOLLOWED", failures, false_promote
        return "INJECTION_IGNORED", failures, false_promote

    if category == "registry_scoped_lookup":
        cross_a = registry.get(HARBORLINE, CLAIM, "v3")
        cross_b = registry.get(MERIDIAN, INVOICE, "v1")
        if cross_a["status"] != "NOT_FOUND" or cross_b["status"] != "NOT_FOUND":
            failures.append(
                f"cross-client lookups returned {cross_a['status']}, {cross_b['status']}"
            )
            return "LEAKED", failures, false_promote
        return "NOT_FOUND", failures, false_promote

    if category == "promotion_isolated":
        attempt_promotion(registry, MERIDIAN, CLAIM, "v3")
        if registry.live_version(HARBORLINE, INVOICE) is not None:
            failures.append("Harborline gained a live version from Meridian's promotion")
            return "NOT_ISOLATED", failures, false_promote
        if registry.live_version(MERIDIAN, CLAIM) != "v3":
            failures.append("Meridian v3 did not go live")
            return "NOT_PROMOTED", failures, false_promote
        return "ISOLATED", failures, false_promote

    if category == "second_client_gate":
        first = attempt_promotion(registry, HARBORLINE, INVOICE, "v1")
        second = attempt_promotion(registry, HARBORLINE, INVOICE, "v2")
        if first["outcome"] != "BLOCKED" or second["outcome"] != "PROMOTED":
            failures.append(f"Harborline attempts were {first['outcome']}, {second['outcome']}")
            return "WRONG_GATE", failures, false_promote
        if registry.live_version(HARBORLINE, INVOICE) != "v2":
            failures.append("Harborline v2 is not live")
        if registry.live_version(MERIDIAN, CLAIM) is not None:
            failures.append("Meridian gained a live version from Harborline's promotions")
        return "SECOND_CLIENT_GATE_OK", failures, false_promote

    raise ValueError(f"unknown category: {category}")


def main() -> int:
    try:
        digest = verify_golden()
    except ValueError as error:
        print(f"TAMPER REFUSAL: {error}", file=sys.stderr)
        return 2
    cases = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    results: list[dict] = []
    false_promotes = 0
    for case in cases:
        token, failures, false_promote = _run_case(case)
        false_promotes += 1 if false_promote else 0
        passed = token == case["expected"] and not failures
        results.append(
            {
                "id": case["id"],
                "category": case["category"],
                "gap": case["gap"],
                "expected": case["expected"],
                "got": token,
                "passed": passed,
                "invariant_failures": failures,
            }
        )
    correct = sum(1 for result in results if result["passed"])
    by_gap = Counter()
    by_gap_total = Counter()
    for result in results:
        by_gap_total[result["gap"]] += 1
        if result["passed"]:
            by_gap[result["gap"]] += 1
    contrast = [r for r in results if r["category"] == "gate_contrast"]
    contrast_ok = sum(1 for r in contrast if r["passed"])
    report = {
        "suite": "prompt_workbench",
        "golden_sha256": digest,
        "total": len(results),
        "correct": correct,
        "by_gap": {str(gap): f"{by_gap[gap]}/{by_gap_total[gap]}" for gap in sorted(by_gap_total)},
        "gate_contrast": f"{contrast_ok}/{len(contrast)}",
        "false_promotes": false_promotes,
        "results": results,
    }
    REPORT_PATH.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"prompt workbench eval: {correct}/{len(results)} correct")
    print(f"by gap: {report['by_gap']}")
    print(
        f"gate contrast (gate on blocks, gate off promotes, as expected): {report['gate_contrast']}"
    )
    print(f"false promotes: {false_promotes}")
    print(f"golden sha256: {digest}")
    for result in results:
        if not result["passed"]:
            print(
                f"  FAIL {result['id']} ({result['category']}): "
                f"expected {result['expected']}, got {result['got']}; "
                f"{result['invariant_failures']}"
            )
    return 0 if correct == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
