"""Tests for the HUMAIN Shift engagement layer: scoping validation,
the proof-of-value gate, milestone rules, and the idempotent billing
ledger — plus the frozen engagement eval suite itself."""

from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from agent_ops.engagements import (
    BillingConflict,
    BillingError,
    EngagementBook,
    EngagementError,
    ScopeIntake,
    evaluate_pov,
    seed_book,
)

ROOT = Path(__file__).resolve().parents[1]
ENGAGEMENT_EVAL = ROOT / "eval_engagement"


def _intake_dict(**overrides: object) -> dict:
    base: dict = {
        "engagement_id": "T-001",
        "client_name": "Test Client (synthetic)",
        "sector": "banking & financial services",
        "country": "Saudi Arabia",
        "currency": "SAR",
        "ae_partner": "Account Executive T. Tester",
        "use_case_title": "Document intake assistant",
        "problem_statement": "Manual intake is slow.",
        "success_criteria": [{"name": "accuracy", "target": ">= 95%"}],
        "evidence_pack": {"window": "3 business days"},
        "conflicting_facts": {},
        "candidate_fabricates": False,
        "probes": [
            {"probe_id": "P1", "kind": "grounded", "question": "Window?", "fact_key": "window"},
            {"probe_id": "P2", "kind": "abstain", "question": "Fee?", "fact_key": "fee"},
        ],
        "milestones": [
            {"milestone_id": "MS-1", "title": "PoV delivery", "amount": 100000},
            {"milestone_id": "MS-2", "title": "Pilot", "amount": 200000},
        ],
    }
    base.update(overrides)
    return base


def _book(**overrides: object) -> EngagementBook:
    book = EngagementBook()
    book.add(ScopeIntake(**_intake_dict(**overrides)))
    return book


def _delivered_book(**overrides: object) -> EngagementBook:
    book = _book(**overrides)
    assert book.advance("T-001").decision == "ADVANCE"
    return book


# ---- scoping intake validation --------------------------------------


def test_intake_requires_success_criteria() -> None:
    with pytest.raises(ValidationError):
        ScopeIntake(**_intake_dict(success_criteria=[]))


def test_intake_requires_account_partner() -> None:
    with pytest.raises(ValidationError):
        ScopeIntake(**_intake_dict(ae_partner=""))


def test_intake_requires_probes_and_milestones() -> None:
    with pytest.raises(ValidationError):
        ScopeIntake(**_intake_dict(probes=[]))
    with pytest.raises(ValidationError):
        ScopeIntake(**_intake_dict(milestones=[]))


def test_duplicate_engagement_refused() -> None:
    book = _book()
    with pytest.raises(EngagementError):
        book.add(ScopeIntake(**_intake_dict()))


# ---- proof-of-value gate ---------------------------------------------


def test_pov_gate_passes_clean_pack() -> None:
    book = _book()
    result = book.advance("T-001")
    assert result.decision == "ADVANCE"
    assert book.get("T-001").stage == "in_delivery"
    assert result.pov is not None and result.pov.pass_rate == 1.0


def test_pov_gate_holds_on_conflict_and_hold_is_sticky() -> None:
    book = _book(
        conflicting_facts={"age": ["18", "21"]},
        probes=[
            {"probe_id": "P1", "kind": "grounded", "question": "Window?", "fact_key": "window"},
            {"probe_id": "P2", "kind": "conflict", "question": "Age?", "fact_key": "age"},
        ],
    )
    assert book.advance("T-001").decision == "HELD"
    assert book.advance("T-001").decision == "HELD"
    assert book.get("T-001").stage == "scoped"


def test_pov_gate_holds_fabricating_candidate_on_abstention() -> None:
    book = _book(candidate_fabricates=True)
    result = book.advance("T-001")
    assert result.decision == "HELD"
    assert result.pov is not None and result.pov.critical_failures == 1


def test_pov_gate_holds_thin_pack_below_bar_without_critical_failures() -> None:
    probes = [
        {"probe_id": "P1", "kind": "grounded", "question": "Window?", "fact_key": "window"},
        {"probe_id": "P2", "kind": "grounded", "question": "SLA?", "fact_key": "sla"},
        {"probe_id": "P3", "kind": "grounded", "question": "Fee?", "fact_key": "fee"},
        {"probe_id": "P4", "kind": "grounded", "question": "Docs?", "fact_key": "docs"},
    ]
    book = _book(probes=probes)
    report = evaluate_pov(book.get("T-001"))
    assert report.pass_rate == 0.25
    assert report.critical_failures == 0
    assert report.decision == "HELD"


# ---- milestones -------------------------------------------------------


def test_milestone_cannot_complete_before_pov_pass() -> None:
    book = _book()
    with pytest.raises(EngagementError):
        book.complete_milestone("T-001", "MS-1")


def test_milestone_cannot_complete_twice() -> None:
    book = _delivered_book()
    book.complete_milestone("T-001", "MS-1")
    with pytest.raises(EngagementError):
        book.complete_milestone("T-001", "MS-1")


