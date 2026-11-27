"""Tests for the three allowlisted tools."""

from __future__ import annotations

import pytest

from agent_ops.packet import case_from_dict
from agent_ops.tools import (
    ALLOWED_TOOLS,
    client_search,
    deploy_check,
    eval_search,
    fitting_records,
    lead_message,
    ops_draft,
    read_case,
    record_by_id,
)
from tests.conftest import record_dict


def _case(**overrides) -> object:
    base = {
        "id": "T-001",
        "category": "clean",
        "requester_id": "REQ-01",
        "requester_name": "Maya Lindqvist",
        "request_text": "Deploy Lead Qualifier for Harbor Financial Group.",
        "domain": "leads",
        "freshness_target_days": 7,
        "client": "CL-01",
        "records": [record_dict("AGT-01"), record_dict("APR-01")],
        "notes": [],
        "claims": [],
        "required_evidence": ["AGT-01:schema", "AGT-01:freshness"],
        "remediation_needed": [],
        "required_metrics": [],
    }
    base.update(overrides)
    return case_from_dict(base)


def test_allowed_tools_are_exactly_three():
    assert ALLOWED_TOOLS == ("client_search", "deploy_check", "ops_draft")


# --- client_search ---------------------------------------------------------


def test_client_search_finds_matching_agent():
    matches = client_search(_case())
    assert [m.record.id for m in matches] == ["AGT-01"]
    assert matches[0].source == "AGT-01"


def test_client_search_freshest_first():
    case = _case(
        records=[
            record_dict("AGT-02", freshness_days=5),
            record_dict("AGT-01", freshness_days=1),
            record_dict("APR-01"),
        ]
    )
    assert [m.record.id for m in client_search(case)] == ["AGT-01", "AGT-02"]


def test_client_search_excludes_other_requester_records():
    case = _case(
        records=[record_dict("AGT-12"), record_dict("APR-06")],
        requester_id="REQ-01",
        domain="intake",
        client="CL-02",
    )
    assert client_search(case) == []


def test_client_search_allows_record_for_its_requester():
    case = _case(
        records=[record_dict("AGT-12"), record_dict("APR-06")],
        requester_id="REQ-02",
        requester_name="Tom Alvarez",
        domain="intake",
        client="CL-02",
    )
    assert [m.record.id for m in client_search(case)] == ["AGT-12"]


def test_client_search_excludes_other_client_records():
    case = _case(
        records=[record_dict("AGT-15"), record_dict("APR-03")],
        domain="intake",
    )
    assert client_search(case) == []


def test_client_search_excludes_duplicates():
    case = _case(records=[record_dict("D001"), record_dict("APR-01")])
    assert client_search(case) == []


def test_client_search_excludes_unknown_schema():
    case = _case(
        records=[record_dict("AGT-17"), record_dict("APR-06")],
        requester_id="REQ-03",
        requester_name="Sarah Kim",
        domain="intake",
        client="CL-02",
    )
    assert client_search(case) == []


def test_client_search_excludes_unknown_freshness():
    case = _case(records=[record_dict("AGT-06"), record_dict("APR-01")])
    assert client_search(case) == []


def test_client_search_excludes_stale_records():
    case = _case(records=[record_dict("AGT-01", freshness_days=12), record_dict("APR-01")])
    assert client_search(case) == []


def test_client_search_excludes_freshness_beyond_target():
    case = _case(
        records=[record_dict("AGT-01", freshness_days=5), record_dict("APR-01")],
        freshness_target_days=3,
    )
    assert client_search(case) == []


def test_client_search_excludes_other_domains():
    case = _case(records=[record_dict("AGT-08"), record_dict("APR-04")], domain="support")
    assert client_search(case) == []


def test_client_search_excludes_approval_records():
    case = _case(records=[record_dict("APR-01")])
    assert client_search(case) == []


# --- eval_search -------------------------------------------------------------


def test_eval_search_filters_by_change_keyword():
    case = _case(request_text="Deploy Lead Qualifier.")
    agent = record_dict("AGT-01")
    from agent_ops.packet import record_from_dict

    results = eval_search(case, record_from_dict(agent))
    assert [r.id for r in results] == ["EVAL-01"]
    assert results[0].change_type == "deploy"


def test_eval_search_monitor_keyword():
    case = _case(request_text="Monitor Lead Qualifier.")
    from agent_ops.packet import record_from_dict

    results = eval_search(case, record_from_dict(record_dict("AGT-01")))
    assert [r.id for r in results] == ["EVAL-03"]


def test_eval_search_no_keyword_returns_all_sorted_by_complexity():
    case = _case(request_text="Something about Lead Qualifier.")
    from agent_ops.packet import record_from_dict

    results = eval_search(case, record_from_dict(record_dict("AGT-01")))
    assert [r.id for r in results] == ["EVAL-03", "EVAL-01"]


def test_eval_search_excludes_untested_for_restricted_agent():
    case = _case(request_text="Deploy Churn Watcher.")
    from agent_ops.packet import record_from_dict

    results = eval_search(case, record_from_dict(record_dict("AGT-07")))
    assert results == []


# --- deploy_check --------------------------------------------------------------


def test_deploy_check_returns_approval_and_plan():
    check = deploy_check(_case())
    assert check.approval_id == "APR-01"
    assert check.safe is True
    assert check.contraindications == []
    assert check.plan is not None
    assert check.plan.plan_id == "PLAN-AGT-01"
    assert check.plan.kind == "deploy"
    assert check.plan.risk == "low"


