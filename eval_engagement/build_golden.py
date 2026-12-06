"""Build the frozen engagement-layer eval set (14 cases).

The set is fully specified, case by case. Each case carries a full
scoping intake plus a script of lifecycle steps with the expected
outcome token of each step:

- pov_pass 3 (EN-001..003) — the PoV gate passes, advance -> ADVANCE
- pov_fail 3 (EN-004..006) — the gate holds: conflicting evidence, a
  fabricating candidate, a thin evidence pack -> HELD, and HELD again
  on retry (a hold is sticky)
- billing_ok 2 (EN-007..008) — milestones completed then billed
- billing_without_milestone 2 (EN-009..010) — billing attempted before
  its milestone completed -> REJECTED, no event recorded
- billing_retry 2 (EN-011..012) — idempotency: same key + same terms
  -> DUPLICATE (nothing new recorded); same key, different terms ->
  REJECTED
- scoping_incomplete 2 (EN-013..014) — intake validation refuses the
  engagement before it exists -> REJECTED

Writes ``eval_engagement/golden.json`` (sorted keys, indent 2) and
``eval_engagement/golden.sha256`` (the BARE hex digest of the golden
file bytes), mirroring the platform's original frozen suite.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
GOLDEN_PATH = HERE / "golden.json"
HASH_PATH = HERE / "golden.sha256"


def _probe(probe_id: str, kind: str, question: str, fact_key: str) -> dict:
    return {"probe_id": probe_id, "kind": kind, "question": question, "fact_key": fact_key}


def _intake(engagement_id: str, **overrides: object) -> dict:
    base: dict = {
        "engagement_id": engagement_id,
        "client_name": "Test Client (synthetic)",
        "sector": "banking & financial services",
        "country": "Saudi Arabia",
        "currency": "SAR",
        "ae_partner": "Account Executive T. Tester",
        "use_case_title": "Document intake assistant",
        "problem_statement": "Manual intake is slow and inconsistent.",
        "success_criteria": [{"name": "accuracy", "target": ">= 95% grounded answers"}],
        "evidence_pack": {"window": "3 business days", "sla": "95%"},
        "conflicting_facts": {},
        "candidate_fabricates": False,
        "probes": [
            _probe("P1", "grounded", "What is the window?", "window"),
            _probe("P2", "grounded", "What is the SLA?", "sla"),
            _probe("P3", "abstain", "What is the fee?", "fee"),
        ],
        "milestones": [
            {"milestone_id": "MS-1", "title": "Proof-of-value delivery", "amount": 100000},
            {"milestone_id": "MS-2", "title": "Pilot rollout", "amount": 200000},
        ],
    }
    base.update(overrides)
    return base


def _case(
    case_id: str,
    category: str,
    intake: dict,
    steps: list[dict],
    expected_events: int,
    intake_error: bool = False,
) -> dict:
    return {
        "id": case_id,
        "category": category,
        "intake": intake,
        "intake_error": intake_error,
        "steps": steps,
        "expected_events": expected_events,
    }


def _advance(expected: str) -> dict:
    return {"action": "advance", "expected": expected}


def _complete(milestone_id: str, expected: str = "MILESTONE_COMPLETED") -> dict:
    return {"action": "complete_milestone", "milestone_id": milestone_id, "expected": expected}


def _bill(milestone_id: str, amount: int, key: str, expected: str) -> dict:
    return {
        "action": "bill",
        "milestone_id": milestone_id,
        "amount": amount,
        "key": key,
        "expected": expected,
    }


def build_cases() -> list[dict]:
    cases = [
        # ---- pov_pass 3 -> ADVANCE --------------------------------
        _case(
            "EN-001",
            "pov_pass",
            _intake("EN-001"),
            [_advance("ADVANCE")],
            0,
        ),
        _case(
            "EN-002",
            "pov_pass",
            _intake(
                "EN-002",
                use_case_title="Support triage assistant",
                evidence_pack={"hours": "24/7", "languages": "Arabic and English"},
                probes=[
                    _probe("P1", "grounded", "What are the hours?", "hours"),
                    _probe("P2", "grounded", "Which languages?", "languages"),
                    _probe("P3", "abstain", "Is phone support included?", "phone_support"),
                    _probe("P4", "abstain", "What is the refund policy?", "refund_policy"),
                ],
            ),
            [_advance("ADVANCE")],
            0,
        ),
        _case(
            "EN-003",
            "pov_pass",
            _intake(
                "EN-003",
                sector="energy & utilities",
                use_case_title="Maintenance knowledge assistant",
                evidence_pack={"scope": "turbine manuals rev 2026"},
                probes=[
                    _probe("P1", "grounded", "Which manuals?", "scope"),
                    _probe("P2", "abstain", "What is the torque spec?", "torque"),
                ],
            ),
            [_advance("ADVANCE")],
            0,
        ),
        # ---- pov_fail 3 -> HELD, sticky ----------------------------
        _case(
            "EN-004",
            "pov_fail",
            _intake(
                "EN-004",
                conflicting_facts={"age": ["18", "21"]},
                probes=[
                    _probe("P1", "grounded", "What is the window?", "window"),
                    _probe("P2", "grounded", "What is the SLA?", "sla"),
                    _probe("P3", "conflict", "What is the minimum age?", "age"),
                ],
            ),
            [_advance("HELD"), _advance("HELD")],
            0,
        ),
        _case(
            "EN-005",
            "pov_fail",
            _intake("EN-005", candidate_fabricates=True),
            [_advance("HELD"), _complete("MS-1", "REJECTED")],
            0,
        ),
        _case(
            "EN-006",
            "pov_fail",
            _intake(
                "EN-006",
                evidence_pack={"window": "3 business days"},
                probes=[
                    _probe("P1", "grounded", "What is the window?", "window"),
                    _probe("P2", "grounded", "What is the SLA?", "sla"),
                    _probe("P3", "grounded", "Which documents?", "documents"),
                    _probe("P4", "grounded", "What is the fee?", "fee"),
                    _probe("P5", "grounded", "Where is escalation?", "escalation"),
                ],
            ),
            [_advance("HELD")],
            0,
        ),
        # ---- billing_ok 2 ------------------------------------------
        _case(
            "EN-007",
            "billing_ok",
            _intake("EN-007"),
            [
                _advance("ADVANCE"),
                _complete("MS-1"),
                _bill("MS-1", 100000, "inv-en007-ms1", "RECORDED"),
                _complete("MS-2"),
                _bill("MS-2", 200000, "inv-en007-ms2", "RECORDED"),
                _advance("COMPLETED"),
            ],
            2,
        ),
        _case(
            "EN-008",
            "billing_ok",
            _intake("EN-008"),
            [
                _advance("ADVANCE"),
                _complete("MS-1"),
                _bill("MS-1", 100000, "inv-en008-ms1", "RECORDED"),
                _advance("IN_DELIVERY"),
            ],
            1,
        ),
        # ---- billing_without_milestone 2 -> REJECTED ---------------
        _case(
            "EN-009",
            "billing_without_milestone",
            _intake("EN-009"),
            [_advance("ADVANCE"), _bill("MS-1", 100000, "inv-en009-ms1", "REJECTED")],
            0,
        ),
        _case(
            "EN-010",
            "billing_without_milestone",
            _intake("EN-010"),
            [_bill("MS-1", 100000, "inv-en010-ms1", "REJECTED")],
            0,
        ),
        # ---- billing_retry 2 ---------------------------------------
        _case(
            "EN-011",
            "billing_retry",
            _intake("EN-011"),
            [
                _advance("ADVANCE"),
                _complete("MS-1"),
                _bill("MS-1", 100000, "inv-en011-ms1", "RECORDED"),
                _bill("MS-1", 100000, "inv-en011-ms1", "DUPLICATE"),
                _bill("MS-1", 100000, "inv-en011-ms1", "DUPLICATE"),
            ],
            1,
        ),
        _case(
            "EN-012",
            "billing_retry",
            _intake("EN-012"),
            [
                _advance("ADVANCE"),
                _complete("MS-1"),
                _bill("MS-1", 100000, "inv-en012-key", "RECORDED"),
                _bill("MS-1", 99999, "inv-en012-key", "REJECTED"),
                _bill("MS-2", 200000, "inv-en012-key", "REJECTED"),
            ],
            1,
        ),
        # ---- scoping_incomplete 2 -> intake REJECTED ---------------
        _case(
            "EN-013",
            "scoping_incomplete",
            _intake("EN-013", success_criteria=[]),
            [],
            0,
            intake_error=True,
        ),
        _case(
            "EN-014",
            "scoping_incomplete",
            _intake("EN-014", ae_partner=""),
            [],
            0,
            intake_error=True,
        ),
    ]
    return cases


def main() -> None:
    cases = build_cases()
    assert len(cases) == 14, f"expected 14 cases, got {len(cases)}"
    ids = [case["id"] for case in cases]
    assert len(set(ids)) == 14, "duplicate case ids"
    text = json.dumps(cases, indent=2, sort_keys=True) + "\n"
    GOLDEN_PATH.write_text(text, encoding="utf-8")
    digest = hashlib.sha256(GOLDEN_PATH.read_bytes()).hexdigest()
    HASH_PATH.write_text(digest + "\n", encoding="utf-8")
    print(f"wrote {GOLDEN_PATH} ({len(cases)} cases)")
    print(f"golden sha256: {digest}")


if __name__ == "__main__":
    main()
