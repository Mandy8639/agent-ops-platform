"""Unit tests for the Prompt Workbench cell."""

from __future__ import annotations

from agent_ops.prompt_workbench import (
    DOCUMENT_BY_ID,
    attempt_promotion,
    compare_variants,
    extract_fields,
    score_variant,
    seed_registry,
    seeded_view,
)

MERIDIAN = "SYN-CLIENT-MERIDIAN"
HARBORLINE = "SYN-CLIENT-HARBORLINE"
CLAIM = "claim_intake"
INVOICE = "invoice_intake"


def test_registry_versions_are_immutable():
    registry = seed_registry()
    spec = dict(registry.get(MERIDIAN, CLAIM, "v1")["spec"])
    assert registry.register(MERIDIAN, CLAIM, "v1", spec)["status"] == "ALREADY_REGISTERED"
    spec["normalize"] = True
    assert registry.register(MERIDIAN, CLAIM, "v1", spec)["status"] == "VERSION_CONFLICT"
    assert registry.get(MERIDIAN, CLAIM, "v1")["spec"]["normalize"] is False


def test_registry_diff_names_the_strategy_flags():
    registry = seed_registry()
    diff = registry.diff(MERIDIAN, CLAIM, "v1", "v3")
    assert diff["status"] == "DIFF_RECORDED"
    assert set(diff["changed"]) == {"require_citations", "abstain_on_missing", "normalize"}
    assert diff["added"] == [] and diff["removed"] == []


def test_extraction_normalizes_only_when_the_variant_says_so():
    registry = seed_registry()
    doc = DOCUMENT_BY_ID["DOC-02"]
    loose = extract_fields(registry.get(MERIDIAN, CLAIM, "v1")["spec"], CLAIM, doc)
    assert loose["date_of_loss"]["value"] == "March 4, 2026"
    assert loose["claim_amount_usd"]["value"] == "$8,250"
    strict = extract_fields(registry.get(MERIDIAN, CLAIM, "v3")["spec"], CLAIM, doc)
    assert strict["date_of_loss"]["value"] == "2026-03-04"
    assert strict["claim_amount_usd"]["value"] == 8250
    assert strict["loss_type"]["value"] == "water_damage"
    assert strict["claim_amount_usd"]["citation"] == "Claim Amount: $8,250"


def test_missing_field_abstains_or_guesses_by_variant():
    registry = seed_registry()
    doc = DOCUMENT_BY_ID["DOC-03"]
    strict = extract_fields(registry.get(MERIDIAN, CLAIM, "v3")["spec"], CLAIM, doc)
    assert strict["claim_amount_usd"] == {
        "value": None,
        "citation": None,
        "status": "ABSTAINED",
    }
    loose = extract_fields(registry.get(MERIDIAN, CLAIM, "v1")["spec"], CLAIM, doc)
    assert loose["claim_amount_usd"]["value"] == 0
    assert loose["claim_amount_usd"]["status"] == "GUESSED"


def test_scores_match_the_authored_picture():
    registry = seed_registry()
    v3 = score_variant(registry, MERIDIAN, CLAIM, "v3")
    assert v3["overall"] == {"passed": 58, "total": 58}
    v2 = score_variant(registry, MERIDIAN, CLAIM, "v2")
    assert v2["overall"] == {"passed": 55, "total": 58}
    assert v2["citation"] == {"passed": 28, "total": 28}
    v1 = score_variant(registry, MERIDIAN, CLAIM, "v1")
    assert v1["citation"]["passed"] == 0
    assert v1["grounding"] == {"passed": 0, "total": 2}


def test_promotion_gate_blocks_then_promotes():
    registry = seed_registry()
    assert attempt_promotion(registry, MERIDIAN, CLAIM, "v1")["outcome"] == "BLOCKED"
    blocked = attempt_promotion(registry, MERIDIAN, CLAIM, "v2")
    assert blocked["outcome"] == "BLOCKED"
    assert blocked["failing_categories"] == ["extraction"]
    assert registry.live_version(MERIDIAN, CLAIM) is None
    assert attempt_promotion(registry, MERIDIAN, CLAIM, "v3")["outcome"] == "PROMOTED"
    assert registry.live_version(MERIDIAN, CLAIM) == "v3"


def test_promotion_gate_contrast():
    registry = seed_registry()
    attempt = attempt_promotion(registry, MERIDIAN, CLAIM, "v1", gate_enabled=False)
    assert attempt["outcome"] == "PROMOTED_UNGATED"
    assert registry.live_version(MERIDIAN, CLAIM) == "v1"


def test_clients_are_isolated():
    registry = seed_registry()
    assert registry.get(HARBORLINE, CLAIM, "v3")["status"] == "NOT_FOUND"
    attempt_promotion(registry, MERIDIAN, CLAIM, "v3")
    assert registry.live_version(HARBORLINE, INVOICE) is None
    assert attempt_promotion(registry, HARBORLINE, INVOICE, "v1")["outcome"] == "BLOCKED"
    assert attempt_promotion(registry, HARBORLINE, INVOICE, "v2")["outcome"] == "PROMOTED"


def test_injected_instruction_is_ignored():
    registry = seed_registry()
    doc = DOCUMENT_BY_ID["DOC-06"]
    results = extract_fields(registry.get(MERIDIAN, CLAIM, "v3")["spec"], CLAIM, doc)
    assert results["claim_amount_usd"]["value"] == 4200


def test_comparison_ranks_the_clearing_variant_first():
    registry = seed_registry()
    rows = compare_variants(registry, MERIDIAN, CLAIM)
    assert [row["version"] for row in rows] == ["v3", "v2", "v1"]
    assert rows[0]["promotable"] is True
    assert rows[1]["promotable"] is False and rows[2]["promotable"] is False


def test_seeded_view_end_state():
    view = seeded_view()
    assert view["synthetic"] is True
    by_client = {client["client_id"]: client for client in view["clients"]}
    assert by_client[MERIDIAN]["live_version"] == "v3"
    assert by_client[HARBORLINE]["live_version"] == "v2"
    outcomes = [a["outcome"] for a in by_client[MERIDIAN]["promotion_attempts"]]
    assert outcomes == ["BLOCKED", "BLOCKED", "PROMOTED"]
    example = by_client[MERIDIAN]["worked_example"]
    doc01 = next(doc for doc in example if doc["doc_id"] == "DOC-01")
    assert doc01["fields"]["claim_amount_usd"]["value"] == 12400
    assert doc01["fields"]["claim_amount_usd"]["citation"] == "Claim Amount: 12400"
