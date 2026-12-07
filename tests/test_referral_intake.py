"""Tests for the Referral Intake Pack (agent_ops.referral_intake).

Everything here is synthetic: invented names, SYN-MRN identifiers,
555 phone numbers, and one invalid 900-series SSN-shaped string.
The PHI tests assert the pack's central safety invariant — no PHI
value appears in any public surface — against those synthetic
values.
"""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from agent_ops.referral_intake import (
    CORPUS_A,
    CORPUS_B,
    CUSTOMER_A_CONFIG,
    CUSTOMER_B_CONFIG,
    PHI_FIELDS,
    SCREENED,
    Deployment,
    IntakeConfig,
    IntakeError,
    Workspace,
    amend_document,
    extract_fields,
    health_report,
    phi_leak_scan,
    process_document,
    run_acceptance,
    run_candidate,
    scan_free_text,
    screen_text,
    seed_workspace,
)

DOCS_A = {doc.doc_id: doc for doc in CORPUS_A}
DOCS_B = {doc.doc_id: doc for doc in CORPUS_B}
ALL_DOCS = CORPUS_A + CORPUS_B


def test_clean_document_extracts_every_field_with_citation() -> None:
    result = process_document(DOCS_A["A-01"], CUSTOMER_A_CONFIG)
    assert result.route == "auto_processed"
    assert result.reasons == []
    for extraction in result.fields:
        assert extraction.value == DOCS_A["A-01"].truth[extraction.field_key]
        assert extraction.confidence == 0.97
        assert extraction.citation_line is not None
        assert extraction.value in (extraction.citation_text or "")


def test_missing_required_field_routes_to_review_and_names_it() -> None:
    # A-03 states its payer under "Insurer:", a label the extractor
    # does not know: the required payer field is missing.
    result = process_document(DOCS_A["A-03"], CUSTOMER_A_CONFIG)
    assert result.route == "review"
    assert "missing_required_field: payer" in result.reasons


def test_low_confidence_required_field_routes_to_review() -> None:
    # A-04's date of birth is smudged ("March 12, 19xx"): extracted,
    # but at malformed-shape confidence, below the 0.80 threshold.
    result = process_document(DOCS_A["A-04"], CUSTOMER_A_CONFIG)
    dob = next(f for f in result.fields if f.field_key == "patient_dob")
    assert dob.confidence == 0.55
    assert "malformed" in dob.flags
    assert result.route == "review"
    assert any("patient_dob" in reason for reason in result.reasons)


def test_conflicting_values_flag_and_route_to_review() -> None:
    result = process_document(DOCS_A["A-06"], CUSTOMER_A_CONFIG)
    provider = next(f for f in result.fields if f.field_key == "referring_provider")
    assert provider.value == "Dr. Alan Example, MD"  # first value kept
    assert provider.confidence == 0.60
    assert "conflict" in provider.flags
    assert result.route == "review"


def test_phi_in_free_text_routes_to_review_and_is_screened() -> None:
    doc = DOCS_A["A-05"]
    assert scan_free_text(doc) == ["ssn_shaped"]
    result = process_document(doc, CUSTOMER_A_CONFIG)
    assert result.route == "review"
    assert "phi_in_free_text: ssn_shaped" in result.reasons
    blob = json.dumps(result.view(), sort_keys=True)
    assert "900-70-1234" not in blob
    assert SCREENED in (result.view()["notes"] or "")


def test_no_phi_value_appears_in_any_public_surface() -> None:
    ws = seed_workspace()
    surfaces = [json.dumps(ws.view(), sort_keys=True)] + list(ws.logs)
    assert phi_leak_scan(surfaces, ALL_DOCS) == 0
    # The scan itself is not vacuous: the raw document text does
    # carry the synthetic PHI values.
    assert phi_leak_scan([DOCS_A["A-01"].text], ALL_DOCS) > 0


def test_phi_fields_are_screened_in_field_views() -> None:
    result = process_document(DOCS_A["A-01"], CUSTOMER_A_CONFIG)
    for view in result.view()["fields"]:
        if view["field"] in PHI_FIELDS:
            assert view["value"] == SCREENED
            assert view["citation_text"] == SCREENED
            assert view["phi"] is True


def test_screen_text_replaces_known_values_and_shapes() -> None:
    out = screen_text("Call Jane Synthetic-Alpha re SYN-MRN-1001, SSN 900-70-1234", ())
    assert "Jane Synthetic-Alpha" in out  # unknown to the screener without values
    assert "SYN-MRN-1001" not in out
    assert "900-70-1234" not in out
    out = screen_text("Call Jane Synthetic-Alpha", ("Jane Synthetic-Alpha",))
    assert "Jane Synthetic-Alpha" not in out


def test_acceptance_bar_and_numbers_for_customer_a() -> None:
    report, _ = run_acceptance(CUSTOMER_A_CONFIG, CORPUS_A)
    assert report.passed
    assert report.fields_graded == 80
    assert report.fields_correct == 77
    assert report.field_accuracy == pytest.approx(0.9625)
    assert report.routing_accuracy == 1.0
    assert report.phi_leaks == 0


def test_config_validation_rejects_required_outside_schema() -> None:
    with pytest.raises(ValidationError):
        IntakeConfig(
            customer_id="CUST-X",
            customer_name="Bad Config (synthetic)",
            document_types=["referral_form"],
            field_schema=["patient_name"],
            required_fields=["payer"],
            review_threshold=0.8,
        )
    with pytest.raises(ValidationError):
        IntakeConfig(
            customer_id="CUST-X",
            customer_name="Bad Config (synthetic)",
            document_types=["referral_form"],
            field_schema=["not_a_field"],
            required_fields=["not_a_field"],
            review_threshold=0.8,
        )


