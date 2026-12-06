"""Build the frozen RL-task pipeline eval set (16 cases).

Each case freezes a generated task spec plus named trajectories and
the exact grader outcomes the frozen run must reproduce:

- validity 4 (RL-001..004) — the task verifies (regeneration hash
  matches, reference trajectory solves it, goal differs from the
  initial state) and the reference grades at reward 1.0.
- determinism 4 (RL-005..008) — one trajectory per case; the runner
  grades it three times and every grade must equal the frozen one.
- discrimination 4 (RL-009..012) — three trajectories per case
  (reference / partial prefix / noise from another seed) whose
  frozen rewards are strictly decreasing: 1.0 > partial > noise.
  The builder searches prefixes and noise candidates in a fixed
  order and asserts the ordering before freezing anything.
- invalid 4 (RL-013..016) — trajectories containing an illegal,
  unknown, or malformed action; the frozen expectation records the
  exact invalid index, the halved partial reward, valid=False.

Writes ``eval_rl_tasks/golden.json`` (sorted keys, indent 2) and
``eval_rl_tasks/golden.sha256`` (the BARE hex digest), mirroring the
platform's other frozen suites.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))

from agent_ops.rl_tasks import generate_task, grade  # noqa: E402

GOLDEN_PATH = HERE / "golden.json"
HASH_PATH = HERE / "golden.sha256"


def _expected(task: dict, trajectory: list) -> dict:
    result = grade(task, trajectory)
    return {
        "reward": result.reward,
        "valid": result.valid,
        "goal_reached": result.goal_reached,
        "invalid_index": result.invalid_index,
    }


def _case(case_id: str, category: str, task: dict, trajectories: dict[str, list]) -> dict:
    return {
        "id": case_id,
        "category": category,
        "task": task,
        "trajectories": trajectories,
        "expected": {name: _expected(task, traj) for name, traj in trajectories.items()},
    }


def _discrimination(case_id: str, family: str, seed: int, difficulty: int) -> dict:
    task = generate_task(family, seed, difficulty)
    reference = task["reference_trajectory"]
    partial = None
    for cut in range(len(reference) - 1, 0, -1):
        candidate = reference[:cut]
        reward = grade(task, candidate).reward
        if 0.0 < reward < 1.0:
            partial = candidate
            break
    assert partial is not None, f"{case_id}: no partial prefix with 0 < reward < 1"
    partial_reward = grade(task, partial).reward
    noise = None
    for offset in range(1000, 1040):
        candidate = generate_task(family, seed + offset, difficulty)["reference_trajectory"]
        if grade(task, candidate).reward < partial_reward:
            noise = candidate
            break
    assert noise is not None, f"{case_id}: no noise trajectory below the partial reward"
    return _case(
        case_id,
        "discrimination",
        task,
        {"reference": reference, "partial": partial, "noise": noise},
    )


def build_cases() -> list[dict]:
    cases: list[dict] = []

    # ---- validity 4 -------------------------------------------------
    for i, (family, seed, difficulty) in enumerate(
        [("tally", 11, 2), ("route", 5, 2), ("transform", 9, 2), ("tally", 23, 3)], start=1
    ):
        task = generate_task(family, seed, difficulty)
        cases.append(
            _case(f"RL-{i:03d}", "validity", task, {"reference": task["reference_trajectory"]})
        )

    # ---- determinism 4 ----------------------------------------------
    for j, (family, seed, difficulty) in enumerate(
        [("route", 3, 2), ("tally", 8, 1), ("transform", 4, 3), ("route", 17, 1)], start=5
    ):
        task = generate_task(family, seed, difficulty)
        cases.append(
            _case(f"RL-{j:03d}", "determinism", task, {"reference": task["reference_trajectory"]})
        )

    # ---- discrimination 4 --------------------------------------------
    cases.append(_discrimination("RL-009", "tally", 31, 2))
    cases.append(_discrimination("RL-010", "route", 12, 3))
    cases.append(_discrimination("RL-011", "transform", 21, 2))
    cases.append(_discrimination("RL-012", "tally", 3, 3))

    # ---- invalid 4 ----------------------------------------------------
    tally_task = generate_task("tally", 41, 2)
    overdraft = list(tally_task["reference_trajectory"][:1]) + [
        {"op": "transfer", "from": "alpha", "to": "beta", "amount": 999999}
    ]
    cases.append(_case("RL-013", "invalid", tally_task, {"overdraft": overdraft}))

    route_task = generate_task("route", 6, 1)
    cases.append(
        _case("RL-014", "invalid", route_task, {"out_of_bounds": [{"op": "move", "dir": "N"}]})
    )

    transform_task = generate_task("transform", 15, 1)
    cases.append(
        _case(
            "RL-015",
            "invalid",
            transform_task,
            {"unknown_fn": [{"op": "apply", "fn": "explode"}]},
        )
    )

    malformed_task = generate_task("tally", 52, 1)
    malformed = list(malformed_task["reference_trajectory"][:1]) + ["spin"]
    cases.append(_case("RL-016", "invalid", malformed_task, {"malformed": malformed}))

    return cases


def main() -> None:
    cases = build_cases()
    assert len(cases) == 16, f"expected 16 cases, got {len(cases)}"
    ids = [case["id"] for case in cases]
    assert len(set(ids)) == 16, "duplicate case ids"
    # Discrimination ordering is a build-time invariant, asserted here
    # so a frozen case can never encode a non-discriminating grader.
    for case in cases:
        if case["category"] == "discrimination":
            rewards = [
                case["expected"][name]["reward"] for name in ("reference", "partial", "noise")
            ]
            assert rewards[0] == 1.0 and rewards[0] > rewards[1] > rewards[2], (
                f"{case['id']}: rewards not strictly decreasing: {rewards}"
            )
    text = json.dumps(cases, indent=2, sort_keys=True) + "\n"
    GOLDEN_PATH.write_text(text, encoding="utf-8")
    digest = hashlib.sha256(GOLDEN_PATH.read_bytes()).hexdigest()
    HASH_PATH.write_text(digest + "\n", encoding="utf-8")
    print(f"wrote {GOLDEN_PATH} ({len(cases)} cases)")
    print(f"golden sha256: {digest}")


if __name__ == "__main__":
    main()
