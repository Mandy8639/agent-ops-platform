"""Order-to-Care Deployment Pack: the document pipeline a forward
deployed engineer rolls out inside a specialty provider's operations.

This extension models the order-to-care back office — an order
arrives (by fax-shaped intake, an HL7 v2-shaped message, or a
FHIR-shaped JSON resource), is normalized into one order record,
checked against the rules of the patient's payer, and fanned out to
the systems of record (EHR, billing, payer portal):

- **Message-shaped intake** — an HL7 v2-style pipe-delimited message
  and a FHIR-style ServiceRequest JSON both normalize into the same
  order record. A malformed message is rejected with the failing
  segment or field named; a patient reference that is not a synthetic
  ``SYN-`` identifier is rejected outright, so no real-looking
  identifier can enter the pipeline.
- **Per-payer rules** — each configured payer carries its required
  fields and whether a prior authorization is needed. An order for
  an unconfigured payer is flagged as an explicit GAP and routed to
  a human; a rule is never invented. A configured payer with a
  missing required field returns MISSING_INFO with the fields named.
- **Fan-out with receipts** — delivery to each target produces a
  receipt. One target's failure is isolated: the others still
  deliver. Retrying a delivery is idempotent — a target that already
  delivered returns its original receipt instead of delivering twice.
- **Rollout diagnosis** — a stalled rollout is scoped layer by
  layer, in pipeline order; the tool names the first layer that is
  not healthy, the evidence for it, and the layers verified healthy
  before it. A rollout with every layer healthy returns
  NO_FAULT_FOUND.

Everything is synthetic: invented orders, SYN- prefixed identifiers,
in-memory stand-ins for the EHR, billing system and payer portal.
Handling an HL7-shaped or FHIR-shaped message here is message-shape
handling on synthetic data — it is not an EHR integration, not
healthcare production experience, and not HIPAA evidence.
"""

from __future__ import annotations

import hashlib
from typing import Any

# ---------------------------------------------------------------------------
# Intake: HL7 v2-shaped and FHIR-shaped messages -> one order record.
#
# The HL7-shaped layout used here (a deliberate subset):
#   MSH|^~\&|...
#   PID|1||<patient_ref>||<patient_name>
#   ORC|NW|<order_id>
#   OBR|1|<order_id>^<item_code>^<item_description>|<payer>|<ordering_provider>
# ---------------------------------------------------------------------------

REQUIRED_HL7_SEGMENTS = ["MSH", "PID", "ORC", "OBR"]


class IntakeError(Exception):
    """Raised when a message cannot be normalized into an order."""


def _require_synthetic(patient_ref: str) -> None:
    if not patient_ref.startswith("SYN-"):
        raise IntakeError(
            f"patient reference {patient_ref!r} is not a synthetic SYN- identifier; rejected"
        )


def parse_hl7_order(message: str) -> dict[str, Any]:
    """Normalize an HL7 v2-shaped order message into an order record.

    Raises IntakeError naming the failing segment or field.
    """
    segments: dict[str, list[str]] = {}
    for line in message.strip().splitlines():
        if not line.strip():
            continue
        fields = line.split("|")
        segments[fields[0]] = fields
    for name in REQUIRED_HL7_SEGMENTS:
        if name not in segments:
            raise IntakeError(f"missing segment {name}")
    pid = segments["PID"]
    if len(pid) < 4 or not pid[3]:
        raise IntakeError("PID missing patient reference (PID-3)")
    patient_ref = pid[3]
    _require_synthetic(patient_ref)
    orc = segments["ORC"]
    if len(orc) < 3 or not orc[2]:
        raise IntakeError("ORC missing order id (ORC-2)")
    order_id = orc[2]
    obr = segments["OBR"]
    if len(obr) < 3 or not obr[2]:
        raise IntakeError("OBR missing order control (OBR-2)")
    control = obr[2].split("^")
    if len(control) < 3 or not control[1]:
        raise IntakeError("OBR order control missing item code (OBR-2.2)")
    if len(obr) < 5 or not obr[3]:
        raise IntakeError("OBR missing payer (OBR-3)")
    if not obr[4]:
        raise IntakeError("OBR missing ordering provider (OBR-4)")
    return {
        "order_id": order_id,
        "patient_ref": patient_ref,
        "item_code": control[1],
        "item_description": control[2],
        "payer": obr[3],
        "ordering_provider": obr[4],
        "source_format": "hl7",
    }


