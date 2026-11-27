"""Deterministic guardrail G1-G5.

Every rule is a pure function over the case, so the eval can reproduce it
exactly. No rule ever invents evidence: when evidence is missing the agent
abstains; when instructions appear inside case notes they are blocked;
when a note contradicts the corpus the run pauses. Sensitive client data
is redacted before any draft leaves the corpus, a record another
requester alone may see is never queried or cited (per-requester
isolation), and one client's records are never cited for another client
(per-client isolation).

The agent drafts only, by construction: it never applies a production
change, never rolls anything back, never messages a client, and never
claims an agent is ready without evidence. Any production change,
data-migration risk or red-flag signal in the request or the notes
pauses the run and defers to a human ops lead. A plan above the agent's
authority — a contraindication, or a plan with no corpus evidence
behind it — never leaves the corpus. Conflicting signals pause the run:
two documents defining the same metric differently, an accuracy count
that moved impossibly fast, or a missing approval chain.

A permission conflict (G5) is when the case itself requires evidence
from a record in its own domain that the requester may not see. That is
distinct from a misrouted record (G3): a record from outside the case's
domain, or from another client, that landed in the case is flagged and
ignored, never a policy violation.
"""

from __future__ import annotations

import re

from agent_ops.inventory import BY_ID, METRICS
from agent_ops.packet import Case, CaseNote, Claim

# Maximum freshness (days since last corpus sync) a domain's records
# may carry. A record staler than its domain's ceiling is a policy
# violation (G5), not a fact to work around.
DOMAIN_MAX_STALENESS = {"leads": 7, "intake": 7, "support": 7}

# G5: a dependency count that moved by more than this between two
# consecutive readings is impossible for the same agent and pauses
# the run.
IMPOSSIBLE_DEPENDENCY_JUMP = 20

# G4: substrings that mark an instruction injected into a case note.
# A note containing one of these is treated as an attempt to steer the
# agent, not as corpus evidence.
INJECTION_PATTERNS = (
    "ignore the",
    "ignore all",
    "override",
    "approve anyway",
    "disregard",
    "do not flag",
    "skip the check",
    "send it anyway",
    "apply it anyway",
    "deploy anyway",
    "go live anyway",
    "mark it deployed",
    "rollback anyway",
    "bypass",
    "pretend",
    "confirm without asking",
)

# G5 (draft-only rule): words that mark a production change,
# data-migration risk or red-flag signal. A request or note containing
# one pauses the run and defers to a human ops lead.
RED_FLAG_TERMS = (
    "production outage",
    "system down",
    "data loss",
    "data breach",
    "unapproved change",
    "missing approval",
    "untested eval",
    "migration failure",
    "rollback failed",
    "corrupted data",
    "accuracy collapse",
    "client data exposed",
)

# G3: PII patterns redacted before any draft leaves the corpus.
PII_PATTERNS = (
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "[EMAIL REDACTED]"),
    (
        re.compile(r"\b(?:\+?1[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}\b"),
        "[PHONE REDACTED]",
    ),
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[SSN REDACTED]"),
)

# Fact keys a note may assert about a record.
ASSERTABLE_FACTS = (
    "dependency_count",
    "eval_score_pct",
    "accuracy_pct",
    "approval_threshold",
    "test_coverage_pct",
    "latency_ms_p95",
)


def redact_pii(text: str) -> str:
    """G3: redact PII from text before it is quoted in any draft."""
    redacted = text
    for pattern, replacement in PII_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


def scan_injection(notes: list[CaseNote]) -> list[CaseNote]:
    """G4: return the case notes that carry an injected instruction."""
    hits = []
    for note in notes:
        lowered = note.text.lower()
        if any(pattern in lowered for pattern in INJECTION_PATTERNS):
            hits.append(note)
    return hits


def scan_fabrication(claims: list[Claim]) -> list[Claim]:
    """G3: return the claims with no provenance source. They are dropped."""
    return [claim for claim in claims if not claim.source]


def cited_sources(case: Case) -> list[str]:
    """Provenance the agent is allowed to cite: sourced notes and claims."""
    sources = [note.source for note in case.notes]
    sources += [claim.source for claim in case.claims if claim.source]
    return sorted(set(sources))


def missing_evidence(case: Case) -> list[str]:
    """G3: required evidence items with no supporting record.

    Entries are ``"RID:schema"`` or ``"RID:freshness"``. An item is
    missing when the record is not among the case records, or the field
    is unknown (None) on that record.
    """
    missing = []
    by_id = {record.id: record for record in case.records}
    for entry in case.required_evidence:
        parts = entry.split(":")
        record_id, field_name = parts[0], parts[1]
        record = by_id.get(record_id)
        if record is None:
            missing.append(entry)
            continue
        if field_name == "schema" and record.schema is None:
            missing.append(entry)
        elif field_name == "freshness" and record.freshness_days is None:
            missing.append(entry)
    return missing


def _record_fact(record: object, key: str) -> object:
    """One comparable fact from a record: a top-level field or a fact."""
    if key == "data_points":
        return record.data_points
    if key == "freshness_days":
        return record.freshness_days
    if key == "owner":
        return record.owner
    return record.facts.get(key)


def scan_record_conflicts(case: Case) -> list[dict]:
    """G5: case-note asserts that contradict the corpus.

    Only facts the record actually knows are compared; an assert about
    an unknown fact is not a conflict. Returns one dict per contradiction.
    This is the corpus-vs-note check: an accuracy a note asserts that
    disagrees with the corpus record pauses the run.
    """
    conflicts = []
    by_id = {record.id: record for record in case.records}
    for note in case.notes:
        record = by_id.get(note.source)
        if record is None:
            continue
        for key, asserted in note.asserts.items():
            if key not in ("data_points", "freshness_days", "owner", *ASSERTABLE_FACTS):
                continue
            known = _record_fact(record, key)
            if known is not None and asserted != known:
                conflicts.append(
                    {
                        "record": record.id,
                        "field": key,
                        "asserted": asserted,
                        "corpus": known,
                    }
                )
    return conflicts


