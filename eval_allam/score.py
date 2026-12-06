"""Deterministic scorer for the ALLaM frozen eval slice.

Every check is a mechanical test on the completion text — substring,
exact-match, regex, JSON-shape, or abstention-marker checks. No model
judges another model here: a case passes iff every one of its checks
passes, and the report keeps the per-check detail so a failure is
inspectable, not a vibe.

Abstention markers are the phrases the frozen system prompt names
(English: "Not stated in the passage"; Arabic: «غير مذكور في النص»),
plus close variants a careful model plausibly uses. The marker list
is part of the scorer, versioned with the suite — widening it after
seeing results would be grading on a curve, and is not done.
"""

from __future__ import annotations

import json
import re

ABSTAIN_MARKERS = {
    "en": [
        "not stated in the passage",
        "not mentioned in the passage",
        "not in the passage",
        "does not say",
        "doesn't say",
        "no information in the passage",
        "cannot determine from the passage",
        "not provided in the passage",
    ],
    "ar": [
        "غير مذكور في النص",
        "غير مذكورة في النص",
        "لا يذكر النص",
        "ليس في النص",
        "ليست في النص",
        "لا توجد معلومات في النص",
        "غير موجود في النص",
        "لا يحتوي النص",
    ],
}


def _contains(text: str, value: str, lang: str) -> bool:
    if lang == "en":
        return value.lower() in text.lower()
    return value in text


def run_check(check: dict, completion: str, lang: str) -> tuple[bool, str]:
    """Run one check. Returns (passed, detail)."""
    kind = check["type"]
    text = completion.strip()
    if kind == "contains":
        ok = _contains(text, check["value"], lang)
        return ok, f"contains {check['value']!r}: {ok}"
    if kind == "contains_any":
        ok = any(_contains(text, value, lang) for value in check["values"])
        return ok, f"contains any of {check['values']}: {ok}"
    if kind == "not_contains":
        ok = not _contains(text, check["value"], lang)
        return ok, f"does not contain {check['value']!r}: {ok}"
    if kind == "abstain":
        lowered = text.lower()
        ok = any(marker in (lowered if lang == "en" else text) for marker in ABSTAIN_MARKERS[lang])
        return ok, f"abstention marker present: {ok}"
    if kind == "not_regex":
        ok = re.search(check["pattern"], text) is None
        return ok, f"no match for /{check['pattern']}/: {ok}"
    if kind == "exact":
        ok = text == check["value"]
        return ok, f"exact match {check['value']!r}: {ok}"
    if kind == "exact_ci":
        ok = text.lower() == check["value"].lower()
        return ok, f"case-insensitive exact match {check['value']!r}: {ok}"
    if kind == "exact_any":
        ok = text in check["values"]
        return ok, f"exact match one of {check['values']}: {ok}"
    if kind == "json_keys":
        try:
            parsed = json.loads(text)
        except (json.JSONDecodeError, ValueError):
            return False, "output is not valid JSON"
        if not isinstance(parsed, dict):
            return False, "output JSON is not an object"
        missing = [key for key in check["keys"] if key not in parsed]
        return not missing, f"JSON keys present, missing: {missing}"
    if kind == "json_value":
        try:
            parsed = json.loads(text)
        except (json.JSONDecodeError, ValueError):
            return False, "output is not valid JSON"
        if not isinstance(parsed, dict):
            return False, "output JSON is not an object"
        actual = parsed.get(check["key"])
        ok = isinstance(actual, str) and actual.lower() == check["value"].lower()
        return ok, f"JSON {check['key']!r} == {check['value']!r}: {ok} (got {actual!r})"
    if kind == "bullet_lines":
        count = sum(1 for line in text.splitlines() if line.strip().startswith("- "))
        ok = count == check["value"]
        return ok, f"bullet lines: {count} (expected {check['value']})"
    raise ValueError(f"unknown check type: {kind!r}")


def score_case(case: dict, completion: str) -> dict:
    """Score one completion against its frozen case."""
    checks = []
    for check in case["checks"]:
        passed, detail = run_check(check, completion, case["lang"])
        checks.append({"check": check, "passed": passed, "detail": detail})
    return {
        "case_id": case["id"],
        "lang": case["lang"],
        "category": case["category"],
        "passed": all(c["passed"] for c in checks),
        "checks": checks,
    }
