"""API tests for the Proto Sprint endpoint."""

from __future__ import annotations

from fastapi.testclient import TestClient

from agent_ops.api import app

client = TestClient(app)


def test_proto_sprint_endpoint() -> None:
    response = client.get("/api/proto-sprint")
    assert response.status_code == 200
    body = response.json()
    sprint = body["sprint"]
    assert sprint["sprint_id"] == "SPRINT-01"
    assert sprint["gate"]["verdict"] == "PASS"
    assert sprint["eval"]["passed"] == sprint["eval"]["total"] == 14
    assert sprint["engagement"]["advance_decision"] == "ADVANCE"
    assert "What this does not prove" in sprint["pov_report"]
    artefacts = sprint["artefacts"]
    locked = next(a for a in artefacts if a["kind"] == "eval_spec_locked")
    scored = next(a for a in artefacts if a["kind"] == "eval_scored")
    assert locked["seq"] < scored["seq"]
    suite = body["suite_report"]
    assert suite is not None
    assert suite["correct"] == suite["total"] == 9
