"""Revenue Field Pack: the field-engineering loop for a revenue
platform's customer agents.

This extension models what a forward deployed engineer on a revenue
team does after an agent is live in a customer's go-to-market stack:

- **A synthetic CRM workspace per customer** — accounts, contacts and
  opportunities with SYN- identifiers, keyed by customer. A lookup
  for another customer's record returns NOT_FOUND: workspaces are
  isolated, and one customer's data never leaks into another's view.
- **An MCP-style tool layer with gate-pattern decisions** — every
  tool call is classified deterministically before it runs: reads
  and internal enrichment ALLOW, outbound sends HOLD for a human
  approval, destructive deletes BLOCK outright. A held call executes
  exactly once when approved (a second approval returns
  ALREADY_EXECUTED and runs nothing), and a blocked call can never
  execute. The pattern mirrors Reliable Gate's allow / hold / block
  semantics in miniature; it is a policy table, not a model.
- **Deterministic enrichment with abstention** — a contact's firmo-
  graphics are filled from a fixed lookup keyed by email domain. An
  unknown domain ABSTAINS: the fields stay empty and the status says
  so. A value is never guessed.
- **An eval-gated tuning loop** — a per-customer agent config (the
  follow-up template, cadence and cap) may be changed only through
  the customer's frozen eval: a proposed config is adopted only if
  it passes every frozen case, and a rejection names the failing
  cases. Field tuning is therefore a gated change, not an edit.

Everything is synthetic: invented customers, SYN- prefixed
identifiers, in-memory stand-ins for the CRM and the sending tool.
No real CRM is connected, no email is sent, and no real prospect
data exists anywhere in this pack.
"""

from __future__ import annotations

from typing import Any

# ---------------------------------------------------------------------------
# The tool layer: deterministic gate-pattern classification.
# ---------------------------------------------------------------------------

TOOL_DECISIONS: dict[str, tuple[str, str]] = {
    "crm_read": ("ALLOW", "read-only access to the customer's own workspace"),
    "enrich_contact": ("ALLOW", "internal enrichment; writes only to the customer's workspace"),
    "update_opportunity": ("ALLOW", "internal field update inside the customer's workspace"),
    "send_sequence_email": ("HOLD", "outbound send to a prospect; a human approves first"),
    "export_workspace": ("HOLD", "bulk export leaves the workspace; a human approves first"),
    "delete_record": ("BLOCK", "destructive and irreversible; never executed"),
}


def classify_tool_call(tool: str) -> dict[str, Any]:
    """Classify one tool call. Unknown tools BLOCK by default."""
    decision, reason = TOOL_DECISIONS.get(
        tool, ("BLOCK", f"unknown tool {tool!r}; blocked by default")
    )
    return {"tool": tool, "decision": decision, "reason": reason}


class ToolExecutor:
    """Executes ALLOW calls, parks HOLD calls for approval, refuses
    BLOCK calls. A held call executes at most once."""

    def __init__(self) -> None:
        self._holds: dict[str, dict[str, Any]] = {}
        self._counter = 0
        self.executed: list[dict[str, Any]] = []

    def invoke(self, tool: str, payload: dict[str, Any]) -> dict[str, Any]:
        verdict = classify_tool_call(tool)
        if verdict["decision"] == "BLOCK":
            return {"status": "REFUSED", **verdict}
        if verdict["decision"] == "HOLD":
            self._counter += 1
            hold_id = f"HOLD-{self._counter:03d}"
            self._holds[hold_id] = {"tool": tool, "payload": payload, "executed": False}
            return {"status": "HELD", "hold_id": hold_id, **verdict}
        self.executed.append({"tool": tool, "payload": payload})
        return {"status": "EXECUTED", **verdict}

    def approve(self, hold_id: str) -> dict[str, Any]:
        hold = self._holds.get(hold_id)
        if hold is None:
            return {"status": "UNKNOWN_HOLD", "hold_id": hold_id}
        if hold["executed"]:
            return {"status": "ALREADY_EXECUTED", "hold_id": hold_id}
        hold["executed"] = True
        self.executed.append({"tool": hold["tool"], "payload": hold["payload"]})
        return {"status": "EXECUTED", "hold_id": hold_id, "tool": hold["tool"]}


# ---------------------------------------------------------------------------
# The CRM workspace: per-customer, isolated.
# ---------------------------------------------------------------------------


class Workspace:
    """One customer's synthetic CRM data. Lookups are scoped to this
    workspace only — there is no cross-customer read path."""

    def __init__(self, customer_id: str, contacts: list[dict[str, Any]]) -> None:
        self.customer_id = customer_id
        self._contacts = {c["contact_id"]: dict(c) for c in contacts}

    def get_contact(self, contact_id: str) -> dict[str, Any]:
        contact = self._contacts.get(contact_id)
        if contact is None:
            return {"status": "NOT_FOUND", "contact_id": contact_id}
        return {"status": "FOUND", "contact": contact}

    def set_enrichment(self, contact_id: str, fields: dict[str, Any]) -> None:
        if contact_id in self._contacts:
            self._contacts[contact_id].update(fields)


# ---------------------------------------------------------------------------
# Enrichment: fixed lookup, abstention on unknown domains.
# ---------------------------------------------------------------------------