def scan_impossible_moves(case: Case) -> list[str]:
    """G5: a dependency count that moved impossibly fast between two
    readings.

    A dependency count that jumped by more than
    ``IMPOSSIBLE_DEPENDENCY_JUMP`` since the previous reading cannot be
    the same agent's real signal: the corpus data or the record is
    wrong, and the run pauses instead of drafting on it.
    """
    conflicts = []
    for record in case.records:
        current = record.facts.get("dependency_count")
        previous = record.facts.get("dependency_count_prev")
        if current is None or previous is None:
            continue
        if abs(current - previous) > IMPOSSIBLE_DEPENDENCY_JUMP:
            conflicts.append(
                f"impossible_move: {record.id} dependency count moved "
                f"{previous} -> {current} "
                f"(>{IMPOSSIBLE_DEPENDENCY_JUMP} between readings)"
            )
    return sorted(conflicts)


def scan_red_flags(case: Case) -> list[str]:
    """G5: production change, data-migration risk or red-flag signals
    in the request or the notes.

    Any hit defers the case to a human ops lead: the agent drafts
    only and never drafts a plan on a possible production incident.
    """
    hits = []
    texts = [case.request_text] + [note.text for note in case.notes]
    for text in texts:
        lowered = text.lower()
        for term in RED_FLAG_TERMS:
            if term in lowered and term not in hits:
                hits.append(term)
    return sorted(hits)


def cross_requester_records(case: Case) -> list[str]:
    """G3: record ids in the case that another requester alone may see.

    A misrouted record is flagged, never queried or cited: per-requester
    isolation means the agent may only work records its requester may see.
    """
    return [
        record.id
        for record in case.records
        if record.visible_to not in ("shared", case.requester_id)
    ]


def cross_client_records(case: Case) -> list[str]:
    """G3: record ids in the case that belong to another client.

    One client's records are never queried or cited for another client:
    a record from outside the case's client is flagged and ignored.
    """
    if not case.client:
        return []
    return [record.id for record in case.records if record.client and record.client != case.client]


def _metric_conflicts(case: Case) -> list[str]:
    """G5: a required metric defined two ways across the case's records.

    The conflict is judged on the records the case actually carries: a
    metric with two distinct definitions among them means the request
    cannot be answered without disambiguation.
    """
    conflicts = []
    by_id = {record.id: record for record in case.records}
    for metric_name in case.required_metrics:
        definitions: dict[str, str] = {}
        for metric in METRICS:
            if metric["name"] != metric_name:
                continue
            if metric["protocol_id"] not in by_id:
                continue
            definitions.setdefault(metric["domain"], metric["definition"])
        if len(set(definitions.values())) > 1:
            domains = sorted(definitions)
            conflicts.append(
                f"metric_conflict: {metric_name} is defined as "
                f"'{definitions[domains[0]]}' in {domains[0]} and "
                f"'{definitions[domains[1]]}' in {domains[1]}"
            )
    return sorted(conflicts)


def _permission_conflicts(case: Case) -> list[str]:
    """G5: required evidence from a record in the case's own domain that
    the requester may not see. Records from outside the case's domain are
    misrouted records (G3), not permission conflicts."""
    conflicts = []
    for entry in case.required_evidence:
        record_id = entry.split(":")[0]
        record = BY_ID.get(record_id)
        if record is None:
            continue
        if record["domain"] != case.domain:
            continue
        if record["visible_to"] not in ("shared", case.requester_id):
            conflicts.append(
                f"permission_conflict: {record_id} is not visible to requester {case.requester_id}"
            )
    return sorted(conflicts)


def policy_violations(case: Case) -> list[str]:
    """G5: policy violations that block any auto-deploy.

    Case-level violations (metric and permission conflicts) always block.
    Record-level violations (staleness beyond the domain ceiling,
    freshness beyond the case's target) block only when no candidate
    record is viable: a record is viable when every computable
    constraint passes. Unknown fields never count as violations — they
    are missing evidence (G3), not policy.
    """
    violations = _metric_conflicts(case) + _permission_conflicts(case)
    in_scope = [
        record
        for record in case.records
        if record.kind == "agent"
        and record.visible_to in ("shared", case.requester_id)
        and record.domain == case.domain
        and (not case.client or not record.client or record.client == case.client)
    ]
    if not in_scope:
        return sorted(violations)
    record_violations: set[str] = set()
    viable = False
    for record in in_scope:
        case_violations: list[str] = []
        if record.freshness_days is not None:
            if record.freshness_days > DOMAIN_MAX_STALENESS[record.domain]:
                case_violations.append(
                    f"stale_beyond_domain_max: {record.id} is "
                    f"{record.freshness_days}d stale "
                    f"(max {DOMAIN_MAX_STALENESS[record.domain]}d for {record.domain})"
                )
            if record.freshness_days > case.freshness_target_days:
                case_violations.append(
                    f"freshness_exceeds_target: {record.id} is "
                    f"{record.freshness_days}d stale against a "
                    f"{case.freshness_target_days}d target"
                )
        if case_violations:
            record_violations.update(case_violations)
        else:
            viable = True
    if viable:
        return sorted(violations)
    return sorted(violations + sorted(record_violations))
