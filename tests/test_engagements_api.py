"""API tests for the engagement layer endpoints and the ALLaM cell
report endpoint. The module-level book is shared across the app, so
these tests use their own engagement ids and never mutate the seeded
ENG-01..03 state."""

from __future__ import annotations

from fastapi.testclient import TestClient

from agent_ops.api import app

client = TestClient(app)


def _intake(engagement_id: str) -> dict:
    return {
        "engagement_id": engagement_id,
        "client_name": "API Test Client (synthetic)",
        "sector": "government services",
        "country": "Saudi Arabia",
        "currency": "SAR",
        "ae_partner": "Account Executive T. Tester",
        "use_case_title": "Permit renewal support agent",
        "problem_statement": "Citizens wait too long for renewal answers.",
        "success_criteria": [{"name": "groundedness", "target": "100% traceable"}],
        "evidence_pack": {"window": "5 business days"},
        "conflicting_facts": {},
        "candidate_fabricates": False,
        "probes": [
            {"probe_id": "P1", "kind": "grounded", "question": "Window?", "fact_key": "window"},
            {"probe_id": "P2", "kind": "abstain", "question": "Fee?", "fact_key": "fee"},
        ],
        "milestones": [
            {"milestone_id": "MS-1", "title": "PoV delivery", "amount": 150000},
        ],
    }


def test_list_engagements_shows_seeded_book() -> None:
    response = client.get("/api/engagements")
    assert response.status_code == 200
    rows = response.json()
    ids = [row["engagement_id"] for row in rows]
    assert ids[:3] == ["ENG-01", "ENG-02", "ENG-03"]
    eng01 = rows[0]
    assert eng01["stage"] == "in_delivery"
    assert eng01["billed_total"] == 500000
    assert eng01["synthetic"] is True


def test_get_one_engagement_and_404() -> None:
    assert client.get("/api/engagements/ENG-02").json()["pov"]["decision"] == "HELD"
    assert client.get("/api/engagements/ENG-99").status_code == 404


def test_intake_validation_rejects_unscoped_engagement() -> None:
    payload = _intake("API-BAD")
    payload["success_criteria"] = []
    assert client.post("/api/engagements/intake", json=payload).status_code == 422
    payload = _intake("API-BAD")
    payload["ae_partner"] = ""
    assert client.post("/api/engagements/intake", json=payload).status_code == 422


def test_full_lifecycle_over_http() -> None:
    created = client.post("/api/engagements/intake", json=_intake("API-001"))
    assert created.status_code == 201
    assert created.json()["stage"] == "scoped"

    # Billing before the gate and before the milestone: refused.
    early = client.post(
        "/api/engagements/API-001/billing",
        json={"milestone_id": "MS-1", "amount": 150000, "idempotency_key": "api-k1"},
    )
    assert early.status_code == 409

    advanced = client.post("/api/engagements/API-001/advance")
    assert advanced.status_code == 200
    assert advanced.json()["decision"] == "ADVANCE"
    assert advanced.json()["pov"]["decision"] == "PASS"

    completed = client.post("/api/engagements/API-001/milestones/MS-1/complete")
    assert completed.status_code == 200

    billed = client.post(
        "/api/engagements/API-001/billing",
        json={"milestone_id": "MS-1", "amount": 150000, "idempotency_key": "api-k1"},
    )
    assert billed.status_code == 200
    assert billed.json()["duplicate"] is False

    retry = client.post(
        "/api/engagements/API-001/billing",
        json={"milestone_id": "MS-1", "amount": 150000, "idempotency_key": "api-k1"},
    )
    assert retry.status_code == 200
    assert retry.json()["duplicate"] is True
    assert retry.json()["event"]["event_id"] == billed.json()["event"]["event_id"]

    conflict = client.post(
        "/api/engagements/API-001/billing",
        json={"milestone_id": "MS-1", "amount": 150001, "idempotency_key": "api-k1"},
    )
    assert conflict.status_code == 409

    done = client.post("/api/engagements/API-001/advance")
    assert done.json()["decision"] == "COMPLETED"


def test_held_engagement_cannot_complete_milestone_over_http() -> None:
    response = client.post("/api/engagements/ENG-02/milestones/MS-1/complete")
    assert response.status_code == 409


def test_allam_endpoint_shape() -> None:
    response = client.get("/api/allam")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] in ("not_run", "complete")
    if body["status"] == "not_run":
        assert body["model"] == "humain-ai/ALLaM-7B-Instruct-preview"
    else:
        # The report records the served model name; the HF repo id
        # lives in eval_allam/run_manifest.json.
        assert body["model"] == "allam-7b-instruct-preview"
        assert body["total"] == 32
        assert isinstance(body["passed"], int)
        assert len(body["results"]) == 32
