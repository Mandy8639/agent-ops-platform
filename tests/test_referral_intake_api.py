"""API tests for the Referral Intake Pack endpoint."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from agent_ops.api import app

client = TestClient(app)


def test_referral_intake_endpoint() -> None:
    response = client.get("/api/referral-intake")
    assert response.status_code == 200
    body = response.json()
    pack = body["pack"]
    customers = {c["customer_id"]: c for c in pack["customers"]}
    assert set(customers) == {"CUST-A", "CUST-B"}
    assert customers["CUST-A"]["stage"] == "go_live"
    assert customers["CUST-A"]["acceptance"]["passed"] is True
    assert customers["CUST-A"]["acceptance"]["fields_correct"] == 77
    assert customers["CUST-B"]["stage"] == "shadow"
    assert customers["CUST-B"]["acceptance"] is None

    docs_a = {d["doc_id"]: d for d in pack["documents"]["CUST-A"]}
    assert docs_a["A-01"]["route"] == "auto_processed"
    assert docs_a["A-03"]["route"] == "review"
    assert "missing_required_field: payer" in docs_a["A-03"]["reasons"]
    assert docs_a["A-05"]["phi_findings"] == ["ssn_shaped"]

    queue = {item["doc_id"]: item for item in pack["review_queue"]}
    assert queue["A-03"]["status"] == "reviewed"
    assert queue["A-03"]["candidate_id"] == "CAND-01"
    assert queue["A-04"]["status"] == "pending"

    assert pack["health"]["CUST-A"]["rollback_recommended"] is True
    assert pack["health"]["CUST-B"]["rollback_recommended"] is False
    assert [c["candidate_id"] for c in pack["candidates"]] == ["CAND-01", "CAND-02"]
    assert len(pack["logs"]) == 13

    suite = body["suite_report"]
    assert suite is not None
    assert suite["correct"] == suite["total"] == 16


def test_referral_intake_endpoint_screens_phi() -> None:
    body = client.get("/api/referral-intake").json()
    blob = json.dumps(body, sort_keys=True)
    # Synthetic PHI values from the corpora must appear nowhere in
    # the response — not in views, notes, citations or logs.
    for phi_value in (
        "Jane Synthetic-Alpha",
        "03/14/1978",
        "SYN-MRN-1001",
        "900-70-1234",
        "Michael Synthetic-Theta",
        "SYN-MRN-2005",
    ):
        assert phi_value not in blob
    assert "[SCREENED]" in blob
