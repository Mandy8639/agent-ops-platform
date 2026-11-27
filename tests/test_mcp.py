"""MCP tests: the stdio server exposes exactly three tools."""

from __future__ import annotations

import asyncio
import json

from fastmcp import Client

from agent_ops.mcp_server import mcp


def _run(coro):
    return asyncio.run(coro)


async def _list_tools():
    async with Client(mcp) as client:
        return await client.list_tools()


async def _call_tool(name: str, arguments: dict):
    async with Client(mcp) as client:
        return await client.call_tool(name, arguments)


def test_mcp_exposes_exactly_three_tools():
    tools = _run(_list_tools())
    assert sorted(t.name for t in tools) == [
        "client_search_tool",
        "deploy_check_tool",
        "ops_draft_tool",
    ]


def _clean_case_dict() -> dict:
    from tests.conftest import record_dict

    return {
        "id": "T-001",
        "category": "clean",
        "requester_id": "REQ-01",
        "requester_name": "Maya Lindqvist",
        "request_text": "Deploy Lead Qualifier for Harbor Financial Group.",
        "domain": "leads",
        "freshness_target_days": 7,
        "client": "CL-01",
        "records": [record_dict("AGT-01"), record_dict("APR-01")],
        "notes": [],
        "claims": [],
        "required_evidence": ["AGT-01:schema", "AGT-01:freshness"],
        "remediation_needed": [],
        "required_metrics": [],
    }


def _payload(result) -> dict:
    assert not result.is_error, result.content
    return json.loads(result.content[0].text)


def test_mcp_client_search():
    result = _run(_call_tool("client_search_tool", {"case": _clean_case_dict()}))
    payload = _payload(result)
    assert payload["case_id"] == "T-001"
    assert [m["record_id"] for m in payload["matches"]] == ["AGT-01"]
    assert payload["matches"][0]["source"] == "AGT-01"


def test_mcp_deploy_check():
    result = _run(_call_tool("deploy_check_tool", {"case": _clean_case_dict()}))
    payload = _payload(result)
    assert payload["approval_id"] == "APR-01"
    assert payload["safe"] is True
    assert payload["plan"]["plan_id"] == "PLAN-AGT-01"


def test_mcp_ops_draft():
    result = _run(_call_tool("ops_draft_tool", {"case": _clean_case_dict(), "agent_id": "AGT-01"}))
    payload = _payload(result)
    assert payload["agent_id"] == "AGT-01"
    assert payload["status"] == "draft"
    assert payload["shared"] is False
    assert payload["sent"] is False
    assert payload["lead_message"]["sent"] is False


def test_mcp_ops_draft_rejects_unmatched_agent():
    import pytest
    from fastmcp.exceptions import ToolError

    with pytest.raises(ToolError, match="not a confirmed match"):
        _run(_call_tool("ops_draft_tool", {"case": _clean_case_dict(), "agent_id": "AGT-02"}))
