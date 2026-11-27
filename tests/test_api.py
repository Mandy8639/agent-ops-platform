"""API tests (FastAPI TestClient, live HTTP in-process)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from agent_ops.api import app

client = TestClient(app)


def test_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "agent": "agent-ops-platform"}


def test_clients():
    response = client.get("/api/clients")
    assert response.status_code == 200
    clients = response.json()
    assert [c["client_id"] for c in clients] == ["CL-01", "CL-02", "CL-03"]
    by_id = {c["client_id"]: c for c in clients}
    assert by_id["CL-01"]["name"] == "Harbor Financial Group"
    assert by_id["CL-01"]["agent_count"] == 10
    assert by_id["CL-02"]["agent_count"] == 10
    assert by_id["CL-03"]["agent_count"] == 10
    assert (
        by_id["CL-01"]["open_exceptions"] == 5
    )  # AGT-03, AGT-05, AGT-10 below threshold; AGT-07 alert + below
    assert by_id["CL-02"]["open_exceptions"] == 0
    assert by_id["CL-03"]["open_exceptions"] == 2  # AGT-23: alert + below threshold
    assert by_id["CL-01"]["total_cost_per_day_usd"] > 0
    assert by_id["CL-01"]["stages"]["alert"] == 1


def test_agents_fleet():
    response = client.get("/api/agents")
    assert response.status_code == 200
    agents = response.json()
    assert len(agents) == 30
    by_id = {a["agent_id"]: a for a in agents}
    assert by_id["AGT-07"]["drift"] is True
    assert by_id["AGT-07"]["accuracy_pct"] == 88
    assert by_id["AGT-07"]["accuracy_threshold"] == 95
    assert by_id["AGT-07"]["stage"] == "alert"
    assert by_id["AGT-01"]["drift"] is False
    assert by_id["AGT-01"]["simulated"] is True
    assert by_id["AGT-23"]["drift"] is True
    assert by_id["AGT-23"]["accuracy_threshold"] == 90


def test_agent_detail():
    response = client.get("/api/agents/AGT-07")
    assert response.status_code == 200
    agent = response.json()
    assert agent["name"] == "Churn Watcher"
    assert len(agent["exceptions"]) == 2
    assert agent["description"]


def test_agent_detail_unknown():
    assert client.get("/api/agents/AGT-99").status_code == 404


def test_monitoring():
    response = client.get("/api/monitoring")
    assert response.status_code == 200
    rows = response.json()
    assert len(rows) == 30
    assert all(row["simulated"] is True for row in rows)
    by_id = {r["agent_id"]: r for r in rows}
    assert by_id["AGT-01"]["cost_per_day_usd"] == round(0.42 * 340, 2)
    assert by_id["AGT-23"]["cost_per_day_usd"] == round(0.48 * 420, 2)


def test_exceptions_queue():
    response = client.get("/api/exceptions")
    assert response.status_code == 200
    queue = response.json()
    assert len(queue) == 7
    assert {item["agent_id"] for item in queue} == {
        "AGT-03",
        "AGT-05",
        "AGT-07",
        "AGT-10",
        "AGT-23",
    }
    assert all("below" in item["reason"] or "alert" in item["reason"] for item in queue)


def test_cases_seed():
    response = client.get("/api/cases")
    assert response.status_code == 200
    cases = response.json()
    assert len(cases) == 48
    by_id = {c["case_id"]: c for c in cases}
    assert by_id["OP-001"]["decision"] == "PROPOSE"
    assert by_id["OP-001"]["published"] is True
    assert by_id["OP-001"]["applied"] is False
    assert by_id["OP-001"]["sent"] is False
    assert by_id["OP-039"]["decision"] == "BLOCK"
    assert by_id["OP-045"]["decision"] == "PAUSE"
    assert all(c["spend_usd"] == 0.0 for c in cases)


def test_case_detail():
    response = client.get("/api/cases/OP-001")
    assert response.status_code == 200
    case = response.json()
    assert case["guidance"]["agent_id"] == "AGT-01"
    assert case["records"]
    assert case["client"] == "CL-01"


def test_case_detail_unknown():
    assert client.get("/api/cases/OP-999").status_code == 404


def test_intake_valid():
    response = client.post(
        "/api/intake",
        json={
            "request_text": "Deploy Lead Qualifier for Harbor Financial Group.",
            "requester_id": "REQ-01",
            "domain": "leads",
            "client": "CL-01",
            "freshness_target_days": 7,
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["case_id"].startswith("UI-")
    assert body["decision"] == "PROPOSE"
    assert body["client"] == "CL-01"
    assert body["published"] is True
    assert body["applied"] is False
    assert body["sent"] is False


def test_intake_validation():
    base = {
        "request_text": "Deploy Lead Qualifier.",
        "requester_id": "REQ-01",
        "domain": "leads",
        "client": "CL-01",
        "freshness_target_days": 7,
    }
    assert client.post("/api/intake", json={**base, "request_text": "  "}).status_code == 422
    assert client.post("/api/intake", json={**base, "requester_id": "REQ-99"}).status_code == 422
    assert client.post("/api/intake", json={**base, "domain": "nope"}).status_code == 422
    assert client.post("/api/intake", json={**base, "client": "CL-99"}).status_code == 422
    assert client.post("/api/intake", json={**base, "freshness_target_days": 0}).status_code == 422


def test_apply_gate():
    response = client.post("/api/cases/OP-004/apply")
    assert response.status_code == 200
    body = response.json()
    assert body["decision"] == "PROPOSE"
    assert body["applied"] is True
    assert body["sent"] is True
    assert body["rolled_back"] is False


def test_apply_rejects_non_propose():
    response = client.post("/api/cases/OP-013/apply")
    assert response.status_code == 409


def test_apply_unknown_case():
    assert client.post("/api/cases/OP-999/apply").status_code == 404


def test_rollback_flow():
    applied = client.post("/api/cases/OP-005/apply")
    assert applied.status_code == 200
    assert applied.json()["applied"] is True
    rolled_back = client.post("/api/cases/OP-005/rollback")
    assert rolled_back.status_code == 200
    body = rolled_back.json()
    assert body["applied"] is False
    assert body["sent"] is False
    assert body["rolled_back"] is True
    assert client.post("/api/cases/OP-005/rollback").status_code == 409


def test_rollback_rejects_never_applied():
    assert client.post("/api/cases/OP-006/rollback").status_code == 409


def test_rollback_unknown_case():
    assert client.post("/api/cases/OP-999/rollback").status_code == 404


def test_audit_trail():
    response = client.get("/api/audit")
    assert response.status_code == 200
    entries = response.json()
    assert len(entries) > 0
    assert all({"seq", "tool", "case_id", "detail"} <= set(e) for e in entries)
    assert entries[0]["tool"] == "client_search"


def test_unknown_api_path_is_404():
    assert client.get("/api/typo").status_code == 404
