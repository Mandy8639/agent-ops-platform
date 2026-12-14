"""API tests for the Prompt Workbench endpoint."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from agent_ops.api import app

client = TestClient(app)


def test_prompt_workbench_endpoint() -> None:
    response = client.get("/api/prompt-workbench")
    assert response.status_code == 200
    body = response.json()
    workbench = body["workbench"]
    assert workbench["synthetic"] is True
    by_client = {c["client_id"]: c for c in workbench["clients"]}

    meridian = by_client["SYN-CLIENT-MERIDIAN"]
    assert [v["version"] for v in meridian["variants"]] == ["v1", "v2", "v3"]
    assert meridian["live_version"] == "v3"
    outcomes = [a["outcome"] for a in meridian["promotion_attempts"]]
    assert outcomes == ["BLOCKED", "BLOCKED", "PROMOTED"]
    top = meridian["comparison"][0]
    assert top["version"] == "v3"
    assert top["scores"]["overall"] == {"passed": 58, "total": 58}
    assert top["promotable"] is True

    harborline = by_client["SYN-CLIENT-HARBORLINE"]
    assert harborline["live_version"] == "v2"

    doc01 = next(d for d in meridian["worked_example"] if d["doc_id"] == "DOC-01")
    assert doc01["fields"]["policy_number"]["citation"] == "Policy Number: SYN-POL-1042"
    doc03 = next(d for d in meridian["worked_example"] if d["doc_id"] == "DOC-03")
    assert doc03["fields"]["claim_amount_usd"]["status"] == "ABSTAINED"

    suite = body["suite_report"]
    assert suite is not None
    assert suite["correct"] == suite["total"] == 20
    assert suite["false_promotes"] == 0


def test_prompt_workbench_endpoint_labels_its_synthetic_corpus() -> None:
    body = client.get("/api/prompt-workbench").json()
    blob = json.dumps(body, sort_keys=True)
    assert "Meridian Mutual Insurance (synthetic)" in blob
    assert "Harborline Freight (synthetic)" in blob
