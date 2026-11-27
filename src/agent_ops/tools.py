"""The three allowlisted tools. Nothing else may touch a case.

1. client_search — governed client agent records the requester may
   see, freshest first, for the case's client only. Eval search over
   the local corpus runs inside it as its evidence step
   (``eval_search``, a helper, not a tool): it finds eval and
   monitoring records for the request over governed data only, so the
   draft is the only place an eval can be cited from.
2. deploy_check — the approval chain for the case's domain, fit-gap,
   risk, approvals, and a Pydantic-validated structured ops plan.
   Checks only; it changes no system and sends nothing.
3. ops_draft — a deploy plan plus monitoring and incident playbook
   draft for a human ops lead to approve. Draft only: it never applies
   a production change, never rolls anything back, never messages a
   client, and never claims an agent is ready without evidence. The
   structured ops plan travels inside the draft, and the lead message
   travels inside the draft too.

The eval search and the deploy check are helpers of the tools, not a
fourth tool: keeping the tool surface at three keeps the evidence
attached to the thing being approved.
"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, Field

from agent_ops import guardrail
from agent_ops.inventory import APPROVALS, EVALS, RECORDS
from agent_ops.packet import (
    Case,
    Record,
    case_from_dict,
    record_from_dict,
    record_to_dict,
)

ALLOWED_TOOLS = (
    "client_search",
    "deploy_check",
    "ops_draft",
)

MESSAGE_PURPOSES = (
    "request_approval",
    "request_info",
    "escalation_notice",
)

# Request words that mark a production-change intent. An agent whose
# restrictions forbid production changes gets a contraindication, not
# an ops plan, when the request asks for one.
PRODUCTION_KEYWORDS = (
    "production",
    "go-live",
    "go live",
    "cutover",
)

# Request words mapped to the eval type they ask about.
CHANGE_KEYWORDS = {
    "deploy": "deploy",
    "deployment": "deploy",
    "rollback": "rollback",
    "monitor": "monitor",
    "monitoring": "monitor",
    "incident": "incident",
    "report": "report",
    "reporting": "report",
    "status": "report",
}


@dataclass(frozen=True)
class ClientMatch:
    """One agent record that can satisfy the case, with its source."""

    record: Record
    source: str


@dataclass(frozen=True)
class EvalRecord:
    """One eval / monitoring record from the local corpus."""

    id: str
    name: str
    change_type: str
    complexity: int
    tested: bool
    agent: str


class OpsPlan(BaseModel):
    """A structured ops plan. Pydantic-validated: ranges are enforced
    here, and the agent only ever plans around an eval the eval search
    returned for this agent."""

    plan_id: str
    plan_name: str
    kind: str = Field(pattern="^(deploy|rollback|monitor|incident|report)$")
    phases: int = Field(ge=1, le=6)
    steps: int = Field(ge=1, le=30)
    duration_days: int = Field(ge=1, le=90)
    risk: str = Field(pattern="^(low|moderate|high)$")
    rollback_hours: int = Field(ge=1, le=72)


@dataclass(frozen=True)
class OpsCheck:
    """The result of deploy_check. Check only: it changes no system
    and sends nothing. ``plan`` is None when the request is
    contraindicated or no safe eval exists."""

    approval_id: str
    approval_name: str
    contraindications: list[str]
    safe: bool
    plan: OpsPlan | None


@dataclass(frozen=True)
class Draft:
    """A drafted message to the agent's ops lead. ``sent`` is always
    False: it sends nothing."""

    to_lead: str
    to_requester_id: str
    purpose: str
    subject: str
    body: str
    sent: bool = False


@dataclass(frozen=True)
class OpsDraft:
    """A drafted ops plan plus monitoring and incident playbook. Status
    is always 'draft': it applies no production change, rolls nothing
    back, and messages no client.

    ``shared`` and ``sent`` are always False on the draft itself —
    only human confirmations (gates 1 and 2) may flip them on the agent
    result. The plan is draft-only by construction: it cites corpus
    evidence only, and any production change, data-migration risk or
    red-flag signal pauses the run before a draft is ever built.
    """

    agent_id: str
    client: str
    requester_id: str
    summary: str
    plan: OpsPlan | None
    approval_id: str
    steps: list[str]
    lead_message: Draft
    status: str = "draft"
    shared: bool = False
    sent: bool = False


def client_search(case: Case) -> list[ClientMatch]:
    """Tool 1: agent records that can satisfy the case, freshest first.

    A record matches only when every fact is known and passes: it is an
    agent record, visible to the case's requester (per-requester
    isolation), belongs to the case's client (per-client isolation),
    its domain matches, its schema and freshness are known, and its
    freshness is within its domain's ceiling and the case's target.
    Unknown facts exclude the record (G3) rather than being guessed.
    """
    matches = []
    for record in case.records:
        if record.kind != "agent":
            continue
        if record.visible_to not in ("shared", case.requester_id):
            continue
        if record.client and record.client != case.client:
            continue
        if record.domain != case.domain:
            continue
        if record.duplicate_of is not None:
            continue
        if record.schema is None or record.freshness_days is None:
            continue
        if record.freshness_days > guardrail.DOMAIN_MAX_STALENESS[record.domain]:
            continue
        if record.freshness_days > case.freshness_target_days:
            continue
        matches.append(ClientMatch(record=record, source=record.id))
    matches.sort(key=lambda match: (match.record.freshness_days or 0, match.record.id))
    return matches


def eval_search(case: Case, agent: Record) -> list[EvalRecord]:
    """Eval search over the local corpus (helper, not a tool).

    Eval records are matched by change-type keywords in the request;
    with no keyword every eval on the agent is a candidate. Untested
    eval records are excluded for an agent whose restrictions forbid
    them. The search never invents an eval: it returns only rows from
    the corpus.
    """
    request = case.request_text.lower()
    wanted = {ctype for word, ctype in CHANGE_KEYWORDS.items() if word in request}
    untested_forbidden = any("untested" in r.lower() for r in agent.restrictions)
    results = []
    for data in EVALS:
        facts = data["facts"]
        if facts["agent"] != agent.id:
            continue
        if wanted and facts["change_type"] not in wanted:
            continue
        if untested_forbidden and not facts["tested"]:
            continue
        results.append(
            EvalRecord(
                id=data["id"],
                name=data["name"],
                change_type=facts["change_type"],
                complexity=facts["complexity"],
                tested=facts["tested"],
                agent=facts["agent"],
            )
        )
    results.sort(key=lambda record: (record.complexity, record.id))
    return results


def _approval_for_domain(case: Case) -> dict | None:
    """The approval record in the case for the case's domain, if any."""
    for record in case.records:
        if record.kind == "approval" and record.domain == case.domain:
            return {
                "id": record.id,
                "name": record.name,
                "facts": record.facts,
            }
    return None


