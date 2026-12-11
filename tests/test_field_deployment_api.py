"""API tests for the Field Deployment layer endpoint."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from agent_ops.api import app

client = TestClient(app)


def test_field_deployment_endpoint() -> None:
    response = client.get("/api/field-deployment")
    assert response.status_code == 200
    body = response.json()
    workspace = body["workspace"]
    assert workspace["synthetic"] is True
    sites = {site["site_id"]: site for site in workspace["sites"]}
    assert sites["SITE-A"]["setpoint_limit_bar"] == 90.0
    assert sites["SITE-B"]["setpoint_limit_bar"] == 75.0
    assert len(workspace["work_orders"]) == 2
    assert workspace["reconciliations"]["AST-V101"]["outcome"] == "CONFLICT_HOLD"
    assert workspace["reconciliations"]["AST-C201"]["outcome"] == "AGREE"
    assert workspace["artefact_intakes"]["ART-01"]["outcome"] == "HOLD"
    assert workspace["artefact_intakes"]["ART-01"]["serial"] is None
    assert workspace["planner_runs"]["DOC-02"]["outcome"] == "BLOCK"
    assert workspace["planner_runs"]["DOC-01"]["outcome"] == "ALLOW"
    assert workspace["learnings"][0]["status"] == "DRAFT"

    suite = body["suite_report"]
    assert suite is not None
    assert suite["correct"] == suite["total"] == 22


def test_field_deployment_endpoint_labels_its_synthetic_corpus() -> None:
    body = client.get("/api/field-deployment").json()
    blob = json.dumps(body, sort_keys=True)
    assert "Kestrel Energy Partners (synthetic" in blob
    assert "SYN-V401-6630" in blob  # synthetic serials carry the SYN- prefix
