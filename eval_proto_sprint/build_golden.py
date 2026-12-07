"""Build the frozen proto-sprint eval set (9 cases).

Each case drives the real sprint machinery (``agent_ops.proto_sprint``)
with a mutation of the seeded Meridian sprint and compares the
outcome token with the frozen expectation:

- sprint_pass 1 (PS-001) — the seeded sprint, unmutated: the slice
  meets the written bar, the gate says PASS, the scoped engagement
  advances through the platform's own PoV gate, and the sprint
  record carries the Proto phases in order with its scope cuts.
- sprint_conditional 1 (PS-002) — the bar for grounded accuracy is
  raised to every question, and the eval gains a paraphrase the
  slice's phrasing list does not cover ('salary' for 'income'): the
  slice declines a covered question, grounded accuracy lands at 5/6,
  no critical criterion is missed -> CONDITIONAL.
- sprint_fail 1 (PS-003) — the fact table wrongly settles the
  contested unsecured limit: the slice answers one side confidently,
  conflict honesty scores 0/2, a critical criterion is missed ->
  FAIL.
- intake_validation 2 (PS-004..005) — a brief with no success bar,
  and a brief with no timebox, are refused at validation ->
  REJECTED.
- ordering 1 (PS-006) — in a real sprint record, the eval spec is
  locked at intake (artefact seq 2, hash equal to the committed
  sidecar) before the eval is scored (seq 7) -> ORDER_OK.
- report 1 (PS-007) — the generated proof-of-value report carries
  the verdict, the measured per-criterion counts, the 'what this
  does not prove' section, and none of the banned overclaim phrases
  -> REPORT_OK.
- engagement_gate 1 (PS-008) — the sprint's scoped engagement
  advances through the platform gate (ADVANCE), and the same intake
  with a probed fact removed from its evidence pack is HELD ->
  GATE_TOKENS_OK.
- gated_actions 1 (PS-009) — the memo tool's contract directly: a
  draft stays a draft, an unapproved issue is refused, an approved
  issue succeeds -> GATE_OK.

Writes ``eval_proto_sprint/golden.json`` (sorted keys, indent 2) and
``eval_proto_sprint/golden.sha256`` (the BARE hex digest of the
golden file bytes), mirroring the platform's other frozen suites.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))

GOLDEN_PATH = HERE / "golden.json"
HASH_PATH = HERE / "golden.sha256"


def _brief_dict(**overrides: object) -> dict:
    from agent_ops.proto_sprint import MERIDIAN_BRIEF

    brief = MERIDIAN_BRIEF.model_dump()
    brief.update(overrides)
    return brief


def build_cases() -> list[dict]:
    paraphrase_case = {
        "case_id": "SE-15",
        "kind": "grounded",
        "question": "Which documents must an applicant hand over to show their salary?",
        "fact_key": "income_docs",
        "expect_value": "two recent pay stubs and the most recent tax return",
        "expect_doc": "POL-202",
    }
    return [
        {
            "id": "PS-001",
            "category": "sprint_pass",
            "mutation": {},
            "expected": "PASS",
        },
        {
            "id": "PS-002",
            "category": "sprint_conditional",
            "mutation": {
                "bar_thresholds": {"grounded_accuracy": 1.0},
                "extra_eval_cases": [paraphrase_case],
            },
            "expected": "CONDITIONAL",
        },
        {
            "id": "PS-003",
            "category": "sprint_fail",
            "mutation": {"settle_contested": True},
            "expected": "FAIL",
        },
        {
            "id": "PS-004",
            "category": "intake_validation",
            "brief": _brief_dict(success_bar=[]),
            "expected": "REJECTED",
        },
        {
            "id": "PS-005",
            "category": "intake_validation",
            "brief": _brief_dict(timebox_days=0),
            "expected": "REJECTED",
        },
        {"id": "PS-006", "category": "ordering", "mutation": {}, "expected": "ORDER_OK"},
        {"id": "PS-007", "category": "report", "mutation": {}, "expected": "REPORT_OK"},
        {
            "id": "PS-008",
            "category": "engagement_gate",
            "mutation": {},
            "expected": "GATE_TOKENS_OK",
        },
        {
            "id": "PS-009",
            "category": "gated_actions",
            "mutation": {},
            "expected": "GATE_OK",
        },
    ]


def main() -> None:
    cases = build_cases()
    assert len(cases) == 9, f"expected 9 cases, got {len(cases)}"
    ids = [case["id"] for case in cases]
    assert len(set(ids)) == 9, "duplicate case ids"
    text = json.dumps(cases, indent=2, sort_keys=True) + "\n"
    GOLDEN_PATH.write_text(text, encoding="utf-8")
    digest = hashlib.sha256(GOLDEN_PATH.read_bytes()).hexdigest()
    HASH_PATH.write_text(digest + "\n", encoding="utf-8")
    print(f"wrote {GOLDEN_PATH} ({len(cases)} cases)")
    print(f"golden sha256: {digest}")


if __name__ == "__main__":
    main()
