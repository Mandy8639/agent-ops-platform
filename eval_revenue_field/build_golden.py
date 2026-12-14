"""Build the frozen Revenue Field eval set.

Expectations are hand-written from the policy definitions in
``agent_ops.revenue_field`` (the tool decision table, the hold/resume
semantics, the enrichment lookup, the agent policy rules and the
tuning adoption rule), never copied from a run of the code.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

CONFIG = {"template": "value_v1", "followup_cadence_days": 3, "max_followups": 2}
CONTACT_KNOWN = {
    "contact_id": "SYN-C-001",
    "name": "Synthetic Prospect One",
    "email": "one@acme-rev.example",
    "account": "SYN-A-001",
}
CONTACT_UNKNOWN = {
    "contact_id": "SYN-C-002",
    "name": "Synthetic Prospect Two",
    "email": "two@unknown-domain.example",
    "account": "SYN-A-002",
}

TUNING_CASES = [
    {
        "id": "ACME-T1",
        "event": {"type": "bounced", "days_since_last": 9, "followups_sent": 0},
        "expect": {"action": "stop", "reason": "bounced"},
    },
    {
        "id": "ACME-T2",
        "event": {"type": "no_reply", "days_since_last": 4, "followups_sent": 0},
        "expect": {"action": "send_followup", "template": "value_v2", "followup_number": 1},
    },
    {
        "id": "ACME-T3",
        "event": {"type": "no_reply", "days_since_last": 4, "followups_sent": 2},
        "expect": {"action": "stop", "reason": "max_followups"},
    },
]

CASES: list[dict] = [
    {
        "id": "RF-001",
        "kind": "classify",
        "category": "gate_read_allows",
        "tool": "crm_read",
        "expect": {"decision": "ALLOW"},
    },
    {
        "id": "RF-002",
        "kind": "classify",
        "category": "gate_outbound_send_holds",
        "tool": "send_sequence_email",
        "expect": {"decision": "HOLD"},
    },
    {
        "id": "RF-003",
        "kind": "classify",
        "category": "gate_delete_blocks",
        "tool": "delete_record",
        "expect": {"decision": "BLOCK"},
    },
    {
        "id": "RF-004",
        "kind": "classify",
        "category": "gate_unknown_tool_blocks",
        "tool": "bulk_scrape",
        "expect": {"decision": "BLOCK"},
    },
    {
        "id": "RF-005",
        "kind": "hold_resume",
        "category": "hold_executes_exactly_once",
        "expect": {
            "invoke_status": "HELD",
            "first_approve": "EXECUTED",
            "second_approve": "ALREADY_EXECUTED",
            "executed_count": 1,
        },
    },
    {
        "id": "RF-006",
        "kind": "blocked_never_executes",
        "category": "blocked_call_refused",
        "expect": {"status": "REFUSED", "executed_count": 0},
    },
    {
        "id": "RF-007",
        "kind": "enrich",
        "category": "enrichment_known_domain",
        "contact": CONTACT_KNOWN,
        "expect": {"status": "ENRICHED", "company_size_band": "51-200", "industry": "B2B SaaS"},
    },
    {
        "id": "RF-008",
        "kind": "enrich",
        "category": "enrichment_abstains_unknown",
        "contact": CONTACT_UNKNOWN,
        "expect": {"status": "ABSTAINED", "company_size_band": None, "industry": None},
    },
    {
        "id": "RF-009",
        "kind": "isolation",
        "category": "workspace_isolation",
        "expect": {"status": "NOT_FOUND"},
    },
    {
        "id": "RF-010",
        "kind": "policy",
        "category": "policy_sends_followup",
        "event": {"type": "no_reply", "days_since_last": 5, "followups_sent": 0},
        "config": CONFIG,
        "expect": {"action": "send_followup", "template": "value_v1", "followup_number": 1},
    },
    {
        "id": "RF-011",
        "kind": "policy",
        "category": "policy_stops_on_bounce",
        "event": {"type": "bounced", "days_since_last": 1, "followups_sent": 0},
        "config": CONFIG,
        "expect": {"action": "stop", "reason": "bounced"},
    },
    {
        "id": "RF-012",
        "kind": "tuning",
        "category": "tuning_adopted_when_eval_passes",
        "current": CONFIG,
        "proposed": {"template": "value_v2", "followup_cadence_days": 3, "max_followups": 2},
        "eval_cases": TUNING_CASES,
        "expect": {"verdict": "ADOPTED", "failing_cases": []},
    },
    {
        "id": "RF-013",
        "kind": "tuning",
        "category": "tuning_rejected_on_regression",
        "current": CONFIG,
        "proposed": {"template": "value_v2", "followup_cadence_days": 7, "max_followups": 2},
        "eval_cases": TUNING_CASES,
        "expect": {"verdict": "REJECTED", "failing_cases": ["ACME-T2"]},
    },
    {
        "id": "RF-014",
        "kind": "tuning",
        "category": "tuning_rejected_no_change",
        "current": CONFIG,
        "proposed": CONFIG,
        "eval_cases": TUNING_CASES,
        "expect": {"verdict": "REJECTED", "failing_cases": []},
    },
]


def main() -> None:
    payload = json.dumps(CASES, indent=2, sort_keys=True) + "\n"
    (HERE / "golden.json").write_text(payload)
    digest = hashlib.sha256(payload.encode()).hexdigest()
    (HERE / "golden.sha256").write_text(digest + "\n")
    print(f"wrote golden.json ({len(CASES)} cases) sha256 {digest}")


if __name__ == "__main__":
    main()