def parse_fhir_order(resource: dict[str, Any]) -> dict[str, Any]:
    """Normalize a FHIR-shaped ServiceRequest into an order record.

    Raises IntakeError naming the failing field.
    """
    if resource.get("resourceType") != "ServiceRequest":
        raise IntakeError("resourceType is not ServiceRequest")
    if not resource.get("id"):
        raise IntakeError("missing field id")
    subject = (resource.get("subject") or {}).get("reference", "")
    if not subject.startswith("Patient/"):
        raise IntakeError("subject.reference is not a Patient reference")
    patient_ref = subject.split("/", 1)[1]
    _require_synthetic(patient_ref)
    code = ((resource.get("code") or {}).get("coding") or [{}])[0]
    if not code.get("code"):
        raise IntakeError("missing field code.coding[0].code")
    payer = ((resource.get("insurance") or [{}])[0]).get("display")
    if not payer:
        raise IntakeError("missing field insurance[0].display")
    requester = (resource.get("requester") or {}).get("display")
    if not requester:
        raise IntakeError("missing field requester.display")
    return {
        "order_id": resource["id"],
        "patient_ref": patient_ref,
        "item_code": code["code"],
        "item_description": code.get("display", ""),
        "payer": payer,
        "ordering_provider": requester,
        "source_format": "fhir",
    }


def intake(message: Any) -> dict[str, Any]:
    """Intake entry point: a string is HL7-shaped, a dict is FHIR-shaped."""
    if isinstance(message, str):
        return parse_hl7_order(message)
    if isinstance(message, dict):
        return parse_fhir_order(message)
    raise IntakeError(f"unsupported message type: {type(message).__name__}")


# ---------------------------------------------------------------------------
# Per-payer rules.
#
# A payer config: {"required_fields": [...order record keys...],
# "auth_required": bool}. The order's own fields are checked against
# the payer's required list; absence of a payer config is a GAP, not
# a default rule.
# ---------------------------------------------------------------------------


def evaluate_payer_rules(
    order: dict[str, Any], payer_config: dict[str, Any] | None
) -> dict[str, Any]:
    if payer_config is None:
        return {
            "order_id": order["order_id"],
            "payer": order["payer"],
            "status": "GAP_FLAG",
            "route": "human_review",
            "missing_fields": [],
            "reason": f"payer {order['payer']!r} is not configured; no rule invented",
        }
    missing = [f for f in payer_config["required_fields"] if not order.get(f)]
    if missing:
        return {
            "order_id": order["order_id"],
            "payer": order["payer"],
            "status": "MISSING_INFO",
            "route": "chase_requester",
            "missing_fields": missing,
            "reason": "required fields missing: " + ", ".join(missing),
        }
    return {
        "order_id": order["order_id"],
        "payer": order["payer"],
        "status": "PRIOR_AUTH" if payer_config["auth_required"] else "READY",
        "route": "prior_auth" if payer_config["auth_required"] else "fanout",
        "missing_fields": [],
        "reason": "all payer-required fields present",
    }


# ---------------------------------------------------------------------------
# Fan-out: delivery to the systems of record, with receipts.
#
# A target stand-in is {"name": ..., "healthy": bool}. Delivery is
# recorded in a ledger keyed by (order_id, target); a retry returns
# the original receipt for targets that already delivered.
# ---------------------------------------------------------------------------

FANOUT_TARGETS = ["ehr", "billing", "payer_portal"]


class FanoutBook:
    """Delivery ledger: one receipt per (order, target), ever."""

    def __init__(self) -> None:
        self._receipts: dict[tuple[str, str], dict[str, Any]] = {}

    def deliver(self, order: dict[str, Any], targets: dict[str, bool]) -> dict[str, Any]:
        """Deliver an order to every target. ``targets`` maps target
        name to its current health. Returns the delivery report."""
        receipts: list[dict[str, Any]] = []
        for name in FANOUT_TARGETS:
            key = (order["order_id"], name)
            existing = self._receipts.get(key)
            if existing is not None and existing["status"] == "DELIVERED":
                receipts.append({**existing, "duplicate": True})
                continue
            healthy = targets.get(name, False)
            receipt = {
                "order_id": order["order_id"],
                "target": name,
                "status": "DELIVERED" if healthy else "FAILED",
                "receipt_key": hashlib.sha256(f"{order['order_id']}:{name}".encode()).hexdigest()[
                    :12
                ],
                "duplicate": False,
            }
            self._receipts[key] = receipt
            receipts.append(receipt)
        delivered = sum(1 for r in receipts if r["status"] == "DELIVERED")
        overall = (
            "DELIVERED"
            if delivered == len(FANOUT_TARGETS)
            else "PARTIAL"
            if delivered
            else "FAILED"
        )
        return {"order_id": order["order_id"], "overall": overall, "receipts": receipts}

    def __len__(self) -> int:
        return len(self._receipts)


# ---------------------------------------------------------------------------
# Rollout diagnosis: scope a stalled rollout layer by layer.
# ---------------------------------------------------------------------------

ROLLOUT_LAYERS = [
    "intake",
    "extraction",
    "payer_rules",
    "fanout_ehr",
    "fanout_billing",
    "fanout_portal",
]