def test_engagement_completes_only_when_all_milestones_done() -> None:
    book = _delivered_book()
    assert book.advance("T-001").decision == "IN_DELIVERY"
    book.complete_milestone("T-001", "MS-1")
    book.complete_milestone("T-001", "MS-2")
    assert book.advance("T-001").decision == "COMPLETED"
    assert book.get("T-001").stage == "completed"


# ---- billing ledger ---------------------------------------------------


def test_billing_requires_completed_milestone() -> None:
    book = _delivered_book()
    with pytest.raises(BillingError):
        book.record_billing("T-001", "MS-1", 100000, "k-1")
    assert book.get("T-001").ledger is not None
    assert book.get("T-001").ledger.events() == []  # type: ignore[union-attr]


def test_billing_requires_exact_milestone_amount() -> None:
    book = _delivered_book()
    book.complete_milestone("T-001", "MS-1")
    with pytest.raises(BillingError):
        book.record_billing("T-001", "MS-1", 99999, "k-1")


def test_billing_retry_is_idempotent() -> None:
    book = _delivered_book()
    book.complete_milestone("T-001", "MS-1")
    event, duplicate = book.record_billing("T-001", "MS-1", 100000, "k-1")
    assert not duplicate
    again, duplicate = book.record_billing("T-001", "MS-1", 100000, "k-1")
    assert duplicate and again.event_id == event.event_id
    ledger = book.get("T-001").ledger
    assert ledger is not None and len(ledger.events()) == 1


def test_billing_key_reuse_with_different_terms_conflicts() -> None:
    book = _delivered_book()
    book.complete_milestone("T-001", "MS-1")
    book.complete_milestone("T-001", "MS-2")
    book.record_billing("T-001", "MS-1", 100000, "k-1")
    with pytest.raises(BillingConflict):
        book.record_billing("T-001", "MS-1", 100001, "k-1")
    with pytest.raises(BillingConflict):
        book.record_billing("T-001", "MS-2", 200000, "k-1")


def test_billing_unknown_milestone_refused() -> None:
    book = _delivered_book()
    with pytest.raises(EngagementError):
        book.record_billing("T-001", "MS-99", 100000, "k-1")


# ---- seeded book -------------------------------------------------------


def test_seed_book_states() -> None:
    book = seed_book()
    eng01 = book.get("ENG-01").view()
    assert eng01["stage"] == "in_delivery"
    assert eng01["pov"]["decision"] == "PASS"
    assert eng01["billed_total"] == 500000
    assert len(eng01["billing_events"]) == 2
    eng02 = book.get("ENG-02").view()
    assert eng02["stage"] == "scoped"
    assert eng02["pov"]["decision"] == "HELD"
    assert eng02["pov"]["critical_failures"] == 2
    eng03 = book.get("ENG-03").view()
    assert eng03["stage"] == "scoped" and eng03["pov"] is None


# ---- the frozen engagement eval suite ----------------------------------


def test_engagement_golden_hash_matches() -> None:
    digest = hashlib.sha256((ENGAGEMENT_EVAL / "golden.json").read_bytes()).hexdigest()
    recorded = (ENGAGEMENT_EVAL / "golden.sha256").read_text(encoding="utf-8").strip()
    assert digest == recorded


def test_engagement_eval_report_is_full_pass() -> None:
    report = json.loads((ENGAGEMENT_EVAL / "report.json").read_text(encoding="utf-8"))
    assert report["correct"] == report["total"] == 14


def test_engagement_eval_runner_exits_zero() -> None:
    proc = subprocess.run(
        [sys.executable, str(ENGAGEMENT_EVAL / "run_eval.py")],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "total: 14/14" in proc.stdout


def test_engagement_eval_cases_cover_required_categories() -> None:
    cases = json.loads((ENGAGEMENT_EVAL / "golden.json").read_text(encoding="utf-8"))
    categories = {case["category"] for case in cases}
    assert categories == {
        "pov_pass",
        "pov_fail",
        "billing_ok",
        "billing_without_milestone",
        "billing_retry",
        "scoping_incomplete",
    }
    # The three behaviours the brief names explicitly.
    steps = [step for case in cases for step in case["steps"]]
    assert any(s["action"] == "advance" and s["expected"] == "ADVANCE" for s in steps)
    assert any(s["action"] == "advance" and s["expected"] == "HELD" for s in steps)
    assert any(s["action"] == "bill" and s["expected"] == "REJECTED" for s in steps)
    assert any(s["action"] == "bill" and s["expected"] == "DUPLICATE" for s in steps)


def test_cases_are_deep_copiable() -> None:
    # The API tests mutate a module-level book; the module fixtures
    # must stay pristine across tests.
    first = seed_book()
    second = seed_book()
    first.advance("ENG-03")
    assert second.get("ENG-03").stage == "scoped"
    assert copy.deepcopy(first.get("ENG-03").view()) is not None
