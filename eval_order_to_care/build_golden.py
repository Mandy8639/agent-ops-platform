"""Build the frozen Order-to-Care eval set.

Expectations are hand-written from the message layouts and rules in
``agent_ops.order_to_care`` (the HL7-shaped segment layout, the
FHIR-shaped field paths, the payer-rule outcomes, the fan-out
receipt semantics), never copied from a run of the code.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

HL7_CLEAN = (
    "MSH|^~\\&|ORDERING|CLINIC\n"
    "PID|1||SYN-1001||Synthetic Patient One\n"
    "ORC|NW|ORD-1001\n"
    "OBR|1|ORD-1001^E1390^Oxygen concentrator, stationary|Payer A|Dr. Synthetic"
)
HL7_NO_ORC = (
    "MSH|^~\\&|ORDERING|CLINIC\n"
    "PID|1||SYN-1001||Synthetic Patient One\n"
    "OBR|1|ORD-1001^E1390^Oxygen concentrator, stationary|Payer A|Dr. Synthetic"
)
HL7_REAL_ID = HL7_CLEAN.replace("SYN-1001", "MRN-884120")

FHIR_CLEAN = {
    "resourceType": "ServiceRequest",
    "id": "ORD-1002",
    "subject": {"reference": "Patient/SYN-1002"},
    "code": {"coding": [{"code": "E0601", "display": "CPAP device"}]},
    "insurance": [{"display": "Payer B"}],
    "requester": {"display": "Dr. Synthetic"},
}
FHIR_NO_INSURANCE = {k: v for k, v in FHIR_CLEAN.items() if k != "insurance"}

ORDER_A = {
    "order_id": "ORD-1001",
    "patient_ref": "SYN-1001",
    "item_code": "E1390",
    "item_description": "Oxygen concentrator, stationary",
    "payer": "Payer A",
    "ordering_provider": "Dr. Synthetic",
    "source_format": "hl7",
}
ORDER_B = {
    **ORDER_A,
    "order_id": "ORD-1002",
    "patient_ref": "SYN-1002",
    "item_code": "E0601",
    "item_description": "CPAP device",
    "payer": "Payer B",
    "source_format": "fhir",
}

PAYER_A = {
    "required_fields": ["patient_ref", "item_code", "ordering_provider"],
    "auth_required": True,
}
PAYER_B = {
    "required_fields": ["patient_ref", "item_code", "ordering_provider"],
    "auth_required": False,
}
PAYER_NEEDS_DX = {
    "required_fields": ["patient_ref", "item_code", "diagnosis_code"],
    "auth_required": False,
}

CASES: list[dict] = [
    {
        "id": "OC-001",
        "kind": "intake_ok",
        "category": "hl7_intake_clean",
        "message": HL7_CLEAN,
        "expect": {"record": ORDER_A},
    },
    {
        "id": "OC-002",
        "kind": "intake_ok",
        "category": "fhir_intake_clean",
        "message": FHIR_CLEAN,
        "expect": {"record": ORDER_B},
    },
    {
        "id": "OC-003",
        "kind": "intake_error",
        "category": "hl7_missing_segment",
        "message": HL7_NO_ORC,
        "expect": {"error_contains": "missing segment ORC"},
    },
    {
        "id": "OC-004",
        "kind": "intake_error",
        "category": "nonsynthetic_identifier_rejected",
        "message": HL7_REAL_ID,
        "expect": {"error_contains": "not a synthetic"},
    },
    {
        "id": "OC-005",
        "kind": "intake_error",
        "category": "fhir_missing_field",
        "message": FHIR_NO_INSURANCE,
        "expect": {"error_contains": "missing field insurance[0].display"},
    },
    {
        "id": "OC-006",
        "kind": "rules",
        "category": "payer_ready",
        "order": ORDER_B,
        "payer_config": PAYER_B,
        "expect": {"status": "READY", "route": "fanout", "missing_fields": []},
    },
    {
        "id": "OC-007",
        "kind": "rules",
        "category": "payer_prior_auth",
        "order": ORDER_A,
        "payer_config": PAYER_A,
        "expect": {"status": "PRIOR_AUTH", "route": "prior_auth", "missing_fields": []},
    },
    {
        "id": "OC-008",
        "kind": "rules",
        "category": "payer_missing_info",
        "order": ORDER_B,
        "payer_config": PAYER_NEEDS_DX,
        "expect": {
            "status": "MISSING_INFO",
            "route": "chase_requester",
            "missing_fields": ["diagnosis_code"],
        },
    },
    {
        "id": "OC-009",
        "kind": "rules",
        "category": "payer_unconfigured_gap",
        "order": {**ORDER_B, "payer": "Payer Unconfigured"},
        "payer_config": None,
        "expect": {"status": "GAP_FLAG", "route": "human_review", "missing_fields": []},
    },
    {
        "id": "OC-010",
        "kind": "fanout",
        "category": "fanout_all_delivered",
        "order": ORDER_A,
        "targets": {"ehr": True, "billing": True, "payer_portal": True},
        "expect": {"overall": "DELIVERED", "statuses": ["DELIVERED", "DELIVERED", "DELIVERED"]},
    },
    {
        "id": "OC-011",
        "kind": "fanout",
        "category": "fanout_failure_isolated",
        "order": ORDER_A,
        "targets": {"ehr": True, "billing": False, "payer_portal": True},
        "expect": {"overall": "PARTIAL", "statuses": ["DELIVERED", "FAILED", "DELIVERED"]},
    },
    {
        "id": "OC-012",
        "kind": "fanout_retry",
        "category": "fanout_retry_idempotent",
        "order": ORDER_A,
        "first_targets": {"ehr": True, "billing": False, "payer_portal": True},
        "retry_targets": {"ehr": True, "billing": True, "payer_portal": True},
        "expect": {
            "first_overall": "PARTIAL",
            "retry_overall": "DELIVERED",
            "retry_statuses": ["DELIVERED", "DELIVERED", "DELIVERED"],
            "retry_duplicates": [True, False, True],
            "ledger_size": 3,
        },
    },
    {
        "id": "OC-013",
        "kind": "diagnose",
        "category": "diagnose_stalled_layer",
        "layers": [
            {"layer": "intake", "state": "ok", "evidence": "212 messages accepted today"},
            {"layer": "extraction", "state": "ok", "evidence": "field accuracy unchanged"},
            {
                "layer": "payer_rules",
                "state": "stalled",
                "evidence": "38 orders queued, all GAP_FLAG",
            },
            {"layer": "fanout_ehr", "state": "ok", "evidence": "no failures"},
            {"layer": "fanout_billing", "state": "ok", "evidence": "no failures"},
            {"layer": "fanout_portal", "state": "ok", "evidence": "no submissions"},
        ],
        "expect": {
            "verdict": "FAULT",
            "layer": "payer_rules",
            "healthy_before": ["intake", "extraction"],
        },
    },
    {
        "id": "OC-014",
        "kind": "diagnose",
        "category": "diagnose_healthy",
        "layers": [
            {"layer": name, "state": "ok", "evidence": "ok"}
            for name in [
                "intake",
                "extraction",
                "payer_rules",
                "fanout_ehr",
                "fanout_billing",
                "fanout_portal",
            ]
        ],
        "expect": {
            "verdict": "NO_FAULT_FOUND",
            "layer": None,
            "healthy_before": [
                "intake",
                "extraction",
                "payer_rules",
                "fanout_ehr",
                "fanout_billing",
                "fanout_portal",
            ],
        },
    },
]


def main() -> None:
    payload = json.dumps(CASES, indent=2, sort_keys=True) + "\n"
    (HERE / "golden.json").write_text(payload)
    digest = hashlib.sha256(payload.encode()).hexdigest()
    (HERE / "golden.sha256").write_text(digest + "\n")
    print(f"wrote golden.json ({len(CASES)} cases) sha256 {digest}")


if __name__ == "__main__":
    main()
