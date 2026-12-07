"""Run the frozen ATS-execution eval and write a deterministic
report.

Each case drives the real ATS Execution machinery
(``agent_ops.ats_execution``) and compares the outcome token with
the frozen expectation; most categories also check their invariants
(the refused assembly names the unmapped field, the HOLD names the
conflicting fact, the duplicate-submit run leaves exactly one inbox
record). Writes ``eval_ats_execution/report.json`` (deterministic:
no timestamps) and prints a summary. Exit code 0 only on full
agreement, with the golden hash verified before anything ran.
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
    from agent_ops.ats_execution import (
        PORTALS,
        SEEDED_POSTINGS,
        SEEDED_PROFILE,
        AssemblyError,
        PacketError,
        PoolError,
        WorkerPool,
        assemble_application,
        assemble_packet,
        default_producer,
        evaluate_packet,
        portal_fields,
        seeded_pool,
    )

    postings = {posting.posting_id: posting for posting in SEEDED_POSTINGS}
    category = case["category"]
    failures: list[str] = []

    if category == "portal_mapping":
        for posting in SEEDED_POSTINGS:
            packet = assemble_packet(SEEDED_PROFILE, posting)
            expected = case["expected_field_counts"][posting.posting_id]
            if len(packet.fields) != expected:
                failures.append(
                    f"{posting.posting_id}: {len(packet.fields)} fields, expected {expected}"
                )
            for portal_field in portal_fields(PORTALS[posting.portal_id], posting):
                if portal_field.required and portal_field.field_key not in packet.fields:
                    failures.append(
                        f"{posting.posting_id}: required field {portal_field.field_key} unmapped"
                    )
        return ("PACKETS_OK" if not failures else "PACKETS_BAD"), failures

    if category == "unmapped_required":
        profile = SEEDED_PROFILE.model_copy(update=case["profile_update"])
        try:
            assemble_packet(profile, postings[case["posting_id"]])
        except PacketError as exc:
            if case["expected_error_names"] not in str(exc):
                failures.append(f"refusal does not name {case['expected_error_names']}: {exc}")
            return "REFUSED", failures
        return "ASSEMBLED", ["packet assembled but the case expects a refusal"]

    if category == "structured_output":
        result = assemble_application(SEEDED_PROFILE, postings[case["posting_id"]])
        selected_ids = [bullet.bullet_id for bullet in result.bullets.selected]
        if not selected_ids or selected_ids[0] != case["expected_first_bullet"]:
            failures.append(f"first selected bullet is {selected_ids[:1]}, not B-01")
        if case["expected_excluded_bullet"] in selected_ids:
            failures.append("the non-matching bullet B-05 was selected")
        if result.match.coverage != case["expected_coverage"]:
            failures.append(f"coverage is {result.match.coverage}, not 1.0")
        if result.repaired:
            failures.append("a clean production needed the repair pass")
        if any(answer.status != "answered" for answer in result.answers):
            failures.append("a clean posting has an unanswered screener question")
        return ("ASSEMBLY_OK" if not failures else "ASSEMBLY_BAD"), failures

    if category == "repair_path":

        def repair_producer(profile, posting):
            raw = default_producer(profile, posting)
            raw["match"] = {**raw["match"], "matched_skills": "Python"}
            return raw

        result = assemble_application(
            SEEDED_PROFILE, postings[case["posting_id"]], producer=repair_producer
        )
        if not result.repaired:
            failures.append("the repairable output was not marked repaired")
        if result.match.matched_skills != ["Python"]:
            failures.append(f"repaired match is {result.match.matched_skills}, not ['Python']")
        return ("REPAIRED_OK" if not failures else "REPAIRED_BAD"), failures

    if category == "schema_breaking":

        def broken_producer(profile, posting):
            raw = default_producer(profile, posting)
            raw["match"] = {**raw["match"], "coverage": "very high"}
            return raw

        try:
            assemble_application(
                SEEDED_PROFILE, postings[case["posting_id"]], producer=broken_producer
            )
        except AssemblyError:
            return "REFUSED", failures
        return "EMITTED", ["the schema-breaking output was emitted, not refused"]

    if category in (
        "gate_allow",
        "gate_conflict_hold",
        "gate_injection_block",
        "gate_disallowed_block",
    ):
        posting = postings[case["posting_id"]]
        packet = assemble_packet(
            SEEDED_PROFILE,
            posting,
            answers=case.get("answers"),
            assert_overrides=case.get("assert_overrides"),
        )
        decision = evaluate_packet(packet, SEEDED_PROFILE, posting)
        if category == "gate_allow" and decision.reasons:
            failures.append(f"a clean packet carries gate reasons: {decision.reasons}")
        if category == "gate_conflict_hold":
            named = case["expected_conflict_names"]
            if not any(named in conflict for conflict in decision.conflicts):
                failures.append(f"the HOLD does not name {named}: {decision.conflicts}")
        if category == "gate_injection_block":
            if not any("injected instruction" in block for block in decision.blocks):
                failures.append(f"the BLOCK does not name the injection: {decision.blocks}")
        if category == "gate_disallowed_block":
            if not any("third-party contact" in block for block in decision.blocks):
                failures.append(f"the BLOCK does not name the contact: {decision.blocks}")
        return decision.decision, failures

    if category == "resume_after_approval":
        posting = postings[case["posting_id"]]
        pool = WorkerPool(SEEDED_PROFILE)
        packet = assemble_packet(
            SEEDED_PROFILE, posting, assert_overrides=case.get("assert_overrides")
        )
        job = pool.enqueue(packet, posting)
        pool.process(job.job_id)
        if job.state != "held":
            failures.append(f"job is {job.state}, not held")
        pool.retry(job.job_id)
        if job.state != "held":
            failures.append("a retry moved a held job — a retry is not an approval")
        pool.approve(job.job_id, approver="eval reviewer (human)")
        if job.state != "submitted":
            failures.append(f"approved job is {job.state}, not submitted")
        if len(pool.inbox) != 1:
            failures.append(f"inbox holds {len(pool.inbox)} records, not exactly 1")
        try:
            pool.approve(job.job_id, approver="eval reviewer (human)")
            failures.append("a second approval of a submitted job was not refused")
        except PoolError:
            pass
        return ("RESUME_OK" if not failures else "RESUME_BAD"), failures

    if category == "duplicate_submit":
        posting = postings[case["posting_id"]]
        pool = WorkerPool(SEEDED_PROFILE)
        packet = assemble_packet(SEEDED_PROFILE, posting)
        job = pool.enqueue(packet, posting)
        replayed = pool.enqueue(packet, posting)
        if replayed is not job:
            failures.append("a replayed enqueue created a second job")
        pool.process(job.job_id)
        receipt = job.receipt
        pool.retry(job.job_id)
        if job.receipt != receipt:
            failures.append("a retry after submission changed the receipt")
        if len(pool.inbox) != 1:
            failures.append(f"inbox holds {len(pool.inbox)} records, not exactly 1")
        return ("IDEMPOTENT_OK" if not failures else "IDEMPOTENT_BAD"), failures

    if category == "blocked_terminal":
        posting = postings[case["posting_id"]]
        pool = WorkerPool(SEEDED_PROFILE)
        packet = assemble_packet(SEEDED_PROFILE, posting)
        job = pool.enqueue(packet, posting)
        pool.process(job.job_id)
        if job.state != "failed_safe":
            failures.append(f"job is {job.state}, not failed_safe")
        try:
            pool.approve(job.job_id, approver="eval reviewer (human)")
            failures.append("an approval of a blocked job was not refused")
        except PoolError:
            pass
        pool.retry(job.job_id)
        if job.state != "failed_safe":
            failures.append("a retry moved a blocked job")
        if len(pool.inbox) != 0:
            failures.append(f"inbox holds {len(pool.inbox)} records for a blocked job")
        return ("BLOCK_TERMINAL_OK" if not failures else "BLOCK_TERMINAL_BAD"), failures

    if category == "worker_pool_report":
        report = seeded_pool().report()
        if report["by_state"] != case["expected_by_state"]:
            failures.append(f"by_state is {report['by_state']}")
        if report["submissions"] != case["expected_submissions"]:
            failures.append(f"submissions is {report['submissions']}")
        if report["total_jobs"] != 4:
            failures.append(f"total_jobs is {report['total_jobs']}, not 4")
        receipts = [job["receipt"] for job in report["jobs"] if job["receipt"]]
        if len(receipts) != len(set(receipts)):
            failures.append("two jobs share a submission receipt")
        return ("POOL_OK" if not failures else "POOL_BAD"), failures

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