def test_deployment_gates_hold_without_frozen_config_and_acceptance() -> None:
    deployment = Deployment(config=CUSTOMER_B_CONFIG)
    deployment.advance()  # discovery -> config
    with pytest.raises(IntakeError, match="not frozen"):
        deployment.advance()
    deployment.freeze_config()
    deployment.advance()  # config -> shadow
    with pytest.raises(IntakeError, match="HELD at shadow"):
        deployment.advance()
    assert deployment.stage == "shadow"  # a refused advance changes nothing


def test_failed_acceptance_holds_the_go_live_gate() -> None:
    config_c = CUSTOMER_A_CONFIG.model_copy(
        update={
            "customer_id": "CUST-C",
            "field_schema": CUSTOMER_A_CONFIG.field_schema + ["insurance_member_id"],
            "required_fields": CUSTOMER_A_CONFIG.required_fields + ["insurance_member_id"],
        }
    )
    deployment = Deployment(config=config_c)
    deployment.advance()
    deployment.freeze_config()
    deployment.advance()
    report, _ = run_acceptance(config_c, CORPUS_A)
    assert not report.passed
    assert report.routing_accuracy == pytest.approx(0.625)
    deployment.record_acceptance(report)
    with pytest.raises(IntakeError, match="HELD at shadow"):
        deployment.advance()
    assert deployment.stage == "shadow"


def test_second_customer_onboards_config_only() -> None:
    # Same engine, second config: routing follows B's own rules.
    b04 = process_document(DOCS_B["B-04"], CUSTOMER_B_CONFIG)
    assert b04.route == "auto_processed"  # malformed phone is optional for B
    assert any("contact_phone" in w for w in b04.warnings)
    b05 = process_document(DOCS_B["B-05"], CUSTOMER_B_CONFIG)
    assert b05.route == "review"
    assert any("unsupported_document_type" in r for r in b05.reasons)
    report_b, _ = run_acceptance(CUSTOMER_B_CONFIG, CORPUS_B)
    assert report_b.passed and report_b.fields_correct == 40


def test_review_creates_a_candidate_case_that_grades_clean() -> None:
    ws = Workspace()
    ws.add_customer(CUSTOMER_A_CONFIG, CORPUS_A)
    ws.process("CUST-A")
    case = ws.review(
        "CUST-A", "A-03", {"payer": "Synthetic Health Plan B"}, reviewer="reviewer (human)"
    )
    ok, failures = run_candidate(case, CUSTOMER_A_CONFIG)
    assert ok, failures
    assert case.expected_route == "auto_processed"
    with pytest.raises(IntakeError, match="already reviewed"):
        ws.review("CUST-A", "A-03", {"payer": "Synthetic Health Plan B"}, reviewer="again")


def test_amend_document_replaces_and_appends_canonical_lines() -> None:
    amended = amend_document(DOCS_A["A-06"], {"referring_provider": "Dr. Alan Example, MD"})
    fields = {f.field_key: f for f in extract_fields(amended, CUSTOMER_A_CONFIG)}
    assert fields["referring_provider"].confidence == 0.97  # the conflict is resolved
    assert amended.truth["referring_provider"] == "Dr. Alan Example, MD"


def test_regression_gate_refuses_bad_change_and_applies_good_one() -> None:
    ws = seed_workspace()
    bad = CUSTOMER_A_CONFIG.model_copy(update={"review_threshold": 0.99})
    with pytest.raises(IntakeError, match="regression gate"):
        ws.propose_config_change("CUST-A", bad)
    assert ws.deployment("CUST-A").config.review_threshold == 0.80
    assert ws.deployment("CUST-A").stage == "go_live"
    good = CUSTOMER_A_CONFIG.model_copy(update={"review_threshold": 0.85})
    ws.propose_config_change("CUST-A", good)
    assert ws.deployment("CUST-A").config.review_threshold == 0.85
    # A live deployment returns to shadow to re-clear acceptance.
    assert ws.deployment("CUST-A").stage == "shadow"
    assert ws.deployment("CUST-A").acceptance is None


def test_health_report_matches_seeded_rollups() -> None:
    ws = seed_workspace()
    health_a = ws.health("CUST-A")
    assert health_a["documents_processed"] == 8
    assert health_a["auto_process_rate"] == 0.375
    assert health_a["review_backlog"] == 3  # two of five reviews completed
    assert health_a["extraction_drift"] == pytest.approx(0.0682)
    assert health_a["drift_flag"] is True
    assert health_a["rollback_recommended"] is True
    health_b = ws.health("CUST-B")
    assert health_b["drift_flag"] is False
    assert health_b["rollback_recommended"] is False


def test_health_report_of_empty_stream_is_zeroed() -> None:
    report = health_report([], [])
    assert report["documents_processed"] == 0
    assert report["rollback_recommended"] is False


def test_seeded_workspace_states() -> None:
    ws = seed_workspace()
    assert ws.deployment("CUST-A").stage == "go_live"
    assert ws.deployment("CUST-A").acceptance is not None
    assert ws.deployment("CUST-A").acceptance.passed
    assert ws.deployment("CUST-B").stage == "shadow"
    assert ws.deployment("CUST-B").acceptance is None
    assert [c.candidate_id for c in ws.candidates] == ["CAND-01", "CAND-02"]
    assert len(ws.logs) == 13
