"""Monitoring tests: simulated production metrics are deterministic
derivations of corpus facts — never invented, always labelled simulated."""

from __future__ import annotations

from agent_ops.api import _exceptions_for, _simulated_metrics
from agent_ops.inventory import BY_ID


def test_simulated_metrics_derive_from_corpus_facts():
    metrics = _simulated_metrics(BY_ID["AGT-01"])
    assert metrics["daily_runs"] == 340
    assert metrics["accuracy_pct"] == 96
    assert metrics["accuracy_threshold"] == 95
    assert metrics["drift"] is False
    assert metrics["latency_ms_p95"] == 820
    assert metrics["cost_per_day_usd"] == round(0.42 * 340, 2)
    assert metrics["eval_score_pct"] == 94
    assert metrics["stage"] == "deployed"
    assert metrics["simulated"] is True


def test_drift_flags_alert_agents():
    assert _simulated_metrics(BY_ID["AGT-07"])["drift"] is True  # 88 < 95 leads
    assert _simulated_metrics(BY_ID["AGT-23"])["drift"] is True  # 86 < 90 support
    assert _simulated_metrics(BY_ID["AGT-22"])["drift"] is False  # 92 >= 90


def test_intake_threshold_is_92():
    assert _simulated_metrics(BY_ID["AGT-11"])["accuracy_threshold"] == 92
    assert _simulated_metrics(BY_ID["AGT-11"])["drift"] is False  # 96 >= 92


def test_exceptions_for_healthy_agent_is_empty():
    assert _exceptions_for(BY_ID["AGT-01"]) == []


def test_exceptions_for_alert_agent_has_two_entries():
    exceptions = _exceptions_for(BY_ID["AGT-07"])
    assert len(exceptions) == 2
    reasons = [e["reason"] for e in exceptions]
    assert any("alert stage" in r for r in reasons)
    assert any("below the 95% threshold" in r for r in reasons)
    assert all(e["agent_id"] == "AGT-07" for e in exceptions)


def test_exceptions_for_below_threshold_only():
    # Below threshold: AGT-03, AGT-05, AGT-07, AGT-10 (leads, 95) and
    # AGT-23 (support, 90) — 5 entries — plus one alert-stage entry each
    # for AGT-07 and AGT-23, for 7 total.
    from agent_ops.inventory import AGENTS

    total = sum(len(_exceptions_for(a)) for a in AGENTS)
    assert total == 7


def test_all_agents_have_simulated_metrics():
    from agent_ops.inventory import AGENTS

    for agent in AGENTS:
        metrics = _simulated_metrics(agent)
        assert metrics["simulated"] is True
        assert metrics["cost_per_day_usd"] >= 0
        assert metrics["daily_runs"] > 0