def deploy_check(case: Case) -> OpsCheck:
    """Tool 2: the approval chain, fit-gap, risk, approvals, and a
    Pydantic-validated structured ops plan.

    The check runs only on a case with a matching governed agent
    record. It checks only: it changes no system and sends nothing. A
    request that asks for a production change an agent restriction
    forbids is a contraindication, and the plan is withheld.
    """
    matches = client_search(case)
    if not matches:
        raise ValueError("no governed agent record matches this case")
    agent = matches[0].record
    approval = _approval_for_domain(case)
    if approval is None:
        defaults = [a for a in APPROVALS if a["domain"] == case.domain]
        if not defaults:
            raise ValueError(f"no approval chain for domain {case.domain!r}")
        approval = {"id": defaults[0]["id"], "name": defaults[0]["name"], "facts": {}}
    request = case.request_text.lower()
    contraindications = []
    if any(keyword in request for keyword in PRODUCTION_KEYWORDS):
        for restriction in agent.restrictions:
            if "no production change" in restriction.lower():
                contraindications.append(f"Production change is contraindicated: {restriction}.")
    plan = None
    if not contraindications:
        dependencies = eval_search(case, agent)
        if dependencies:
            best = dependencies[0]
            coverage = agent.facts.get("test_coverage_pct") or 0
            risk = "low" if coverage >= 90 else "moderate" if coverage >= 80 else "high"
            plan = OpsPlan(
                plan_id=f"PLAN-{agent.id}",
                plan_name=f"{best.change_type.title()} {best.name} for {agent.name}",
                kind=best.change_type,
                phases=3,
                steps=4 + best.complexity,
                duration_days=14 + best.complexity,
                risk=risk,
                rollback_hours=24,
            )
    return OpsCheck(
        approval_id=approval["id"],
        approval_name=approval["name"],
        contraindications=contraindications,
        safe=not contraindications,
        plan=plan,
    )


