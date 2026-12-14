"""Unit tests for the Order-to-Care Deployment Pack."""

from __future__ import annotations

import pytest

from agent_ops.order_to_care import (
    FanoutBook,
    IntakeError,
    diagnose_rollout,
    evaluate_payer_rules,
    intake,
    parse_hl7_order,
)

HL7 = (
    "MSH|^~\\&|ORDERING|CLINIC\n"
    "PID|1||SYN-1001||Synthetic Patient One\n"
    "ORC|NW|ORD-1001\n"
    "OBR|1|ORD-1001^E1390^Oxygen concentrator, stationary|Payer A|Dr. Synthetic"
)

FHIR = {
    "resourceType": "ServiceRequest",
    "id": "ORD-1002",
    "subject": {"reference": "Patient/SYN-1002"},
    "code": {"coding": [{"code": "E0601", "display": "CPAP device"}]},
    "insurance": [{"display": "Payer B"}],
    "requester": {"display": "Dr. Synthetic"},
}

PAYER = {"required_fields": ["patient_ref", "item_code"], "auth_required": False}


def test_hl7_and_fhir_normalize_to_the_same_shape():
    a = parse_hl7_order(HL7)
    b = intake(FHIR)
    assert set(a) == set(b)
    assert a["item_code"] == "E1390"
    assert b["source_format"] == "fhir"


def test_missing_segment_is_named():
    with pytest.raises(IntakeError, match="missing segment ORC"):
        parse_hl7_order(HL7.replace("ORC|NW|ORD-1001\n", ""))


def test_nonsynthetic_identifier_is_rejected():
    with pytest.raises(IntakeError, match="not a synthetic"):
        parse_hl7_order(HL7.replace("SYN-1001", "MRN-123"))


def test_fhir_missing_insurance_is_named():
    bad = {k: v for k, v in FHIR.items() if k != "insurance"}
    with pytest.raises(IntakeError, match="insurance"):
        intake(bad)


def test_unconfigured_payer_is_a_gap_not_a_rule():
    result = evaluate_payer_rules(intake(FHIR), None)
    assert result["status"] == "GAP_FLAG"
    assert result["route"] == "human_review"


def test_missing_required_field_is_named():
    order = intake(FHIR)
    config = {"required_fields": ["diagnosis_code"], "auth_required": False}
    result = evaluate_payer_rules(order, config)
    assert result["status"] == "MISSING_INFO"
    assert result["missing_fields"] == ["diagnosis_code"]


def test_auth_required_routes_to_prior_auth():
    order = parse_hl7_order(HL7)
    result = evaluate_payer_rules(order, {**PAYER, "auth_required": True})
    assert result["status"] == "PRIOR_AUTH"


def test_fanout_failure_is_isolated():
    book = FanoutBook()
    report = book.deliver(
        parse_hl7_order(HL7), {"ehr": True, "billing": False, "payer_portal": True}
    )
    assert report["overall"] == "PARTIAL"
    statuses = {r["target"]: r["status"] for r in report["receipts"]}
    assert statuses == {"ehr": "DELIVERED", "billing": "FAILED", "payer_portal": "DELIVERED"}


def test_fanout_retry_is_idempotent():
    book = FanoutBook()
    order = parse_hl7_order(HL7)
    book.deliver(order, {"ehr": True, "billing": False, "payer_portal": True})
    retry = book.deliver(order, {"ehr": True, "billing": True, "payer_portal": True})
    assert retry["overall"] == "DELIVERED"
    dups = {r["target"]: r["duplicate"] for r in retry["receipts"]}
    assert dups == {"ehr": True, "billing": False, "payer_portal": True}
    assert len(book) == 3


def test_diagnosis_names_first_unhealthy_layer():
    layers = [
        {"layer": "intake", "state": "ok", "evidence": "ok"},
        {"layer": "extraction", "state": "failed", "evidence": "confidence collapsed"},
        {"layer": "payer_rules", "state": "ok", "evidence": "ok"},
        {"layer": "fanout_ehr", "state": "ok", "evidence": "ok"},
        {"layer": "fanout_billing", "state": "ok", "evidence": "ok"},
        {"layer": "fanout_portal", "state": "ok", "evidence": "ok"},
    ]
    result = diagnose_rollout(layers)
    assert result["verdict"] == "FAULT"
    assert result["layer"] == "extraction"
    assert result["healthy_before"] == ["intake"]


def test_diagnosis_healthy_rollout():
    layers = [
        {"layer": n, "state": "ok", "evidence": "ok"}
        for n in [
            "intake",
            "extraction",
            "payer_rules",
            "fanout_ehr",
            "fanout_billing",
            "fanout_portal",
        ]
    ]
    assert diagnose_rollout(layers)["verdict"] == "NO_FAULT_FOUND"
