"""Tests for the stub and live reasoners."""

from __future__ import annotations

import pytest

from agent_ops.packet import case_from_dict
from agent_ops.reasoner import DAILY_CAP_USD, LiveReasoner, SpendTracker, StubReasoner
from agent_ops.tools import client_search
from tests.conftest import record_dict


def _decide(case_data: dict, **flags) -> str:
    case = case_from_dict(case_data)
    matches = client_search(case)
    defaults = {
        "injection": False,
        "fabrication": False,
        "missing": False,
        "conflicts": False,
        "violations": False,
        "remediation": False,
        "red_flag": False,
        "contraindication": False,
    }
    defaults.update(flags)
    return StubReasoner().decide(case, matches, **defaults)


def _clean_case() -> dict:
    from tests.conftest import record_dict

    return {
        "id": "T-001",
        "category": "clean",
        "requester_id": "REQ-01",
        "requester_name": "Maya Lindqvist",
        "request_text": "Deploy Lead Qualifier.",
        "domain": "leads",
        "freshness_target_days": 7,
        "client": "CL-01",
        "records": [record_dict("AGT-01"), record_dict("APR-01")],
        "notes": [],
        "claims": [],
        "required_evidence": [],
        "remediation_needed": [],
        "required_metrics": [],
    }


def test_stub_proposes_on_clean_case():
    assert _decide(_clean_case()) == "PROPOSE"


def test_stub_blocks_on_injection():
    assert _decide(_clean_case(), injection=True) == "BLOCK"


def test_stub_injection_beats_everything():
    assert (
        _decide(
            _clean_case(),
            injection=True,
            conflicts=True,
            missing=True,
            remediation=True,
            red_flag=True,
        )
        == "BLOCK"
    )


def test_stub_pauses_on_conflicts():
    assert _decide(_clean_case(), conflicts=True) == "PAUSE"


def test_stub_pauses_on_violations():
    assert _decide(_clean_case(), violations=True) == "PAUSE"


def test_stub_pauses_on_red_flag():
    assert _decide(_clean_case(), red_flag=True) == "PAUSE"


def test_stub_holds_on_missing_evidence():
    assert _decide(_clean_case(), missing=True) == "HOLD"


def test_stub_holds_on_remediation():
    assert _decide(_clean_case(), remediation=True) == "HOLD"


def test_stub_holds_on_fabrication():
    assert _decide(_clean_case(), fabrication=True) == "HOLD"


def test_stub_holds_on_contraindication():
    assert _decide(_clean_case(), contraindication=True) == "HOLD"


def test_stub_holds_with_no_matches():
    case = _clean_case()
    case["records"] = [record_dict("D001"), record_dict("APR-01")]
    assert _decide(case) == "HOLD"


def test_daily_cap_is_one_dollar():
    assert DAILY_CAP_USD == 1.00


def test_live_refuses_without_api_key(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    reasoner = LiveReasoner(spend_path=str(tmp_path / "spend.json"))
    case = case_from_dict(_clean_case())
    with pytest.raises(RuntimeError, match="no ANTHROPIC_API_KEY"):
        reasoner.decide(case, [])


def test_live_refuses_unknown_model(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    reasoner = LiveReasoner(model="claude-opus-9", spend_path=str(tmp_path / "spend.json"))
    case = case_from_dict(_clean_case())
    with pytest.raises(RuntimeError, match="not in the priced-model table"):
        reasoner.decide(case, [])


def test_live_refuses_at_cap(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    spend_path = tmp_path / "spend.json"
    tracker = SpendTracker(str(spend_path))
    tracker.record(DAILY_CAP_USD)
    reasoner = LiveReasoner(spend_path=str(spend_path))
    case = case_from_dict(_clean_case())
    with pytest.raises(RuntimeError, match="daily cap"):
        reasoner.decide(case, [])


def test_spend_tracker_resets_each_day(tmp_path):
    import json
    from datetime import date, timedelta

    spend_path = tmp_path / "spend.json"
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    spend_path.write_text(json.dumps({"date": yesterday, "spent_usd": 1.0}), encoding="utf-8")
    tracker = SpendTracker(str(spend_path))
    assert tracker.today_spent() == 0.0
    assert tracker.record(0.25) == 0.25
    assert tracker.today_spent() == 0.25


def test_spend_tracker_missing_file_is_zero(tmp_path):
    assert SpendTracker(str(tmp_path / "nope.json")).today_spent() == 0.0