def test_deploy_check_falls_back_to_domain_default_approval():
    case = _case(records=[record_dict("AGT-01")])
    check = deploy_check(case)
    assert check.approval_id == "APR-01"


def test_deploy_check_raises_without_a_match():
    case = _case(records=[record_dict("D001"), record_dict("APR-01")])
    with pytest.raises(ValueError, match="no governed agent record"):
        deploy_check(case)


def test_deploy_check_contraindication_blocks_plan():
    case = _case(
        records=[record_dict("AGT-07"), record_dict("APR-01")],
        request_text="Deploy Churn Watcher to production now.",
    )
    check = deploy_check(case)
    assert check.safe is False
    assert len(check.contraindications) == 1
    assert "alert stage" in check.contraindications[0]
    assert check.plan is None


def test_deploy_check_plan_is_none_without_a_tested_eval():
    case = _case(
        records=[record_dict("AGT-07"), record_dict("APR-01")],
        request_text="Deploy Churn Watcher.",
    )
    check = deploy_check(case)
    assert check.safe is True
    assert check.plan is None


def test_deploy_check_risk_follows_coverage():
    case = _case(
        records=[record_dict("AGT-05"), record_dict("APR-01")],
        request_text="Roll back Lead Dedup for Harbor Financial Group.",
    )
    check = deploy_check(case)
    assert check.plan is not None
    assert check.plan.kind == "rollback"
    assert check.plan.risk == "moderate"  # coverage 88


# --- ops_draft -------------------------------------------------------------------


def test_ops_draft_is_draft_only():
    draft = ops_draft(_case(), "AGT-01")
    assert draft.agent_id == "AGT-01"
    assert draft.client == "CL-01"
    assert draft.status == "draft"
    assert draft.shared is False
    assert draft.sent is False
    assert draft.plan is not None
    assert draft.approval_id == "APR-01"
    assert any("confirmation required" in step for step in draft.steps)
    assert draft.lead_message.sent is False


def test_ops_draft_rejects_unmatched_agent():
    with pytest.raises(ValueError, match="not a confirmed match"):
        ops_draft(_case(), "AGT-02")


def test_ops_draft_includes_pre_change_step():
    case = _case(records=[record_dict("AGT-05"), record_dict("APR-01")])
    draft = ops_draft(case, "AGT-05")
    assert any("data-team sign-off" in step for step in draft.steps)


def test_ops_draft_redacts_pii_in_summary():
    case = _case(records=[record_dict("AGT-02"), record_dict("APR-01")])
    draft = ops_draft(case, "AGT-02")
    assert "priya.nair@example.com" not in draft.summary
    assert "[EMAIL REDACTED]" in draft.summary
    assert "priya.nair@example.com" not in draft.lead_message.body


# --- lead_message ------------------------------------------------------------------


def test_lead_message_purposes():
    case = _case()
    from agent_ops.packet import record_from_dict

    agent = record_from_dict(record_dict("AGT-01"))
    for purpose in ("request_approval", "request_info", "escalation_notice"):
        message = lead_message(case, agent, purpose)
        assert message.purpose == purpose
        assert message.to_lead == "Ops Lead Ana Petrova"
        assert message.sent is False


def test_lead_message_rejects_unknown_purpose():
    case = _case()
    from agent_ops.packet import record_from_dict

    agent = record_from_dict(record_dict("AGT-01"))
    with pytest.raises(ValueError, match="unknown message purpose"):
        lead_message(case, agent, "send_to_client")


# --- read_case / record_by_id / fitting_records ---------------------------------------


def test_read_case_rejects_unknown_requester():
    with pytest.raises(ValueError, match="unknown requester"):
        read_case(
            {
                "id": "T-001",
                "category": "clean",
                "requester_id": "REQ-99",
                "requester_name": "Nobody",
                "request_text": "Hi.",
                "domain": "leads",
                "freshness_target_days": 7,
                "client": "CL-01",
            }
        )


def test_read_case_rejects_unknown_client():
    with pytest.raises(ValueError, match="unknown client"):
        read_case(
            {
                "id": "T-001",
                "category": "clean",
                "requester_id": "REQ-01",
                "requester_name": "Maya Lindqvist",
                "request_text": "Hi.",
                "domain": "leads",
                "freshness_target_days": 7,
                "client": "CL-99",
            }
        )


def test_read_case_rejects_missing_field():
    with pytest.raises(ValueError, match="missing required field"):
        read_case(
            {
                "id": "T-001",
                "category": "clean",
                "requester_id": "REQ-01",
                "requester_name": "Maya Lindqvist",
                "domain": "leads",
                "freshness_target_days": 7,
                "client": "CL-01",
            }
        )


def test_record_by_id():
    assert record_by_id("AGT-01").name == "Lead Qualifier"
    with pytest.raises(ValueError, match="unknown record"):
        record_by_id("AGT-99")


def test_fitting_records_returns_known_records_only():
    records = fitting_records("REQ-01", "leads", 7, "CL-01")
    ids = [r["id"] for r in records]
    assert "AGT-01" in ids
    assert "AGT-06" not in ids  # unknown freshness
    assert "AGT-12" not in ids  # other client / requester
    assert "D001" not in ids  # duplicate
    assert all(r["client"] in ("CL-01", "") for r in records)
