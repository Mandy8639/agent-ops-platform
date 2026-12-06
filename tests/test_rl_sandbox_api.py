"""API tests for the Applied Compute extension endpoints: the
RL-task pipeline report + grading, and the sandbox report + run."""

from __future__ import annotations

from fastapi.testclient import TestClient

from agent_ops.api import app

client = TestClient(app)


def test_rl_tasks_endpoint_reports_frozen_eval_and_samples() -> None:
    body = client.get("/api/rl-tasks").json()
    assert body["report"]["status"] == "complete"
    assert body["report"]["correct"] == body["report"]["total"] == 16
    families = {sample["family"] for sample in body["samples"]}
    assert families == {"tally", "route", "transform"}
    for sample in body["samples"]:
        assert sample["reference_reward"] == 1.0
        assert sample["initial_state"] != sample["goal_state"]


def test_grade_endpoint_scores_reference_and_empty() -> None:
    from agent_ops.rl_tasks import generate_task

    task = generate_task("tally", 7, 2)
    solved = client.post(
        "/api/rl-tasks/grade",
        json={
            "family": "tally",
            "seed": 7,
            "difficulty": 2,
            "trajectory": task["reference_trajectory"],
        },
    ).json()
    assert solved["grade"]["reward"] == 1.0
    assert solved["grade"]["goal_reached"] is True

    empty = client.post(
        "/api/rl-tasks/grade",
        json={"family": "tally", "seed": 7, "difficulty": 2, "trajectory": []},
    ).json()
    assert empty["grade"]["reward"] == 0.0


def test_grade_endpoint_rejects_unknown_family() -> None:
    response = client.post(
        "/api/rl-tasks/grade",
        json={"family": "chess", "seed": 1, "difficulty": 2, "trajectory": []},
    )
    assert response.status_code == 422


def test_sandbox_endpoint_reports_frozen_eval_and_limits() -> None:
    body = client.get("/api/sandbox").json()
    assert body["report"]["status"] == "complete"
    assert body["report"]["correct"] == body["report"]["total"] == 12
    assert body["default_limits"]["timeout_s"] > 0
    assert len(body["enforcements"]) == 6


def test_sandbox_run_endpoint_clean_and_escape() -> None:
    clean = client.post("/api/sandbox/run", json={"code": "print(6 * 7)"}).json()
    assert clean["status"] == "OK"
    assert clean["stdout"].strip() == "42"

    escape = client.post(
        "/api/sandbox/run", json={"code": "import os\nos.system('echo pwned')"}
    ).json()
    assert escape["status"] == "ESCAPE_BLOCKED"
    assert "pwned" not in escape["stdout"]