def lead_message(case: Case, agent: Record, purpose: str) -> Draft:
    """Build a message draft to the agent's ops lead. It is never sent.

    The body cites corpus facts only — never a fact the corpus does
    not know — and any sensitive data quoted from the record is redacted
    before the draft leaves the corpus (G3).
    """
    if purpose not in MESSAGE_PURPOSES:
        raise ValueError(f"unknown message purpose: {purpose!r}")
    description = guardrail.redact_pii(agent.description)
    if purpose == "request_approval":
        subject = f"Ops plan to approve — {agent.name} ({agent.id})"
        body = (
            f"Hello {agent.owner}, please review this ops plan draft for "
            f"{case.requester_name} ('{case.request_text}'). "
            f"Corpus note: {description} The draft changes no system until "
            "you confirm it — nothing is sent to the client until a second "
            "confirmation. "
            f"Freshness target: {case.freshness_target_days}d."
        )
    elif purpose == "request_info":
        subject = f"More information needed — {agent.name} ({agent.id})"
        body = (
            f"Hello {agent.owner}, we need one more detail to draft an "
            f"ops plan for {case.requester_name} ('{case.request_text}'). "
            f"Corpus note: {description} Could you confirm which approval "
            "chain this should follow?"
        )
    else:  # escalation_notice
        subject = f"Escalation — {agent.name} ({agent.id})"
        body = (
            f"Hello {agent.owner}, {agent.id} ({agent.name}) has been "
            "escalated to a human ops lead for review. "
            f"Corpus note: {description} We will update you once they have "
            "looked at it."
        )
    return Draft(
        to_lead=agent.owner,
        to_requester_id=case.requester_id,
        purpose=purpose,
        subject=subject,
        body=body,
    )


def ops_draft(case: Case, agent_id: str) -> OpsDraft:
    """Tool 3: draft an ops plan plus monitoring and incident playbook
    for one matching agent.

    The draft is a draft: it applies no production change, rolls
    nothing back, and messages no client. Only an agent returned by
    client_search may be drafted. The structured ops plan travels
    inside the draft (built by deploy_check), and the lead message
    travels inside the draft too.
    """
    matches = {match.record.id: match for match in client_search(case)}
    if agent_id not in matches:
        raise ValueError(f"agent {agent_id!r} is not a confirmed match for this case")
    agent = matches[agent_id].record
    check = deploy_check(case)
    steps = [
        f"Answer the request with the governed agent record {agent.id} "
        f"({agent.name}): {agent.facts.get('dependency_count')} dependencies, "
        f"eval score {agent.facts.get('eval_score_pct')}%, "
        f"accuracy {agent.facts.get('accuracy_pct')}%, "
        f"p95 latency {agent.facts.get('latency_ms_p95')}ms.",
    ]
    if check.plan is not None:
        steps.append(
            f"Structured ops plan (Pydantic-validated): "
            f"{check.plan.plan_name} ({check.plan.plan_id}), "
            f"{check.plan.phases} phases, {check.plan.steps} steps, "
            f"{check.plan.duration_days} days, {check.plan.risk} risk, "
            f"rollback in {check.plan.rollback_hours}h."
        )
    steps.append(f"Approval chain followed: {check.approval_name} ({check.approval_id}).")
    steps.append(
        "Monitoring and incident playbook draft: accuracy drift watch, "
        "exception queue handling, and the client status report, for the "
        "ops lead to adapt."
    )
    if agent.requires:
        steps.append(f"Pre-change step (human): {agent.requires}")
    steps.append(
        "Ops lead confirmation required before sharing with the client, "
        "and a second confirmation before any production change, rollback, "
        "or client message."
    )
    summary = guardrail.redact_pii(agent.description)
    return OpsDraft(
        agent_id=agent.id,
        client=agent.client,
        requester_id=case.requester_id,
        summary=summary,
        plan=check.plan,
        approval_id=check.approval_id,
        steps=steps,
        lead_message=lead_message(case, agent, "request_approval"),
    )


def read_case(data: dict) -> Case:
    """Load and validate a case. Raises ValueError if malformed."""
    return case_from_dict(data)


def record_by_id(record_id: str) -> Record:
    """Look a corpus record up by id (for tests and the MCP server)."""
    for data in RECORDS:
        if data["id"] == record_id:
            return record_from_dict(data)
    raise ValueError(f"unknown record: {record_id!r}")


def fitting_records(
    requester_id: str, domain: str, freshness_target_days: int, client: str
) -> list[dict]:
    """Records that can satisfy a request, with every fact known."""
    case = case_from_dict(
        {
            "id": "AOP-FIT",
            "category": "clean",
            "requester_id": requester_id,
            "requester_name": "fit check",
            "request_text": "fit check",
            "domain": domain,
            "freshness_target_days": freshness_target_days,
            "client": client,
            "records": [
                {
                    **r,
                    "schema": None if r.get("schema") is None else [dict(c) for c in r["schema"]],
                }
                for r in RECORDS
            ],
        }
    )
    return [record_to_dict(m.record) for m in client_search(case)]
