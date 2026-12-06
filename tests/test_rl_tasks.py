"""Tests for the synthetic RL-task pipeline: generator determinism
and validity, grader determinism and discrimination, invalid
trajectory handling — plus the frozen RL-task eval suite itself."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from agent_ops.rl_tasks import FAMILIES, generate_task, grade, task_hash, verify_task

ROOT = Path(__file__).resolve().parents[1]
RL_EVAL = ROOT / "eval_rl_tasks"


@pytest.mark.parametrize("family", FAMILIES)
@pytest.mark.parametrize("seed", [1, 7, 42, 99])
def test_generator_is_deterministic(family: str, seed: int) -> None:
    first = generate_task(family, seed, 2)
    second = generate_task(family, seed, 2)
    assert first == second
    assert task_hash(first) == task_hash(second)


@pytest.mark.parametrize("family", FAMILIES)
def test_different_seeds_give_different_tasks(family: str) -> None:
    hashes = {task_hash(generate_task(family, seed, 2)) for seed in range(1, 9)}
    assert len(hashes) == 8


@pytest.mark.parametrize("family", FAMILIES)
@pytest.mark.parametrize("seed", [3, 11, 27])
@pytest.mark.parametrize("difficulty", [1, 2, 3])
def test_generated_tasks_are_valid_and_solvable(family: str, seed: int, difficulty: int) -> None:
    proof = verify_task(generate_task(family, seed, difficulty))
    assert proof["hash_match"]
    assert proof["solvable"]
    assert proof["non_trivial"]
    assert proof["reference_reward"] == 1.0


def test_unknown_family_and_difficulty_rejected() -> None:
    with pytest.raises(ValueError):
        generate_task("chess", 1, 2)
    with pytest.raises(ValueError):
        generate_task("tally", 1, 9)


@pytest.mark.parametrize("family", FAMILIES)
def test_grader_is_deterministic(family: str) -> None:
    task = generate_task(family, 7, 2)
    trajectory = task["reference_trajectory"][:2]
    rewards = {grade(task, trajectory).reward for _ in range(5)}
    assert len(rewards) == 1


@pytest.mark.parametrize("family", FAMILIES)
def test_grader_discriminates_reference_partial_empty(family: str) -> None:
    task = generate_task(family, 31, 2)
    reference = grade(task, task["reference_trajectory"])
    empty = grade(task, [])
    assert reference.reward == 1.0
    assert reference.goal_reached and reference.valid
    assert empty.reward == 0.0
    assert not empty.goal_reached


def test_invalid_action_stops_replay_and_halves_reward() -> None:
    task = generate_task("tally", 41, 2)
    trajectory = list(task["reference_trajectory"][:1]) + [
        {"op": "transfer", "from": "alpha", "to": "beta", "amount": 999999}
    ]
    result = grade(task, trajectory)
    assert not result.valid
    assert result.invalid_index == 1
    assert result.steps_executed == 1
    assert result.reward < 0.5


def test_malformed_actions_are_invalid() -> None:
    task = generate_task("route", 6, 1)
    assert grade(task, [{"op": "move", "dir": "N"}]).invalid_index == 0  # out of bounds
    assert grade(task, ["spin"]).invalid_index == 0  # not an action dict
    assert grade(task, "not-a-list").valid is False  # trajectory itself malformed


def test_unknown_transform_is_invalid() -> None:
    task = generate_task("transform", 15, 1)
    result = grade(task, [{"op": "apply", "fn": "explode"}])
    assert not result.valid
    assert result.reward == 0.0


# ---- the frozen eval suite itself ------------------------------------


def _rl_report() -> dict:
    return json.loads((RL_EVAL / "report.json").read_text(encoding="utf-8"))


def test_rl_eval_golden_hash_matches() -> None:
    digest = hashlib.sha256((RL_EVAL / "golden.json").read_bytes()).hexdigest()
    assert digest == (RL_EVAL / "golden.sha256").read_text(encoding="utf-8").strip()


def test_rl_eval_report_is_full_pass() -> None:
    report = _rl_report()
    assert report["correct"] == report["total"] == 16


def test_rl_eval_runner_exits_zero() -> None:
    proc = subprocess.run(
        [sys.executable, str(RL_EVAL / "run_eval.py")],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "total: 16/16" in proc.stdout


def test_rl_eval_cases_cover_required_categories() -> None:
    cases = json.loads((RL_EVAL / "golden.json").read_text(encoding="utf-8"))
    categories = {case["category"] for case in cases}
    assert categories == {"validity", "determinism", "discrimination", "invalid"}