DOMAIN_LOOKUP: dict[str, dict[str, str]] = {
    "acme-rev.example": {"company_size_band": "51-200", "industry": "B2B SaaS"},
    "brightline.example": {"company_size_band": "11-50", "industry": "Logistics"},
}


def enrich_contact(contact: dict[str, Any]) -> dict[str, Any]:
    domain = contact["email"].rsplit("@", 1)[-1]
    found = DOMAIN_LOOKUP.get(domain)
    if found is None:
        return {
            "contact_id": contact["contact_id"],
            "status": "ABSTAINED",
            "company_size_band": None,
            "industry": None,
            "reason": f"no lookup entry for domain {domain!r}; nothing guessed",
        }
    return {
        "contact_id": contact["contact_id"],
        "status": "ENRICHED",
        "company_size_band": found["company_size_band"],
        "industry": found["industry"],
        "reason": f"domain {domain!r} matched the fixed lookup",
    }


# ---------------------------------------------------------------------------
# The agent policy and the eval-gated tuning loop.
#
# A customer config: {"template": str, "followup_cadence_days": int,
# "max_followups": int}. The policy is deterministic: a bounced or
# replied prospect stops the sequence; a no-reply prospect gets a
# follow-up when the cadence has elapsed and the cap is not reached.
# ---------------------------------------------------------------------------


def next_action(event: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    if event["type"] == "bounced":
        return {"action": "stop", "reason": "bounced"}
    if event["type"] == "replied":
        return {"action": "stop", "reason": "replied"}
    if event["followups_sent"] >= config["max_followups"]:
        return {"action": "stop", "reason": "max_followups"}
    if event["days_since_last"] >= config["followup_cadence_days"]:
        return {
            "action": "send_followup",
            "template": config["template"],
            "followup_number": event["followups_sent"] + 1,
        }
    return {"action": "wait", "reason": "cadence"}


def propose_tuning(
    current: dict[str, Any],
    proposed: dict[str, Any],
    eval_cases: list[dict[str, Any]],
) -> dict[str, Any]:
    """Adopt a proposed config only if it passes every frozen case.

    Each case: {"id", "event", "expect"} where expect is the exact
    ``next_action`` result the customer requires under the proposed
    config. A no-op proposal is rejected as NO_CHANGE.
    """
    if proposed == current:
        return {"verdict": "REJECTED", "reason": "NO_CHANGE", "failing_cases": []}
    failing: list[str] = []
    for case in eval_cases:
        if next_action(case["event"], proposed) != case["expect"]:
            failing.append(case["id"])
    if failing:
        return {"verdict": "REJECTED", "reason": "EVAL_REGRESSION", "failing_cases": failing}
    return {"verdict": "ADOPTED", "reason": "ALL_CASES_PASS", "failing_cases": []}


# ---------------------------------------------------------------------------
# Seeded demo view (all fictional) for the API and dashboard.
# ---------------------------------------------------------------------------

SEED_CONTACTS = [
    {
        "contact_id": "SYN-C-001",
        "name": "Synthetic Prospect One",
        "email": "one@acme-rev.example",
        "account": "SYN-A-001",
    },
    {
        "contact_id": "SYN-C-002",
        "name": "Synthetic Prospect Two",
        "email": "two@unknown-domain.example",
        "account": "SYN-A-002",
    },
]

SEED_CONFIG = {"template": "value_v1", "followup_cadence_days": 3, "max_followups": 2}

SEED_EVAL_CASES = [
    {
        "id": "ACME-T1",
        "event": {"type": "bounced", "days_since_last": 9, "followups_sent": 0},
        "expect": {"action": "stop", "reason": "bounced"},
    },
    {
        "id": "ACME-T2",
        "event": {"type": "no_reply", "days_since_last": 4, "followups_sent": 0},
        "expect": {"action": "send_followup", "template": "value_v2", "followup_number": 1},
    },
    {
        "id": "ACME-T3",
        "event": {"type": "no_reply", "days_since_last": 4, "followups_sent": 2},
        "expect": {"action": "stop", "reason": "max_followups"},
    },
]


def seeded_view() -> dict[str, Any]:
    """Run the seeded fictional workspace through the gate, enrichment
    and one tuning proposal, and return the view."""
    workspace = Workspace("SYN-CUST-ACME", SEED_CONTACTS)
    executor = ToolExecutor()
    gate = [
        executor.invoke(tool, {}) for tool in ("crm_read", "send_sequence_email", "delete_record")
    ]
    enrichments = []
    for contact in SEED_CONTACTS:
        result = enrich_contact(contact)
        if result["status"] == "ENRICHED":
            workspace.set_enrichment(
                contact["contact_id"],
                {"company_size_band": result["company_size_band"], "industry": result["industry"]},
            )
        enrichments.append(result)
    proposed = {"template": "value_v2", "followup_cadence_days": 3, "max_followups": 2}
    tuning = propose_tuning(SEED_CONFIG, proposed, SEED_EVAL_CASES)
    return {
        "customer_id": workspace.customer_id,
        "gate_decisions": gate,
        "enrichments": enrichments,
        "tuning": {"current": SEED_CONFIG, "proposed": proposed, **tuning},
    }
