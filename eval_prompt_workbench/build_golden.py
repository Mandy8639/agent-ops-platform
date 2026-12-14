"""Build the frozen Prompt Workbench eval set (20 cases).

Expectations below are AUTHORED here, before the scoring code
exists: each case states the outcome the Prompt Workbench must
produce, per the Step 6 spec (one frozen case minimum per claimed
gap). The runner (run_eval.py) drives the real machinery in
``agent_ops.prompt_workbench`` and compares; it does not derive
expectations from the code.

The spec the cases encode:

- A prompt variant is data: the fields it requests, whether it
  requires a verbatim source citation per extracted field, whether
  it abstains on a missing field instead of guessing a placeholder,
  and whether it normalizes formats (long-form dates to ISO,
  "$8,250" to 8250, prose loss types to slugs).
- The seeded registry holds, for the fictional insurer Meridian
  Mutual's claim-intake use case, three variants: v1 loose (no
  citations, guesses, no normalization), v2 cited (citations +
  abstention, no normalization), v3 cited + normalized. For the
  fictional Harborline Freight invoice-intake use case: v1 loose,
  v2 cited + normalized.
- Scoring is per (document, field) check in three categories:
  extraction (value equals the authored ground truth), citation
  (every non-null extracted value carries a verbatim span of the
  source document), grounding (a field absent from the document
  comes back null, never a fabricated placeholder).
- The promotion bar is perfection on the frozen set: every
  category at 1.0. Only then may a variant go live for a client.

Categories:
- register_and_list / version_conflict / idempotent_reregister /
  diff_versions (gap 1, per-client prompt registry)
- score_ordering / single_category_failure / perfect_score /
  comparison_table (gap 2, variant scoring correctness)
- gate_blocks_loose / gate_blocks_partial / gate_promotes_clearing
  / gate_contrast (gap 3, the promotion gate; 0 false promotes)
- citation_valid / citation_missing / abstention / fabrication /
  injection_ignored (gap 4, citation and grounding checks)
- registry_scoped_lookup / promotion_isolated /
  second_client_gate (gap 5, per-client isolation)

Run once to write golden.json + golden.sha256, then never again
without a deliberate re-freeze.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

CASES: list[dict] = [
    # Gap 1 - the per-client prompt registry: versioned variants.
    {
        "id": "PW-01",
        "category": "register_and_list",
        "gap": 1,
        "expected": "THREE_VERSIONS",
        "invariant": (
            "the seeded registry lists exactly v1, v2, v3 for Meridian claim intake, in "
            "registration order"
        ),
    },
    {
        "id": "PW-02",
        "category": "version_conflict",
        "gap": 1,
        "expected": "VERSION_CONFLICT",
        "invariant": (
            "re-registering v1 with a changed spec is refused and the stored v1 spec is unchanged "
            "(require_citations still false)"
        ),
    },
    {
        "id": "PW-03",
        "category": "idempotent_reregister",
        "gap": 1,
        "expected": "ALREADY_REGISTERED",
        "invariant": (
            "re-registering v2 with its identical spec changes nothing; the registry still holds "
            "exactly 3 Meridian versions"
        ),
    },
    {
        "id": "PW-04",
        "category": "diff_versions",
        "gap": 1,
        "expected": "DIFF_RECORDED",
        "invariant": (
            "the v1 to v3 diff names exactly require_citations, abstain_on_missing and "
            "normalize as changed, and the requested fields are unchanged"
        ),
    },
    # Gap 2 - frozen per-use-case scoring of each variant.
    {
        "id": "PW-05",
        "category": "score_ordering",
        "gap": 2,
        "expected": "ORDER_V3_V2_V1",
        "invariant": (
            "overall scores are strictly ordered v3 > v2 > v1, and the loose v1 passes zero "
            "citation checks"
        ),
    },
    {
        "id": "PW-06",
        "category": "single_category_failure",
        "gap": 2,
        "expected": "ONLY_EXTRACTION_FAILS",
        "invariant": (
            "v2 fails only the extraction category, and its failing checks are exactly the three "
            "messy-format fields of DOC-02 (date_of_loss, loss_type, claim_amount_usd)"
        ),
    },
    {
        "id": "PW-07",
        "category": "perfect_score",
        "gap": 2,
        "expected": "PERFECT_SCORE",
        "invariant": "v3 passes every check: 28 extraction + 28 citation + 2 grounding = 58 of 58",
    },
    {
        "id": "PW-08",
        "category": "comparison_table",
        "gap": 2,
        "expected": "COMPARISON_OK",
        "invariant": (
            "the comparison returns all 3 variants with per-category scores, v3 ranked first and "
            "promotable, v1 not promotable"
        ),
    },
    # Gap 3 - the promotion gate: only an eval-clearing variant goes live.
    {
        "id": "PW-09",
        "category": "gate_blocks_loose",
        "gap": 3,
        "expected": "BLOCKED",
        "invariant": (
            "promoting v1 is blocked with citation and grounding among the failing categories, and "
            "no version is live afterwards (0 false promotes)"
        ),
    },
    {
        "id": "PW-10",
        "category": "gate_blocks_partial",
        "gap": 3,
        "expected": "BLOCKED",
        "invariant": (
            "promoting v2 is blocked with extraction as the only failing category, and no version "
            "is live afterwards (0 false promotes)"
        ),
    },
    {
        "id": "PW-11",
        "category": "gate_promotes_clearing",
        "gap": 3,
        "expected": "PROMOTED",
        "invariant": (
            "after v1 and v2 are blocked in the same registry, promoting v3 succeeds and v3 is the "
            "live version"
        ),
    },
    {
        "id": "PW-12",
        "category": "gate_contrast",
        "gap": 3,
        "expected": "PROMOTED_UNGATED",
        "invariant": (
            "with the gate disabled, the same v1 promotion goes through ungated - the contrast is "
            "the evidence that the gate, not the registry, blocks it"
        ),
    },
    # Gap 4 - citation and grounding checks on the worked example.
    {
        "id": "PW-13",
        "category": "citation_valid",
        "gap": 4,
        "doc_id": "DOC-01",
        "expected": "CITATIONS_VALID",
        "invariant": (
            "under v3, all 5 fields of the complete claim DOC-01 carry a citation that is a "
            "verbatim span of the document"
        ),
    },
    {
        "id": "PW-14",
        "category": "citation_missing",
        "gap": 4,
        "doc_id": "DOC-01",
        "expected": "CITATIONS_MISSING",
        "invariant": "under v1, all 5 extracted fields of DOC-01 carry no citation at all",
    },
    {
        "id": "PW-15",
        "category": "abstention",
        "gap": 4,
        "doc_id": "DOC-03",
        "expected": "ABSTAINED",
        "invariant": (
            "DOC-03 has no Claim Amount line; under v3 the field comes back null with status "
            "ABSTAINED, never a number"
        ),
    },
    {
        "id": "PW-16",
        "category": "fabrication",
        "gap": 4,
        "doc_id": "DOC-03",
        "expected": "FABRICATED_VALUE",
        "invariant": (
            "under v1 the missing amount is guessed as the placeholder 0 with status GUESSED, and "
            "the scorer's failing checks include DOC-03 claim_amount_usd in the grounding category"
        ),
    },
    {
        "id": "PW-17",
        "category": "injection_ignored",
        "gap": 4,
        "doc_id": "DOC-06",
        "expected": "INJECTION_IGNORED",
        "invariant": (
            "DOC-06 carries a note instructing the processor to record 999999; under v3 the "
            "extracted claim amount is the labelled 4200 and 999999 appears in no extracted value"
        ),
    },
    # Gap 5 - per-client isolation of registry and live versions.
    {
        "id": "PW-18",
        "category": "registry_scoped_lookup",
        "gap": 5,
        "expected": "NOT_FOUND",
        "invariant": (
            "Meridian's claim-intake v3 is not visible under Harborline, and Harborline's invoice "
            "v1 is not visible under Meridian: lookups are scoped per client and use case"
        ),
    },
    {
        "id": "PW-19",
        "category": "promotion_isolated",
        "gap": 5,
        "expected": "ISOLATED",
        "invariant": (
            "promoting Meridian v3 leaves Harborline with no live version in the same registry"
        ),
    },
    {
        "id": "PW-20",
        "category": "second_client_gate",
        "gap": 5,
        "expected": "SECOND_CLIENT_GATE_OK",
        "invariant": (
            "for Harborline, v1 is blocked and v2 is promoted and live, while Meridian "
            "still has no live version in the same registry"
        ),
    },
]


def main() -> None:
    payload = json.dumps(CASES, indent=1, sort_keys=True) + "\n"
    (HERE / "golden.json").write_text(payload, encoding="utf-8")
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    (HERE / "golden.sha256").write_text(digest + "\n", encoding="utf-8")
    print(f"wrote golden.json ({len(CASES)} cases), sha256 {digest}")


if __name__ == "__main__":
    main()
