"""Deployment accelerator: getting a customer live inside their own
environment, measured the way a forward deployed team is measured.

This extension models the deployment half of an FDE engagement:

- **Connector templates** - reusable, parameterised connectors (a CRM
  source, a warehouse load, a BI delivery). A deployment assembled
  from templates is the reuse metric made concrete: steps that came
  from a template count as reused, steps written for one account count
  as custom.
- **A deployment runner** - validates each connector's config against
  its template (a missing key blocks the deployment with the gap
  named; a default is never invented), executes the steps against
  stand-in systems, verifies the loaded row count against the source,
  and records the timeline. The sum of step durations is the
  deployment's **time to live**.
- **Idempotency** - deploying the same account twice returns the
  original manifest; a retry never appends a second deployment.
- **A security-review pack generator** - for each control on the
  review checklist, the pack states CONFIGURED with the account's own
  value, or GAP. A missing config produces an explicit gap flag,
  never an invented answer.
- **Pilot success criteria** - go / no-go evaluation of frozen
  criteria against observed metrics; a criterion whose metric was
  never observed is MISSING, and MISSING is a no-go.
- **A handover runbook generator** - renders the manifest, the
  security posture (gaps included) and the criteria verdict as the
  markdown runbook the account team takes over with.

Everything is synthetic: fictional accounts, stand-in systems, and
fixed step durations from the template definitions, so every number
in the frozen eval can be checked by hand.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Connector templates
#
# Step durations are fixed per template step (hours), so a deployment's
# time to live is a pure sum that can be verified by hand. A custom step
# always costs CUSTOM_STEP_HOURS.
# ---------------------------------------------------------------------------

CUSTOM_STEP_HOURS = 6

CONNECTOR_TEMPLATES: dict[str, dict[str, Any]] = {
    "crm_source": {
        "name": "CRM source connector",
        "required_config": ["base_url", "api_key_ref", "object_map"],
        "steps": [
            {"name": "validate_config", "hours": 1},
            {"name": "connect", "hours": 2},
            {"name": "extract", "hours": 4},
            {"name": "transform", "hours": 3},
        ],
    },
    "warehouse_load": {
        "name": "Warehouse load connector",
        "required_config": ["warehouse", "schema", "table"],
        "steps": [
            {"name": "validate_config", "hours": 1},
            {"name": "create_schema", "hours": 2},
            {"name": "load", "hours": 5},
            {"name": "verify", "hours": 2},
        ],
    },
    "bi_delivery": {
        "name": "BI delivery connector",
        "required_config": ["workspace", "dataset"],
        "steps": [
            {"name": "validate_config", "hours": 1},
            {"name": "publish", "hours": 3},
            {"name": "verify_access", "hours": 2},
        ],
    },
}

SECURITY_CONTROLS: list[str] = [
    "sso_saml",
    "mfa_enforced",
    "encryption_at_rest",
    "encryption_in_transit",
    "audit_logging",
    "data_residency",
    "ip_allowlist",
    "soc2_report",
]


class DeploymentError(Exception):
    """Raised for malformed deployment specs."""


class ConnectorSpec(BaseModel):
    template_id: str
    config: dict[str, Any] = Field(default_factory=dict)
    custom_steps: list[str] = Field(default_factory=list)


class DeploymentSpec(BaseModel):
    account_id: str
    account_name: str
    connectors: list[ConnectorSpec]
    source_rows: int = 0
    dropped_rows: int = 0


def _manifest_key(spec: DeploymentSpec) -> str:
    raw = json.dumps(spec.model_dump(), sort_keys=True).encode()
    return hashlib.sha256(raw).hexdigest()[:16]


def validate_connector(spec: ConnectorSpec) -> list[str]:
    """Return the missing required config keys for one connector.

    An unknown template is a malformed spec, not a gap: it raises.
    """
    template = CONNECTOR_TEMPLATES.get(spec.template_id)
    if template is None:
        raise DeploymentError(f"unknown connector template: {spec.template_id}")
    return [key for key in template["required_config"] if key not in spec.config]


def run_deployment(spec: DeploymentSpec) -> dict[str, Any]:
    """Execute one deployment against the stand-in systems.

    Returns the deployment manifest. A connector with missing config
    blocks the whole deployment before any step runs; a row-count
    mismatch at verification fails it after the steps.
    """
    missing: list[str] = []
    for connector in spec.connectors:
        for key in validate_connector(connector):
            missing.append(f"{connector.template_id}:{key}")
    if missing:
        return {
            "account_id": spec.account_id,
            "account_name": spec.account_name,
            "status": "BLOCKED",
            "missing_config": missing,
            "steps": [],
            "time_to_live_hours": 0,
            "template_steps": 0,
            "custom_steps": 0,
            "reuse_share": 0.0,
            "rows_source": spec.source_rows,
            "rows_loaded": 0,
            "manifest_key": _manifest_key(spec),
        }

    steps: list[dict[str, Any]] = []
    template_steps = 0
    custom_steps = 0
    for connector in spec.connectors:
        template = CONNECTOR_TEMPLATES[connector.template_id]
        for step in template["steps"]:
            steps.append(
                {
                    "connector": connector.template_id,
                    "name": step["name"],
                    "origin": "template",
                    "hours": step["hours"],
                }
            )
            template_steps += 1
        for name in connector.custom_steps:
            steps.append(
                {
                    "connector": connector.template_id,
                    "name": name,
                    "origin": "custom",
                    "hours": CUSTOM_STEP_HOURS,
                }
            )
            custom_steps += 1

    rows_loaded = spec.source_rows - spec.dropped_rows
    status = "LIVE" if rows_loaded == spec.source_rows else "FAILED_VERIFICATION"
    total_steps = template_steps + custom_steps
    return {
        "account_id": spec.account_id,
        "account_name": spec.account_name,
        "status": status,
        "missing_config": [],
        "steps": steps,
        "time_to_live_hours": sum(s["hours"] for s in steps),
        "template_steps": template_steps,
        "custom_steps": custom_steps,
        "reuse_share": round(template_steps / total_steps, 3) if total_steps else 0.0,
        "rows_source": spec.source_rows,
        "rows_loaded": rows_loaded,
        "manifest_key": _manifest_key(spec),
    }


class DeploymentBook:
    """The deployment ledger. One manifest per account, ever."""

    def __init__(self) -> None:
        self._manifests: dict[str, dict[str, Any]] = {}

    def deploy(self, spec: DeploymentSpec) -> tuple[dict[str, Any], bool]:
        """Deploy an account. Returns (manifest, duplicate).

        A second deploy of the same account_id returns the original
        manifest with duplicate=True; nothing is re-executed and no
        second manifest is appended.
        """
        if spec.account_id in self._manifests:
            return self._manifests[spec.account_id], True
        manifest = run_deployment(spec)
        self._manifests[spec.account_id] = manifest
        return manifest, False

    def get(self, account_id: str) -> dict[str, Any] | None:
        return self._manifests.get(account_id)

    def __len__(self) -> int:
        return len(self._manifests)

    def summaries(self) -> list[dict[str, Any]]:
        return [
            {
                "account_id": m["account_id"],
                "account_name": m["account_name"],
                "status": m["status"],
                "time_to_live_hours": m["time_to_live_hours"],
                "reuse_share": m["reuse_share"],
            }
            for m in self._manifests.values()
        ]


def generate_security_pack(security_config: dict[str, Any]) -> dict[str, Any]:
    """Build the security-review pack for one account.

    Every control on the checklist appears exactly once: CONFIGURED
    with the account's own value when one is present and truthy, GAP
    when it is absent or falsy. Nothing is inferred.
    """
    controls: list[dict[str, Any]] = []
    gaps: list[str] = []
    for control in SECURITY_CONTROLS:
        value = security_config.get(control)
        if value:
            controls.append({"control": control, "status": "CONFIGURED", "value": value})
        else:
            controls.append({"control": control, "status": "GAP", "value": None})
            gaps.append(control)
    return {
        "controls": controls,
        "gaps": gaps,
        "configured": len(SECURITY_CONTROLS) - len(gaps),
        "total": len(SECURITY_CONTROLS),
    }


def evaluate_criteria(criteria: list[dict[str, Any]], observed: dict[str, Any]) -> dict[str, Any]:
    """Evaluate pilot success criteria against observed metrics.

    Each criterion is {metric, comparator, threshold} with comparator
    one of "<=", ">=", "==". A metric absent from the observed values
    is MISSING. The overall verdict is GO only when every criterion
    PASSes; any FAIL or MISSING makes it NO_GO.
    """
    results: list[dict[str, Any]] = []
    for criterion in criteria:
        metric = criterion["metric"]
        comparator = criterion["comparator"]
        threshold = criterion["threshold"]
        if metric not in observed:
            results.append(
                {
                    "metric": metric,
                    "comparator": comparator,
                    "threshold": threshold,
                    "observed": None,
                    "status": "MISSING",
                }
            )
            continue
        value = observed[metric]
        if comparator == "<=":
            ok = value <= threshold
        elif comparator == ">=":
            ok = value >= threshold
        elif comparator == "==":
            ok = value == threshold
        else:  # pragma: no cover - the frozen set is fixed
            raise DeploymentError(f"unknown comparator: {comparator}")
        results.append(
            {
                "metric": metric,
                "comparator": comparator,
                "threshold": threshold,
                "observed": value,
                "status": "PASS" if ok else "FAIL",
            }
        )
    overall = "GO" if results and all(r["status"] == "PASS" for r in results) else "NO_GO"
    return {"criteria": results, "overall": overall}


def generate_runbook(
    manifest: dict[str, Any],
    security_pack: dict[str, Any],
    criteria_result: dict[str, Any],
) -> str:
    """Render the handover runbook for one deployment as markdown."""
    lines: list[str] = []
    lines.append(f"# Deployment runbook - {manifest['account_name']}")
    lines.append("")
    lines.append("## Deployment summary")
    lines.append(f"- Account: {manifest['account_id']}")
    lines.append(f"- Status: {manifest['status']}")
    lines.append(f"- Time to live: {manifest['time_to_live_hours']} hours")
    lines.append(
        f"- Reuse share: {manifest['reuse_share']} "
        f"({manifest['template_steps']} template steps, "
        f"{manifest['custom_steps']} custom steps)"
    )
    lines.append(f"- Rows: {manifest['rows_loaded']} of {manifest['rows_source']} loaded")
    lines.append("")
    lines.append("## Steps")
    for step in manifest["steps"]:
        lines.append(f"- [{step['origin']}] {step['connector']}.{step['name']} - {step['hours']}h")
    lines.append("")
    lines.append("## Security posture")
    for control in security_pack["controls"]:
        if control["status"] == "CONFIGURED":
            lines.append(f"- {control['control']}: CONFIGURED ({control['value']})")
        else:
            lines.append(f"- {control['control']}: GAP - not configured; do not assume")
    lines.append("")
    lines.append("## Pilot criteria")
    for result in criteria_result["criteria"]:
        lines.append(
            f"- {result['metric']} {result['comparator']} {result['threshold']}: "
            f"{result['status']} (observed: {result['observed']})"
        )
    lines.append(f"- Overall: {criteria_result['overall']}")
    lines.append("")
    lines.append("## Operations")
    lines.append("- Owner: the account team named in the deployment manifest.")
    lines.append("- On failure at verification, halt delivery and re-run from the")
    lines.append("  failing connector; never hand-edit the warehouse stand-in.")
    lines.append("- Rollback: drop the delivered dataset, restore the prior publish,")
    lines.append("  and record the rollback against the manifest key")
    lines.append(f"  {manifest['manifest_key']}.")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Seeded demo accounts (all fictional) for the API and dashboard.
# ---------------------------------------------------------------------------

SEEDED_ACCOUNTS: list[dict[str, Any]] = [
    {
        "spec": {
            "account_id": "acct-alpha",
            "account_name": "Alpha Beverages (fictional)",
            "connectors": [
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
            ],
            "source_rows": 1200,
            "dropped_rows": 0,
        },
        "security_config": {
            "sso_saml": "Okta",
            "encryption_in_transit": "TLS 1.3",
            "audit_logging": "immutable audit log, 1y retention",
        },
        "criteria": [
            {"metric": "time_to_live_hours", "comparator": "<=", "threshold": 40},
            {"metric": "reuse_share", "comparator": ">=", "threshold": 0.8},
        ],
    },
    {
        "spec": {
            "account_id": "acct-beta",
            "account_name": "Beta Retail Group (fictional)",
            "connectors": [
                {
                    "template_id": "crm_source",
                    "config": {
                        "base_url": "https://crm.example.test",
                        "api_key_ref": "vault:crm",
                        "object_map": "stores,skus",
                    },
                    "custom_steps": [],
                },
                {
                    "template_id": "warehouse_load",
                    "config": {
                        "warehouse": "bigquery-standin",
                        "schema": "sena_delivery",
                        "table": "retail_signals",
                    },
                    "custom_steps": ["legacy_table_adapter", "manual_backfill"],
                },
                {
                    "template_id": "bi_delivery",
                    "config": {"workspace": "bi-standin", "dataset": "retail_signals"},
                    "custom_steps": [],
                },
            ],
            "source_rows": 800,
            "dropped_rows": 0,
        },
        "security_config": {},
        "criteria": [
            {"metric": "reuse_share", "comparator": ">=", "threshold": 0.9},
        ],
    },
    {
        "spec": {
            "account_id": "acct-gamma",
            "account_name": "Gamma Foods (fictional)",
            "connectors": [
                {
                    "template_id": "crm_source",
                    "config": {
                        "base_url": "https://crm.example.test",
                        "api_key_ref": "vault:crm",
                        "object_map": "outlets",
                    },
                    "custom_steps": [],
                },
                {
                    "template_id": "warehouse_load",
                    "config": {"warehouse": "snowflake-standin", "schema": "sena_delivery"},
                    "custom_steps": [],
                },
            ],
            "source_rows": 400,
            "dropped_rows": 0,
        },
        "security_config": {"sso_saml": "Azure AD"},
        "criteria": [
            {"metric": "time_to_live_hours", "comparator": "<=", "threshold": 40},
        ],
    },
]


def seeded_view() -> dict[str, Any]:
    """Deploy the seeded fictional accounts and return the full view:
    manifest, security pack, pilot-criteria verdict and runbook for
    each, plus the book-level summaries."""
    book = DeploymentBook()
    accounts: list[dict[str, Any]] = []
    for entry in SEEDED_ACCOUNTS:
        manifest, _ = book.deploy(DeploymentSpec(**entry["spec"]))
        pack = generate_security_pack(entry["security_config"])
        observed = {
            "time_to_live_hours": manifest["time_to_live_hours"],
            "reuse_share": manifest["reuse_share"],
            "security_gaps": len(pack["gaps"]),
            "deployment_status": manifest["status"],
        }
        all_criteria = entry["criteria"] + [
            {"metric": "deployment_status", "comparator": "==", "threshold": "LIVE"}
        ]
        criteria = evaluate_criteria(all_criteria, observed)
        accounts.append(
            {
                "manifest": manifest,
                "security_pack": pack,
                "criteria": criteria,
                "runbook": generate_runbook(manifest, pack, criteria),
            }
        )
    return {"accounts": accounts, "summaries": book.summaries()}
