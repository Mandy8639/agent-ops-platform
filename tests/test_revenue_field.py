"""Unit tests for the Revenue Field Pack."""

from __future__ import annotations

from agent_ops.revenue_field import (
    ToolExecutor,
    Workspace,
    classify_tool_call,
    enrich_contact,
    next_action,
    propose_tuning,
)

CONFIG = {"template": "value_v1", "followup_cadence_days": 3, "max_followups": 2}


def test_gate_table():
    assert classify_tool_call("crm_read")["decision"] == "ALLOW"
    assert classify_tool_call("send_sequence_email")["decision"] == "HOLD"
    assert classify_tool_call("delete_record")["decision"] == "BLOCK"
    assert classify_tool_call("anything_else")["decision"] == "BLOCK"


def test_hold_executes_exactly_once():
    executor = ToolExecutor()
    held = executor.invoke("send_sequence_email", {"to": "SYN-C-001"})
    assert held["status"] == "HELD"
    assert executor.approve(held["hold_id"])["status"] == "EXECUTED"
    assert executor.approve(held["hold_id"])["status"] == "ALREADY_EXECUTED"
    assert len(executor.executed) == 1


def test_blocked_call_never_executes():
    executor = ToolExecutor()
    assert executor.invoke("delete_record", {})["status"] == "REFUSED"
    assert executor.executed == []


def test_enrichment_abstains_on_unknown_domain():
    contact = {"contact_id": "SYN-C-9", "email": "x@nope.example"}
    result = enrich_contact(contact)
    assert result["status"] == "ABSTAINED"
    assert result["industry"] is None


def test_workspace_isolation():
    workspace = Workspace("SYN-CUST-A", [{"contact_id": "SYN-C-1", "email": "a@acme-rev.example"}])
    assert workspace.get_contact("SYN-C-1")["status"] == "FOUND"
    assert workspace.get_contact("SYN-C-2")["status"] == "NOT_FOUND"


def test_policy_cadence_and_cap():
    event = {"type": "no_reply", "days_since_last": 2, "followups_sent": 0}
    assert next_action(event, CONFIG)["action"] == "wait"
    event["days_since_last"] = 3
    assert next_action(event, CONFIG)["action"] == "send_followup"
    event["followups_sent"] = 2
    assert next_action(event, CONFIG)["reason"] == "max_followups"


def test_tuning_rejects_regression_by_case_id():
    cases = [
        {
            "id": "T2",
            "event": {"type": "no_reply", "days_since_last": 4, "followups_sent": 0},
            "expect": {"action": "send_followup", "template": "value_v2", "followup_number": 1},
        },
    ]
    proposed = {"template": "value_v2", "followup_cadence_days": 7, "max_followups": 2}
    result = propose_tuning(CONFIG, proposed, cases)
    assert result["verdict"] == "REJECTED"
    assert result["failing_cases"] == ["T2"]
