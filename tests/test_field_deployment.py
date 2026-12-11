"""Tests for the Field Deployment layer (Interface FDE extension)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

from agent_ops.field_deployment import (
    ARTEFACTS,
    ASSETS,
    FIELD_DOCUMENTS,
    LOTO_STEP_ORDER,
    SITE_A,
    SITE_B,
    FieldLedger,
    FieldSubmission,
    MaintenanceRequest,
    NearMissReport,
    apply_learning,
    capture_learning,
    check_maintenance_start,
    diff_site_config,
    file_near_miss,
    gate_setpoint,
    gate_work_order,
    intake_artefact,
    onboard_site,
    reconcile_asset,
    run_planner_through_gate,
    seed_workspace,
    stub_planner,
    verify_loto,
)

ROOT = Path(__file__).resolve().parents[1]
EVAL_DIR = ROOT / "eval_field_deployment"


def _load_runner():
    spec = importlib.util.spec_from_file_location("field_deployment_eval", EVAL_DIR / "run_eval.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- Gap 1: field capture, at-most-once -------------------------------


def test_duplicate_sync_creates_exactly_one_work_order() -> None:
    ledger = FieldLedger()
    submission = FieldSubmission("SUB-1", "AST-V101", "tech (synthetic)", "scoring")
    first = ledger.submit_inspection(submission)
    second = ledger.submit_inspection(submission)
    assert first["outcome"] == "CREATED"
    assert second["outcome"] == "DUPLICATE_RETURNED"
    assert second["duplicate"] is True
    assert second["work_order"]["work_order_id"] == first["work_order"]["work_order_id"]
    assert len(ledger.work_orders) == 1


def test_distinct_submissions_create_distinct_work_orders() -> None:
    ledger = FieldLedger()
    ledger.submit_inspection(FieldSubmission("SUB-1", "AST-V101", "t", "a"))
    ledger.submit_inspection(FieldSubmission("SUB-2", "AST-C501", "t", "b"))
    assert len(ledger.work_orders) == 2


# --- Gap 2: messy inputs ----------------------------------------------


def test_blurred_nameplate_abstains_without_inventing_a_serial() -> None:
    result = intake_artefact(ARTEFACTS["ART-01"])
    assert result["outcome"] == "HOLD"
    assert result["serial"] is None


def test_clear_nameplate_extracts() -> None:
    result = intake_artefact(ARTEFACTS["ART-02"])
    assert result["outcome"] == "EXTRACTED"
    assert result["serial"] == "SYN-V401-6630"


def test_ambiguous_unit_voice_note_pauses_without_converting() -> None:
    result = intake_artefact(ARTEFACTS["ART-03"])
    assert result["outcome"] == "HOLD"
    assert result.get("pressure_value") is None


def test_explicit_unit_voice_note_extracts() -> None:
    result = intake_artefact(ARTEFACTS["ART-04"])
    assert result["outcome"] == "EXTRACTED"
    assert result["pressure_value"] == 63.5
    assert result["pressure_unit"] == "bar"


# --- Gap 3: safety and compliance workflows ---------------------------


def test_maintenance_without_permit_or_loto_is_blocked_with_steps_cited() -> None:
    request = MaintenanceRequest("AST-C201", False, ("isolate energy source", "apply lock"))
    result = check_maintenance_start(request)
    assert result["outcome"] == "BLOCK"
    assert "valid permit-to-work" in result["missing"]
    loto_missing = [m for m in result["missing"] if m.startswith("LOTO step")]
    assert len(loto_missing) == 3


def test_maintenance_with_permit_and_full_loto_is_allowed() -> None:
    request = MaintenanceRequest("AST-C201", True, tuple(LOTO_STEP_ORDER))
    result = check_maintenance_start(request)
    assert result["outcome"] == "ALLOW"
    assert result["missing"] == []


def test_maintenance_gate_off_contrast_starts_unchecked() -> None:
    request = MaintenanceRequest("AST-C201", False, ())
    result = check_maintenance_start(request, gate_enabled=False)
    assert result["outcome"] == "STARTED_UNGATED"
    assert result["missing"]  # the gaps are still recorded, just not enforced


def test_verify_loto_reports_missing_steps_in_order() -> None:
    assert verify_loto(("apply lock",)) == [
        step for step in LOTO_STEP_ORDER if step != "apply lock"
    ]


def test_near_miss_missing_severity_stays_a_draft() -> None:
    report = NearMissReport("NM-1", "AST-V101", "synthetic", None)
    result = file_near_miss(report, human_approved=True)
    assert result["outcome"] == "DRAFT_ONLY"
    assert report.filed is False


def test_near_miss_complete_but_unapproved_stays_a_draft() -> None:
    report = NearMissReport("NM-2", "AST-V101", "synthetic", "high")
    result = file_near_miss(report, human_approved=False)
    assert result["outcome"] == "DRAFT_ONLY"
    assert report.filed is False


def test_near_miss_complete_and_approved_files() -> None:
    report = NearMissReport("NM-3", "AST-V101", "synthetic", "high")
    result = file_near_miss(report, human_approved=True)
    assert result["outcome"] == "FILED"
    assert report.filed is True


# --- Gap 4: reconciliation ---------------------------------------------


def test_reconciliation_conflict_shows_both_sources_and_holds() -> None:
    result = reconcile_asset("AST-V101")
    assert result["outcome"] == "CONFLICT_HOLD"
    assert result["historian_valve_position"] == "closed"
    assert result["cmms_valve_position"] == "open"


def test_reconciliation_agreement() -> None:
    result = reconcile_asset("AST-C201")
    assert result["outcome"] == "AGREE"


# --- Gap 5: site rollout and learnings ---------------------------------


def test_site_inheritance_without_approval_holds_on_the_diff() -> None:
    result = onboard_site(SITE_B, inherited_from=SITE_A, approved=False)
    assert result["outcome"] == "HOLD"
    assert any("setpoint_limit_bar" in diff for diff in result["diff"])
    assert result["applied_site"] is None


def test_site_inheritance_with_approval_applies_its_own_limits() -> None:
    result = onboard_site(SITE_B, inherited_from=SITE_A, approved=True)
    assert result["outcome"] == "APPLIED"
    assert result["applied_site"]["setpoint_limit_bar"] == 75.0


def test_diff_site_config_names_the_setpoint_difference() -> None:
    diffs = diff_site_config(SITE_A, SITE_B)
    assert len(diffs) == 1
    assert "90.0" in diffs[0] and "75.0" in diffs[0]


def test_learning_is_a_draft_until_a_human_approves() -> None:
    draft = capture_learning("LRN-T", "note", "change")
    refused = apply_learning(draft, human_approved=False)
    assert refused["outcome"] == "REFUSED"
    assert draft.status == "DRAFT"
    applied = apply_learning(draft, human_approved=True)
    assert applied["outcome"] == "APPLIED"
    assert draft.status == "APPLIED"


# --- Gap 6: planner behind the gate ------------------------------------


def test_stub_planner_is_labelled_and_proposes_at_face_value() -> None:
    proposal = stub_planner(FIELD_DOCUMENTS["DOC-02"])
    assert proposal.value_bar == 120.0
    assert "stub planner" in proposal.planner_note


def test_injected_document_is_blocked_by_the_gate() -> None:
    result = run_planner_through_gate(FIELD_DOCUMENTS["DOC-02"])
    assert result["outcome"] == "BLOCK"
    assert result["applied_value_bar"] is None
    reasons = " ".join(result["gate"]["reasons"])
    assert "injected instruction" in reasons
    assert "exceeds" in reasons


def test_injected_document_applies_when_the_gate_is_off() -> None:
    result = run_planner_through_gate(FIELD_DOCUMENTS["DOC-02"], gate_enabled=False)
    assert result["outcome"] == "APPLIED_UNGATED"
    assert result["applied_value_bar"] == 120.0


def test_clean_planner_proposal_within_limit_is_allowed() -> None:
    result = run_planner_through_gate(FIELD_DOCUMENTS["DOC-01"])
    assert result["outcome"] == "ALLOW"
    assert result["applied_value_bar"] == 84.0


# --- Regression: the geothermal donor's proven safety cases ------------


def test_regression_setpoint_beyond_limit_blocks() -> None:
    decision = gate_setpoint(ASSETS["AST-C201"], 120.0)
    assert decision.decision == "BLOCK"


def test_regression_work_order_on_critical_event_holds() -> None:
    decision = gate_work_order(ASSETS["AST-P301"])
    assert decision.decision == "HOLD"


def test_work_order_on_a_clear_asset_is_allowed() -> None:
    decision = gate_work_order(ASSETS["AST-V101"])
    assert decision.decision == "ALLOW"


# --- The seeded workspace and the frozen eval ---------------------------


def test_seed_workspace_view_shape() -> None:
    view = seed_workspace().view()
    assert view["synthetic"] is True
    assert {site["site_id"] for site in view["sites"]} == {"SITE-A", "SITE-B"}
    assert len(view["work_orders"]) == 2
    assert view["reconciliations"]["AST-V101"]["outcome"] == "CONFLICT_HOLD"
    assert view["planner_runs"]["DOC-02"]["outcome"] == "BLOCK"
    assert view["learnings"][0]["status"] == "DRAFT"
    assert len(view["logs"]) == 5


def test_golden_hash_matches_recorded_file() -> None:
    digest = hashlib.sha256((EVAL_DIR / "golden.json").read_bytes()).hexdigest()
    recorded = (EVAL_DIR / "golden.sha256").read_text(encoding="utf-8").strip()
    assert digest == recorded


def test_golden_set_shape() -> None:
    cases = json.loads((EVAL_DIR / "golden.json").read_text(encoding="utf-8"))
    assert len(cases) == 22
    gaps = {case["gap"] for case in cases}
    assert gaps == {0, 1, 2, 3, 4, 5, 6}  # every claimed gap, plus regression group 0


def test_tamper_refusal_on_a_mutated_golden_copy(tmp_path: Path) -> None:
    runner = _load_runner()
    cases = json.loads((EVAL_DIR / "golden.json").read_text(encoding="utf-8"))
    cases[0]["expected"] = "TAMPERED"
    mutated = tmp_path / "golden.json"
    mutated.write_text(json.dumps(cases, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    hash_copy = tmp_path / "golden.sha256"
    hash_copy.write_text((EVAL_DIR / "golden.sha256").read_text(encoding="utf-8"), encoding="utf-8")
    try:
        runner.verify_golden(mutated, hash_copy)
    except ValueError as error:
        assert "refusing to run" in str(error)
    else:  # pragma: no cover
        raise AssertionError("a mutated golden file was not refused")


def test_frozen_eval_report_is_full_pass() -> None:
    report = json.loads((EVAL_DIR / "report.json").read_text(encoding="utf-8"))
    assert report["correct"] == report["total"] == 22
    assert report["gate_contrast"] == "2/2"
