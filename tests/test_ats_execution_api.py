"""API tests for the ATS Execution endpoint."""

from __future__ import annotations

from fastapi.testclient import TestClient

from agent_ops.api import app

client = TestClient(app)


def test_ats_execution_endpoint() -> None:
    response = client.get("/api/ats-execution")
    assert response.status_code == 200
    body = response.json()
    portals = {portal["portal_id"]: portal for portal in body["portals"]}
    assert set(portals) == {"greenhouse", "ashby", "lever", "workday"}
    assert portals["workday"]["submit_semantics"] == "multi_step_with_review"
    run = body["run"]
    assert run["total_jobs"] == 4
    assert run["by_state"] == {"submitted": 3, "failed_safe": 1}
    assert run["submissions"] == 3
    held_then_submitted = next(job for job in run["jobs"] if job["portal_id"] == "lever")
    events = [entry["event"] for entry in held_then_submitted["history"]]
    assert events == ["assembled", "held", "approved", "submitted"]
    blocked = next(job for job in run["jobs"] if job["portal_id"] == "workday")
    assert blocked["state"] == "failed_safe"
    assert blocked["decision"]["decision"] == "BLOCK"
    assert blocked["receipt"] is None
    suite = body["suite_report"]
    assert suite is not None
    assert suite["correct"] == suite["total"] == 13
