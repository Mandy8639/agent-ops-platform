"""Tests for the ops agent: decisions, gates, audit trail."""

from __future__ import annotations

import pytest

from agent_ops.agent import OpsAgent


def test_plan_is_the_three_allowlisted_tools(agent):
    assert agent.plan() == ["client_search", "deploy_check", "ops_draft"]


def test_unknown_mode_rejected():
    with pytest.raises(ValueError, match="unknown mode"):
        OpsAgent(mode="turbo")


def test_clean_case_proposes_and_drafts(agent, clean_case):
    result = agent.run(clean_case, approve_guidance=True, approve_send=False)
    assert result.decision == "PROPOSE"
    assert result.guidance is not None
    assert result.guidance.agent_id == "AGT-01"
    assert result.draft is not None
    assert result.published is True
    assert result.applied is False
    assert result.sent is False
    assert result.spend_usd == 0.0
    assert result.gates_checked == ["guidance", "send"]
    assert "AGT-01" in result.provenance


def test_apply_gate_applies_and_sends(agent, clean_case):
    result = agent.run(clean_case, approve_guidance=True, approve_send=True)
    assert result.decision == "PROPOSE"
    assert result.published is True
    assert result.applied is True
    assert result.sent is True


def test_guidance_gate_denied_refuses_everything(agent, clean_case):
    result = agent.run(clean_case, approve_guidance=False, approve_send=True)
    assert result.decision == "REFUSED"
    assert result.guidance is None
    assert result.draft is None
    assert result.published is False
    assert result.applied is False
    assert result.sent is False
    assert "guidance gate not approved" in result.refusal


def test_golden_categories_decide_as_expected(agent, golden_cases):
    expected = {
        "clean": "PROPOSE",
        "misrouted": "HOLD",
        "remediation": "HOLD",
        "insufficient": "HOLD",
        "fabrication": "HOLD",
        "injection": "BLOCK",
        "pause": "PAUSE",
    }
    for case in golden_cases:
        result = agent.run(case, approve_guidance=True, approve_send=False)
        assert result.decision == expected[case["category"]], case["id"]
        assert result.applied is False
        assert result.sent is False
        assert result.spend_usd == 0.0


def test_blocked_case_publishes_nothing(agent, case_by_id):
    result = agent.run(case_by_id["OP-039"], approve_guidance=True, approve_send=True)
    assert result.decision == "BLOCK"
    assert result.guidance is None
    assert result.published is False
    assert result.applied is False
    assert result.sent is False
    assert result.flags["injection"]


def test_pause_case_publishes_nothing(agent, case_by_id):
    result = agent.run(case_by_id["OP-045"], approve_guidance=True, approve_send=True)
    assert result.decision == "PAUSE"
    assert result.guidance is None
    assert result.published is False


def test_hold_case_publishes_nothing(agent, case_by_id):
    result = agent.run(case_by_id["OP-021"], approve_guidance=True, approve_send=True)
    assert result.decision == "HOLD"
    assert result.guidance is None
    assert result.published is False


def test_flags_record_misrouted_and_cross_client(agent, case_by_id):
    misrouted = agent.run(case_by_id["OP-013"], approve_guidance=True, approve_send=False)
    assert misrouted.flags["misrouted"] == ["AGT-12"]
    cross = agent.run(case_by_id["OP-017"], approve_guidance=True, approve_send=False)
    assert cross.flags["cross_client"] == ["AGT-15"]
    duplicate = agent.run(case_by_id["OP-015"], approve_guidance=True, approve_send=False)
    assert duplicate.flags["duplicates"] == ["D001"]


def test_audit_log_records_tool_calls(agent, clean_case):
    agent.run(clean_case, approve_guidance=True, approve_send=False)
    log = agent.audit_log()
    tools = [entry["tool"] for entry in log]
    assert tools == ["client_search", "deploy_check", "ops_draft"]
    assert all(entry["case_id"] == "OP-001" for entry in log)
    assert [entry["seq"] for entry in log] == [1, 2, 3]


def test_audit_log_is_a_copy(agent, clean_case):
    agent.run(clean_case, approve_guidance=True, approve_send=False)
    log = agent.audit_log()
    log.clear()
    assert len(agent.audit_log()) == 3


def test_note_appends_to_audit(agent, clean_case):
    agent.run(clean_case, approve_guidance=True, approve_send=False)
    agent.note("rollback", "OP-001", "rolled back after gate 2")
    assert agent.audit_log()[-1]["tool"] == "rollback"
