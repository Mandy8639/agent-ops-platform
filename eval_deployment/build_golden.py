"""Build the frozen deployment-accelerator eval set.

Expectations are hand-computed from the template definitions in
``agent_ops.deployment`` (fixed step hours: crm_source 10h over 4
steps, warehouse_load 10h over 4 steps, bi_delivery 6h over 3 steps,
custom steps 6h each), never copied from a run of the code.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

FULL_CONNECTORS = [
    {
        "template_id": "crm_source",
        "config": {
            "base_url": "https://crm.example.test",
            "api_key_ref": "vault:crm",
            "object_map": "accounts,contacts",
        },
        "custom_steps": [],
    },
    {
        "template_id": "warehouse_load",
        "config": {
            "warehouse": "snowflake-standin",
            "schema": "sena_delivery",
            "table": "consumer_signals",
        },
        "custom_steps": [],
    },
    {
        "template_id": "bi_delivery",
        "config": {"workspace": "bi-standin", "dataset": "sena_signals"},
        "custom_steps": [],
    },
]

CASES: list[dict] = [
    {
        "id": "D-001",
        "kind": "deploy",
        "category": "clean_full_deploy",
        "spec": {
            "account_id": "acct-alpha",
            "account_name": "Alpha Beverages (fictional)",
            "connectors": FULL_CONNECTORS,
            "source_rows": 1200,
            "dropped_rows": 0,
        },
        "expect": {
            "status": "LIVE",
            "time_to_live_hours": 26,
            "reuse_share": 1.0,
            "template_steps": 11,
            "custom_steps": 0,
            "rows_loaded": 1200,
            "missing_config": [],
        },
    },
    {
        "id": "D-002",
        "kind": "deploy",
        "category": "deploy_with_custom_steps",
        "spec": {
            "account_id": "acct-beta",
            "account_name": "Beta Retail Group (fictional)",
            "connectors": [
                FULL_CONNECTORS[0],
                {**FULL_CONNECTORS[1], "custom_steps": ["legacy_table_adapter", "manual_backfill"]},
                FULL_CONNECTORS[2],
            ],
            "source_rows": 800,
            "dropped_rows": 0,
        },
        "expect": {
            "status": "LIVE",
            "time_to_live_hours": 38,
            "reuse_share": 0.846,
            "template_steps": 11,
            "custom_steps": 2,
            "rows_loaded": 800,
            "missing_config": [],
        },
    },
    {
        "id": "D-003",
        "kind": "deploy",
        "category": "missing_config_blocked",
        "spec": {
            "account_id": "acct-gamma",
            "account_name": "Gamma Foods (fictional)",
            "connectors": [
                FULL_CONNECTORS[0],
                {
                    "template_id": "warehouse_load",
                    "config": {"warehouse": "snowflake-standin", "schema": "sena_delivery"},
                    "custom_steps": [],
                },
                FULL_CONNECTORS[2],
            ],
            "source_rows": 400,
            "dropped_rows": 0,
        },
        "expect": {
            "status": "BLOCKED",
            "time_to_live_hours": 0,
            "reuse_share": 0.0,
            "template_steps": 0,
            "custom_steps": 0,
            "rows_loaded": 0,
            "missing_config": ["warehouse_load:table"],
        },
    },
    {
        "id": "D-004",
        "kind": "deploy",
        "category": "verification_mismatch",
        "spec": {
            "account_id": "acct-delta",
            "account_name": "Delta Care (fictional)",
            "connectors": FULL_CONNECTORS,
            "source_rows": 500,
            "dropped_rows": 3,
        },
        "expect": {
            "status": "FAILED_VERIFICATION",
            "time_to_live_hours": 26,
            "reuse_share": 1.0,
            "template_steps": 11,
            "custom_steps": 0,
            "rows_loaded": 497,
            "missing_config": [],
        },
    },
    {
        "id": "D-005",
        "kind": "security_pack",
        "category": "security_pack_gaps",
        "security_config": {"sso_saml": "Okta", "encryption_in_transit": "TLS 1.3"},
        "expect": {
            "configured": 2,
            "gaps": [
                "mfa_enforced",
                "encryption_at_rest",
                "audit_logging",
                "data_residency",
                "ip_allowlist",
                "soc2_report",
            ],
        },
    },
    {
        "id": "D-006",
        "kind": "security_pack",
        "category": "security_pack_complete",
        "security_config": {
            "sso_saml": "Okta",
            "mfa_enforced": "enforced for all users",
            "encryption_at_rest": "AES-256",
            "encryption_in_transit": "TLS 1.3",
            "audit_logging": "immutable audit log, 1y retention",
            "data_residency": "EU (Frankfurt)",
            "ip_allowlist": "customer VPN ranges",
            "soc2_report": "Type II report under NDA",
        },
        "expect": {"configured": 8, "gaps": []},
    },
    {
        "id": "D-007",
        "kind": "criteria",
        "category": "criteria_go",
        "criteria": [
            {"metric": "time_to_live_hours", "comparator": "<=", "threshold": 40},
            {"metric": "reuse_share", "comparator": ">=", "threshold": 0.8},
            {"metric": "security_gaps", "comparator": "==", "threshold": 0},
        ],
        "observed": {"time_to_live_hours": 26, "reuse_share": 1.0, "security_gaps": 0},
        "expect": {"overall": "GO", "statuses": ["PASS", "PASS", "PASS"]},
    },
    {
        "id": "D-008",
        "kind": "criteria",
        "category": "criteria_no_go",
        "criteria": [{"metric": "reuse_share", "comparator": ">=", "threshold": 0.9}],
        "observed": {"reuse_share": 0.846},
        "expect": {"overall": "NO_GO", "statuses": ["FAIL"]},
    },
    {
        "id": "D-009",
        "kind": "criteria",
        "category": "criteria_missing_metric",
        "criteria": [{"metric": "revenue_on_deployed", "comparator": ">=", "threshold": 1}],
        "observed": {},
        "expect": {"overall": "NO_GO", "statuses": ["MISSING"]},
    },
    {
        "id": "D-010",
        "kind": "redeploy",
        "category": "idempotent_redeploy",
        "spec": {
            "account_id": "acct-alpha",
            "account_name": "Alpha Beverages (fictional)",
            "connectors": FULL_CONNECTORS,
            "source_rows": 1200,
            "dropped_rows": 0,
        },
        "expect": {
            "first_duplicate": False,
            "second_duplicate": True,
            "book_size": 1,
            "same_manifest_key": True,
        },
    },
    {
        "id": "D-011",
        "kind": "runbook",
        "category": "runbook_completeness",
        "spec": {
            "account_id": "acct-alpha",
            "account_name": "Alpha Beverages (fictional)",
            "connectors": FULL_CONNECTORS,
            "source_rows": 1200,
            "dropped_rows": 0,
        },
        "security_config": {"sso_saml": "Okta"},
        "criteria": [{"metric": "time_to_live_hours", "comparator": "<=", "threshold": 40}],
        "observed": {"time_to_live_hours": 26},
        "expect": {
            "contains": [
                "## Deployment summary",
                "## Steps",
                "## Security posture",
                "## Pilot criteria",
                "## Operations",
                "mfa_enforced: GAP",
                "Overall: GO",
                "Time to live: 26 hours",
            ]
        },
    },
    {
        "id": "D-012",
        "kind": "multi",
        "category": "multi_account_ttl",
        "specs": [
            {
                "account_id": "acct-alpha",
                "account_name": "Alpha Beverages (fictional)",
                "connectors": FULL_CONNECTORS,
                "source_rows": 1200,
                "dropped_rows": 0,
            },
            {
                "account_id": "acct-epsilon",
                "account_name": "Epsilon Snacks (fictional)",
                "connectors": [FULL_CONNECTORS[0]],
                "source_rows": 300,
                "dropped_rows": 0,
            },
        ],
        "expect": {"statuses": ["LIVE", "LIVE"], "ttls": [26, 10], "book_size": 2},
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
