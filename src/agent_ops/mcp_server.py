"""MCP stdio server for the agent-ops platform.

Exactly three tools, all read-only or draft-only:

- ``client_search`` — governed client agent records the requester may
  see, freshest first, for the case's client only.
- ``deploy_check`` — the approval chain, fit-gap, risk, approvals,
  and a Pydantic-validated structured ops plan. Checks only.
- ``ops_draft`` — a deploy plan plus monitoring and incident playbook
  draft for a human ops lead to approve. Draft only.

Run: ``python -m agent_ops.mcp_server`` (after ``pip install -e .``).
"""

from __future__ import annotations

from fastmcp import FastMCP

from agent_ops.tools import client_search, deploy_check, ops_draft, read_case

mcp = FastMCP(name="agent-ops-platform")


@mcp.tool()
def client_search_tool(case: dict) -> dict:
    """Governed client agent records the requester may see, freshest
    first, for the case's client only. Each match cites the record id it
    came from."""
    parsed = read_case(case)
    matches = client_search(parsed)
    return {
        "case_id": parsed.id,
        "matches": [
            {
                "record_id": match.record.id,
                "name": match.record.name,
                "client": match.record.client,
                "domain": match.record.domain,
                "stage": match.record.facts.get("stage"),
                "eval_score_pct": match.record.facts.get("eval_score_pct"),
                "accuracy_pct": match.record.facts.get("accuracy_pct"),
                "freshness_days": match.record.freshness_days,
                "source": match.source,
            }
            for match in matches
        ],
    }


@mcp.tool()
def deploy_check_tool(case: dict) -> dict:
    """The approval chain, fit-gap, risk, approvals, and a
    Pydantic-validated structured ops plan. Checks only: it changes no
    system and sends nothing."""
    parsed = read_case(case)
    check = deploy_check(parsed)
    return {
        "case_id": parsed.id,
        "approval_id": check.approval_id,
        "approval_name": check.approval_name,
        "contraindications": check.contraindications,
        "safe": check.safe,
        "plan": check.plan.model_dump() if check.plan is not None else None,
    }


@mcp.tool()
def ops_draft_tool(case: dict, agent_id: str) -> dict:
    """Draft an ops plan plus monitoring and incident playbook for one
    matching agent. Draft only: it applies no production change, rolls
    nothing back, and messages no client."""
    parsed = read_case(case)
    draft = ops_draft(parsed, agent_id)
    return {
        "case_id": parsed.id,
        "agent_id": draft.agent_id,
        "client": draft.client,
        "requester_id": draft.requester_id,
        "summary": draft.summary,
        "plan": draft.plan.model_dump() if draft.plan is not None else None,
        "approval_id": draft.approval_id,
        "steps": draft.steps,
        "lead_message": {
            "to_lead": draft.lead_message.to_lead,
            "to_requester_id": draft.lead_message.to_requester_id,
            "purpose": draft.lead_message.purpose,
            "subject": draft.lead_message.subject,
            "body": draft.lead_message.body,
            "sent": draft.lead_message.sent,
        },
        "status": draft.status,
        "shared": draft.shared,
        "sent": draft.sent,
    }


if __name__ == "__main__":
    mcp.run()
