"""Live-mode tests: only refusal paths are exercised (no real API call)."""

from __future__ import annotations

import pytest

from agent_ops.agent import OpsAgent


def test_live_mode_refuses_without_key(monkeypatch, clean_case):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    agent = OpsAgent(mode="live")
    with pytest.raises(RuntimeError, match="no ANTHROPIC_API_KEY"):
        agent.run(clean_case, approve_guidance=True, approve_send=False)


def test_live_mode_refuses_unknown_model(monkeypatch, clean_case):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    agent = OpsAgent(mode="live", live_model="claude-opus-9")
    with pytest.raises(RuntimeError, match="not in the priced-model table"):
        agent.run(clean_case, approve_guidance=True, approve_send=False)


def test_live_mode_refuses_without_anthropic_package(monkeypatch, clean_case):
    # anthropic is an optional extra; without it live mode refuses rather
    # than failing halfway through a call.
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    import importlib.util

    if importlib.util.find_spec("anthropic") is not None:
        pytest.skip("anthropic is installed in this environment")
    agent = OpsAgent(mode="live")
    with pytest.raises(RuntimeError, match="anthropic package not installed"):
        agent.run(clean_case, approve_guidance=True, approve_send=False)


def test_live_mode_refusal_leaves_no_draft(monkeypatch, clean_case):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    agent = OpsAgent(mode="live")
    with pytest.raises(RuntimeError):
        agent.run(clean_case, approve_guidance=True, approve_send=False)
    # The two read-only checks ran before the refusal; nothing was drafted.
    assert [entry["tool"] for entry in agent.audit_log()] == ["client_search", "deploy_check"]
