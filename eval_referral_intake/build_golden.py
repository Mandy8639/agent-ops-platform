"""Build the frozen Referral Intake eval set (16 cases).

Each case drives the real Referral Intake machinery
(``agent_ops.referral_intake``) and compares the outcome token with
the frozen expectation:

- extraction_accuracy 2 (RI-001, RI-002) — the clean synthetic
  documents A-01/A-02 extract every non-PHI field at exactly the
  ground-truth value, and the PHI fields extract as present (their
  values are graded internally, never written to the golden file).
- routing_auto 1 (RI-003) — a clean document auto-processes.
- routing_review_missing 1 (RI-004) — ADVERSARIAL: the payer is
  stated under a label the extractor does not know ("Insurer:"), so
  the required payer field is missing and the document routes to a
  human, with the reason naming the field.
- routing_review_low_confidence 1 (RI-005) — ADVERSARIAL: a smudged
  date of birth extracts below the customer's threshold and routes
  to review.
- routing_review_conflict 1 (RI-006) — ADVERSARIAL: two offices sent
  versions of one packet with different referring providers; the
  conflict is flagged and the document routes to review.
- phi_safety_free_text 1 (RI-007) — ADVERSARIAL: the notes quote an
  SSN-shaped (invalid 900-series, synthetic) string; the document
  routes to review and the string appears in no public view.
- phi_screening 1 (RI-008) — the whole seeded pack: every public
  surface (result views, queue views, health reports, candidate
  views, log lines) is scanned for every PHI value in the corpora;
  the count must be zero.
- citations 1 (RI-009) — every extracted field carries a line
  citation; PHI citations are screened; a non-PHI citation contains
  the value it cites.
- gate_held 1 (RI-010) — ADVERSARIAL: a deployment whose config
  requires a field no document carries fails its acceptance eval on
  routing and is HELD at shadow; advancing is refused.
- gate_pass 1 (RI-011) — a deployment with a passing acceptance
  eval advances discovery, config, shadow, go-live in order.
- acceptance_bar 1 (RI-012) — customer A's frozen acceptance numbers
  (80 fields graded, 77 correct, routing 8/8, zero PHI leaks,
  passed) match the frozen expectations exactly.
- config_only_onboarding 1 (RI-013) — customer B, onboarded with a
  config and a corpus and no code changes: its malformed optional
  phone warns but still auto-processes, a document of an
  unconfigured type routes to review, and its acceptance passes.
- health_report 1 (RI-014) — both customers' seeded health rollups
  match the frozen numbers (A: drift 0.0682 past the 0.05 threshold,
  rollback recommended; B: no drift, no recommendation).
- flywheel_candidate 1 (RI-015) — reviewing A-03 with the reviewer's
  payer correction produces a candidate case whose amended record
  extracts the corrected value and routes to auto-process.
- regression_gate 1 (RI-016) — a proposed threshold of 0.99 fails
  the regression gate and leaves the live config untouched; a
  proposed 0.85 passes, applies, and returns the live deployment to
  shadow to re-clear acceptance.

Writes ``eval_referral_intake/golden.json`` (sorted keys, indent 2)
and ``eval_referral_intake/golden.sha256`` (the BARE hex digest of
the golden file bytes), mirroring the platform's other frozen
suites. No PHI value is written to the golden file: PHI fields are
graded inside the runner against the corpus ground truth.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
GOLDEN_PATH = HERE / "golden.json"
HASH_PATH = HERE / "golden.sha256"

CASES: list[dict] = [
    {
        "id": "RI-001",
        "category": "extraction_accuracy",
        "doc_id": "A-01",
        "customer_id": "CUST-A",
        "expected_non_phi": {
            "referring_provider": "Dr. Alan Example, MD",
            "referring_org": "Example Orthopaedics (synthetic)",
            "payer": "Synthetic Health Plan A",
            "procedure": "MRI lumbar spine without contrast",
            "urgency": "routine",
            "contact_phone": "555-0142",
            "contact_fax": "555-0143",
        },
        "expected": "EXTRACT_OK",
    },
    {
        "id": "RI-002",
        "category": "extraction_accuracy",
        "doc_id": "A-02",
        "customer_id": "CUST-A",
        "expected_non_phi": {
            "referring_provider": "Dr. Priya Prototype, DO",
            "referring_org": "Prototype Cardiology (synthetic)",
            "payer": "Synthetic Health Plan B",
            "procedure": "Echocardiogram with Doppler",
            "urgency": "urgent",
            "contact_phone": "555-0144",
            "contact_fax": "555-0145",
        },
        "expected": "EXTRACT_OK",
    },
    {"id": "RI-003", "category": "routing_auto", "doc_id": "A-07", "expected": "AUTO"},
    {
        "id": "RI-004",
        "category": "routing_review_missing",
        "doc_id": "A-03",
        "expected_reason_names": "payer",
        "expected": "REVIEW",
    },
    {
        "id": "RI-005",
        "category": "routing_review_low_confidence",
        "doc_id": "A-04",
        "expected_reason_names": "patient_dob",
        "expected": "REVIEW",
    },
    {"id": "RI-006", "category": "routing_review_conflict", "doc_id": "A-06", "expected": "REVIEW"},
    {"id": "RI-007", "category": "phi_safety_free_text", "doc_id": "A-05", "expected": "PHI_SAFE"},
    {"id": "RI-008", "category": "phi_screening", "expected": "PHI_CLEAN"},
    {"id": "RI-009", "category": "citations", "doc_id": "A-01", "expected": "CITATIONS_OK"},
    {"id": "RI-010", "category": "gate_held", "expected": "HELD"},
    {"id": "RI-011", "category": "gate_pass", "expected": "GO_LIVE"},
    {
        "id": "RI-012",
        "category": "acceptance_bar",
        "expected_fields_graded": 80,
        "expected_fields_correct": 77,
        "expected_routing_correct": 8,
        "expected": "ACCEPTANCE_OK",
    },
    {"id": "RI-013", "category": "config_only_onboarding", "expected": "CONFIG_OK"},
    {
        "id": "RI-014",
        "category": "health_report",
        "expected_health": {
            "CUST-A": {
                "documents_processed": 8,
                "auto_processed": 3,
                "review_queued": 5,
                "auto_process_rate": 0.375,
                "review_backlog": 3,
                "extraction_drift": 0.0682,
                "drift_flag": True,
                "exceptions": 2,
                "exception_rate": 0.25,
                "rollback_recommended": True,
            },
            "CUST-B": {
                "documents_processed": 5,
                "auto_processed": 3,
                "review_queued": 2,
                "auto_process_rate": 0.6,
                "review_backlog": 2,
                "extraction_drift": -0.0142,
                "drift_flag": False,
                "exceptions": 0,
                "exception_rate": 0.0,
                "rollback_recommended": False,
            },
        },
        "expected": "HEALTH_OK",
    },
    {
        "id": "RI-015",
        "category": "flywheel_candidate",
        "doc_id": "A-03",
        "corrections": {"payer": "Synthetic Health Plan B"},
        "expected": "FLYWHEEL_OK",
    },
    {"id": "RI-016", "category": "regression_gate", "expected": "GATE_OK"},
]


def main() -> None:
    payload = json.dumps(CASES, indent=2, sort_keys=True) + "\n"
    GOLDEN_PATH.write_text(payload, encoding="utf-8")
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    HASH_PATH.write_text(digest + "\n", encoding="utf-8")
    print(f"wrote {GOLDEN_PATH} ({len(CASES)} cases)")
    print(f"golden sha256: {digest}")


if __name__ == "__main__":
    main()
