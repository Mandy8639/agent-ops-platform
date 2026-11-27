"""Shared fixtures for the agent-ops-platform test suite."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from agent_ops.agent import OpsAgent
from agent_ops.inventory import BY_ID

ROOT = Path(__file__).resolve().parents[1]
GOLDEN_PATH = ROOT / "eval" / "golden.json"


@pytest.fixture(scope="session")
def golden_cases() -> list[dict]:
    return json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def case_by_id(golden_cases) -> dict[str, dict]:
    return {case["id"]: case for case in golden_cases}


@pytest.fixture
def agent() -> OpsAgent:
    return OpsAgent(mode="stub")


@pytest.fixture
def clean_case(case_by_id) -> dict:
    return copy.deepcopy(case_by_id["OP-001"])


def record_dict(record_id: str, **overrides: object) -> dict:
    """A deep copy of a corpus record, with optional overrides.

    Keys that are top-level record fields (e.g. ``freshness_days``,
    ``schema``) override the field; anything else overrides a fact.
    """
    record = copy.deepcopy(BY_ID[record_id])
    for key, value in overrides.items():
        if key in record:
            record[key] = value
        else:
            record["facts"][key] = value
    return record