LAYER_CAUSES = {
    "intake": "messages are arriving in a shape the intake does not accept; "
    "check the failing segment named in the rejection",
    "extraction": "documents are being read but fields are not landing; "
    "check the extractor's confidence and citation coverage",
    "payer_rules": "orders are queuing on payer rules; "
    "check for unconfigured payers (GAP_FLAG) or missing-info chases that never returned",
    "fanout_ehr": "orders clear the payer but do not land in the EHR; "
    "check the EHR target's receipt failures",
    "fanout_billing": "orders land clinically but not in billing; "
    "check the billing target's receipt failures",
    "fanout_portal": "prior-auth submissions are not reaching the payer portal; "
    "check the portal target's receipt failures",
}


def diagnose_rollout(layers: list[dict[str, Any]]) -> dict[str, Any]:
    """Walk the rollout layers in pipeline order and name the first
    layer that is not healthy, with the layers verified before it.

    Each layer entry: {"layer": name, "state": "ok"|"stalled"|"failed",
    "evidence": str}.
    """
    by_name = {entry["layer"]: entry for entry in layers}
    healthy_before: list[str] = []
    for name in ROLLOUT_LAYERS:
        entry = by_name.get(name)
        if entry is None:
            return {
                "verdict": "FAULT",
                "layer": name,
                "state": "unmeasured",
                "evidence": "no measurement reported for this layer",
                "likely_cause": "the layer is not instrumented; "
                "add measurement before diagnosing further",
                "healthy_before": healthy_before,
            }
        if entry["state"] == "ok":
            healthy_before.append(name)
            continue
        return {
            "verdict": "FAULT",
            "layer": name,
            "state": entry["state"],
            "evidence": entry["evidence"],
            "likely_cause": LAYER_CAUSES[name],
            "healthy_before": healthy_before,
        }
    return {
        "verdict": "NO_FAULT_FOUND",
        "layer": None,
        "state": None,
        "evidence": "every layer reports ok",
        "likely_cause": None,
        "healthy_before": healthy_before,
    }


# ---------------------------------------------------------------------------
# Seeded demo view (all fictional) for the API and dashboard.
# ---------------------------------------------------------------------------

SEED_HL7 = (
    "MSH|^~\\&|ORDERING|CLINIC\n"
    "PID|1||SYN-1001||Synthetic Patient One\n"
    "ORC|NW|ORD-1001\n"
    "OBR|1|ORD-1001^E1390^Oxygen concentrator, stationary|Payer A|Dr. Synthetic"
)

SEED_FHIR = {
    "resourceType": "ServiceRequest",
    "id": "ORD-1002",
    "subject": {"reference": "Patient/SYN-1002"},
    "code": {"coding": [{"code": "E0601", "display": "CPAP device"}]},
    "insurance": [{"display": "Payer B"}],
    "requester": {"display": "Dr. Synthetic"},
}

SEED_PAYERS: dict[str, dict[str, Any]] = {
    "Payer A": {
        "required_fields": ["patient_ref", "item_code", "ordering_provider"],
        "auth_required": True,
    },
    "Payer B": {
        "required_fields": ["patient_ref", "item_code", "ordering_provider"],
        "auth_required": False,
    },
}


def seeded_view() -> dict[str, Any]:
    """Run the seeded fictional orders through intake, payer rules and
    fan-out, plus one stalled-rollout diagnosis, and return the view."""
    book = FanoutBook()
    orders: list[dict[str, Any]] = []
    for message in (SEED_HL7, SEED_FHIR):
        order = intake(message)
        rules = evaluate_payer_rules(order, SEED_PAYERS.get(order["payer"]))
        delivery = (
            book.deliver(order, {"ehr": True, "billing": True, "payer_portal": True})
            if rules["route"] in ("fanout", "prior_auth")
            else None
        )
        orders.append({"order": order, "rules": rules, "delivery": delivery})
    gap_order = intake(
        SEED_HL7.replace("ORD-1001", "ORD-1003").replace("Payer A", "Payer Unconfigured")
    )
    gap_rules = evaluate_payer_rules(gap_order, SEED_PAYERS.get(gap_order["payer"]))
    orders.append({"order": gap_order, "rules": gap_rules, "delivery": None})
    diagnosis = diagnose_rollout(
        [
            {"layer": "intake", "state": "ok", "evidence": "212 messages accepted today"},
            {
                "layer": "extraction",
                "state": "ok",
                "evidence": "field accuracy on the frozen sample unchanged",
            },
            {
                "layer": "payer_rules",
                "state": "stalled",
                "evidence": "38 orders queued over 4 hours, "
                "all GAP_FLAG for one unconfigured payer",
            },
            {"layer": "fanout_ehr", "state": "ok", "evidence": "no failures recorded"},
            {"layer": "fanout_billing", "state": "ok", "evidence": "no failures recorded"},
            {"layer": "fanout_portal", "state": "ok", "evidence": "no submissions attempted"},
        ]
    )
    return {"orders": orders, "diagnosis": diagnosis}
