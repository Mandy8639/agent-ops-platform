"""Unit tests for the deployment accelerator extension."""

from __future__ import annotations

import pytest

from agent_ops.deployment import (
    DeploymentBook,
    DeploymentError,
    DeploymentSpec,
    evaluate_criteria,
    generate_runbook,
    generate_security_pack,
    run_deployment,
    validate_connector,
    ConnectorSpec,
)

FULL = [
    {
        "template_id": "crm_source",
        "config": {
            "base_url": "https://crm.example.test",
            "api_key_ref": "vault:crm",
            "object_map": "accounts",
        },
        "custom_steps": [],
    },
    {
        "template_id": "warehouse_load",
        "config": {"warehouse": "wh", "schema": "s", "table": "t"},
        "custom_steps": [],
    },
    {
        "template_id": "bi_delivery",
        "config": {"workspace": "ws", "dataset": "ds"},
        "custom_steps": [],
    },
]


def _spec(**overrides):
    base = {
        "account_id": "acct-1",
        "account_name": "Test (fictional)",
        "connectors": FULL,
        "source_rows": 100,
        "dropped_rows": 0,
    }
    base.update(overrides)
    return DeploymentSpec(**base)


def test_clean_deploy_is_live_with_hand_computed_ttl():
    manifest = run_deployment(_spec())
    assert manifest["status"] == "LIVE"
    assert manifest["time_to_live_hours"] == 26  # 10 + 10 + 6 template hours
    assert manifest["reuse_share"] == 1.0
    assert manifest["rows_loaded"] == 100


def test_custom_steps_lower_reuse_and_raise_ttl():
    connectors = [FULL[0], {**FULL[1], "custom_steps": ["adapter", "backfill"]}, FULL[2]]
    manifest = run_deployment(_spec(connectors=connectors))
    assert manifest["custom_steps"] == 2
    assert manifest["time_to_live_hours"] == 38
    assert manifest["reuse_share"] == 0.846


def test_missing_config_blocks_and_names_the_gap():
    connectors = [
        FULL[0],
        {
            "template_id": "warehouse_load",
            "config": {"warehouse": "wh", "schema": "s"},
            "custom_steps": [],
        },
        FULL[2],
    ]
    manifest = run_deployment(_spec(connectors=connectors))
    assert manifest["status"] == "BLOCKED"
    assert manifest["missing_config"] == ["warehouse_load:table"]
    assert manifest["steps"] == []


def test_unknown_template_raises():
    with pytest.raises(DeploymentError):
        validate_connector(ConnectorSpec(template_id="nope"))


def test_row_mismatch_fails_verification():
    manifest = run_deployment(_spec(dropped_rows=2))
    assert manifest["status"] == "FAILED_VERIFICATION"
    assert manifest["rows_loaded"] == 98


def test_redeploy_is_idempotent():
    book = DeploymentBook()
    first, dup1 = book.deploy(_spec())
    second, dup2 = book.deploy(_spec())
    assert (dup1, dup2) == (False, True)
    assert len(book) == 1
    assert first["manifest_key"] == second["manifest_key"]


def test_security_pack_flags_gaps_never_invents():
    pack = generate_security_pack({"sso_saml": "Okta"})
    assert pack["configured"] == 1
    assert "soc2_report" in pack["gaps"]
    gap_rows = [c for c in pack["controls"] if c["status"] == "GAP"]
    assert all(c["value"] is None for c in gap_rows)


def test_security_pack_complete():
    config = {
        control: "set"
        for control in [
            "sso_saml",
            "mfa_enforced",
            "encryption_at_rest",
            "encryption_in_transit",
            "audit_logging",
            "data_residency",
            "ip_allowlist",
            "soc2_report",
        ]
    }
    pack = generate_security_pack(config)
    assert pack["gaps"] == []
    assert pack["configured"] == 8


def test_criteria_go_and_no_go():
    go = evaluate_criteria([{"metric": "ttl", "comparator": "<=", "threshold": 40}], {"ttl": 26})
    assert go["overall"] == "GO"
    no = evaluate_criteria([{"metric": "ttl", "comparator": "<=", "threshold": 20}], {"ttl": 26})
    assert no["overall"] == "NO_GO"
    assert no["criteria"][0]["status"] == "FAIL"


def test_criteria_missing_metric_is_no_go():
    result = evaluate_criteria([{"metric": "revenue", "comparator": ">=", "threshold": 1}], {})
    assert result["criteria"][0]["status"] == "MISSING"
    assert result["overall"] == "NO_GO"


def test_runbook_contains_sections_and_gap_lines():
    manifest = run_deployment(_spec())
    pack = generate_security_pack({"sso_saml": "Okta"})
    criteria = evaluate_criteria(
        [{"metric": "ttl", "comparator": "<=", "threshold": 40}], {"ttl": 26}
    )
    text = generate_runbook(manifest, pack, criteria)
    for header in [
        "## Deployment summary",
        "## Steps",
        "## Security posture",
        "## Pilot criteria",
        "## Operations",
    ]:
        assert header in text
    assert "mfa_enforced: GAP" in text
    assert "Overall: GO" in text
