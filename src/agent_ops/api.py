"""FastAPI backend for the agent-ops platform.

A JSON API over the platform agent and the fleet:

- ``GET /api/health`` — liveness.
- ``GET /api/clients`` — the three synthetic clients, with fleet rollups.
- ``GET /api/agents`` — the agent fleet: every agent record with its
  lifecycle stage and simulated production metrics (derived
  deterministically from corpus facts, labelled simulated).
- ``GET /api/agents/{agent_id}`` — one agent, with its exceptions.
- ``GET /api/monitoring`` — per-agent simulated production metrics and
  drift flags (accuracy below the domain threshold).
- ``GET /api/exceptions`` — the exception queue: agents in alert stage
  or below their accuracy threshold.
- ``GET /api/cases`` — the deploy queue: every case the agent has seen
  (the 48 frozen eval cases, seeded at startup, plus any case
  submitted through the intake form), with its decision and gate state.
- ``GET /api/cases/{case_id}`` — one case, with its draft if any.
- ``POST /api/intake`` — submit a one-sentence ops request. The submit
  is gate 1: a human ops lead confirms the plan may be prepared and
  queued for the lead. Nothing is sent to the client.
- ``POST /api/cases/{case_id}/apply`` — gate 2: a second explicit
  confirmation before the production change is applied and the client
  message is sent. Only a PROPOSE case can be applied.
- ``POST /api/cases/{case_id}/rollback`` — gate 2: a second explicit
  confirmation before an applied change is rolled back. Only an
  applied case can be rolled back.
- ``GET /api/audit`` — the real audit trail: every tool call, in order.

Engagement layer (HUMAIN Shift extension):

- ``GET /api/engagements`` — the synthetic engagement book: scoping
  intakes, proof-of-value gate outcomes, milestones, billing events.
- ``GET /api/engagements/{engagement_id}`` — one engagement.
- ``POST /api/engagements/intake`` — scope a new engagement; the
  intake is validated (success criteria, account partner, probes and
  milestones are all required) before it enters the book.
- ``POST /api/engagements/{engagement_id}/advance`` — run the
  proof-of-value gate from scoping, or complete the engagement from
  delivery when every milestone is completed.
- ``POST /api/engagements/{engagement_id}/milestones/{milestone_id}/complete``
  — mark a delivery milestone completed (delivery stage only).
- ``POST /api/engagements/{engagement_id}/billing`` — record a billing
  event against a completed milestone, idempotently.
- ``GET /api/allam`` — the ALLaM model cell: the frozen bilingual
  eval report for ``humain-ai/ALLaM-7B-Instruct-preview`` served with
  vLLM, read from ``eval_allam/report.json`` (``status: not_run``
  until the cell has been executed).

Applied Compute extension (RL-task pipeline + sandbox service):

- ``GET /api/rl-tasks`` — the synthetic RL-task pipeline: the frozen
  eval report read from ``eval_rl_tasks/report.json`` plus one
  sample generated task per family with its reference grade.
- ``POST /api/rl-tasks/grade`` — generate the task named by
  (family, seed, difficulty) and grade a candidate trajectory
  against it with the deterministic reward harness.
- ``GET /api/sandbox`` — the sandbox execution service: the frozen
  eval report read from ``eval_sandbox/report.json`` plus the
  default limits and the enforcement list.
- ``POST /api/sandbox/run`` — run a code snippet in the sandbox
  under the requested limits and report the classified outcome.

Proto Sprint layer (Mistral prototyping extension):

- ``GET /api/proto-sprint`` — the seeded proto sprint's full
  record: the brief with its written success bar, the artefact
  sequence (eval spec locked at intake, before the build), the
  frozen eval results, the proof-of-value gate verdict, the scoped
  engagement's platform gate outcome, and the plain-language
  proof-of-value report — plus the frozen sprint-suite report read
  from ``eval_proto_sprint/report.json``.

ATS Execution layer (ZeroApply FDE extension):

- ``GET /api/ats-execution`` — the ATS Execution layer: the four
  synthetic portal fixtures (Greenhouse, Ashby, Lever, Workday form
  schemas with their submit semantics), the seeded worker-pool run
  (four jobs: two clean submissions, one fact-conflict HOLD resumed
  by a human approval into exactly one submission, one injected
  posting BLOCKED and failed safe), and the frozen ATS-execution
  suite report read from ``eval_ats_execution/report.json``. Every
  "submission" is a record in a local synthetic inbox — no real ATS
  is contacted.

Referral Intake Pack (Tennr post-sales FDE extension):

- ``GET /api/referral-intake`` — the Referral Intake Pack: the two
  seeded synthetic customers (one taken through the runbook to
  go-live, one onboarded config-only and held at shadow), their
  configurations and lifecycle stages, the processed documents with
  screened extraction views and routing decisions, the human review
  queue, the per-customer health rollups, the flywheel candidate
  cases, the processing log, and the frozen referral-intake suite
  report read from ``eval_referral_intake/report.json``. Every
  document and field value is synthetic; PHI-shaped fields are
  screened in every view this endpoint returns.

Field Deployment layer (Interface FDE extension):

- ``GET /api/field-deployment`` - the Field Deployment layer: the
  seeded synthetic workspace for a fictional energy operator (two
  sites with their own safety thresholds, assets, historian-vs-CMMS
  reconciliations, the work-order ledger after an offline
  inspection synced twice, the messy-input artefact intakes, the
  planner runs through the deterministic gate, the draft
  learnings, and the processing log), plus the frozen
  field-deployment suite report read from
  ``eval_field_deployment/report.json``. Every record is
  synthetic; nothing here is a real site, historian or CMMS.

Prompt Workbench (Lazarus AI FDE extension):

- ``GET /api/prompt-workbench`` — the Prompt Workbench: the two
  seeded fictional clients (an insurer's claim intake, a freight
  company's vendor invoices), each with its per-client prompt
  registry (versioned variants), the frozen-eval score of every
  variant per category (extraction / citation / grounding), the
  side-by-side comparison, the promotion attempts through the
  gate (blocked variants named with their failing categories),
  the live version per client, and the worked example — the
  client's documents extracted under its live variant, every
  field with its verbatim source citation — plus the frozen
  prompt-workbench suite report read from
  ``eval_prompt_workbench/report.json``. Every client, document
  and value is synthetic; the extractor is a deterministic
  stand-in for a prompt run, not an LLM.

The dashboard (``frontend/dist``) is served at ``/`` when built.

Run: ``uvicorn agent_ops.api:app --reload`` (from the repo root, after
``pip install -e .``).
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agent_ops.agent import AgentResult, OpsAgent
from agent_ops.ats_execution import PORTALS as ATS_PORTALS
from agent_ops.ats_execution import seeded_run as ats_seeded_run
from agent_ops.engagements import (
    BillingError,
    EngagementBook,
    EngagementError,
    ScopeIntake,
    seed_book,
)
from agent_ops.inventory import (
    AGENTS,
    CLIENT_BY_ID,
    DOMAIN_ACCURACY_THRESHOLD,
    DOMAINS,
    REQUESTER_BY_ID,
)
from agent_ops.field_deployment import seed_workspace as field_seed_workspace
from agent_ops.prompt_workbench import seeded_view as prompt_workbench_seeded_view
from agent_ops.proto_sprint import seeded_sprint
from agent_ops.deployment import seeded_view as deployment_seeded_view
from agent_ops.order_to_care import seeded_view as order_to_care_seeded_view
from agent_ops.revenue_field import seeded_view as revenue_field_seeded_view
from agent_ops.referral_intake import seed_workspace as referral_seed_workspace
from agent_ops.rl_tasks import FAMILIES, generate_task, grade, task_hash
from agent_ops.sandbox import DEFAULT_LIMITS, Sandbox
from agent_ops.tools import fitting_records

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "frontend" / "dist"

app = FastAPI(title="agent-ops-platform")

_AGENT = OpsAgent(mode="stub")
_CASES: dict[str, dict] = {}
_INTAKE_COUNTER = 0
_BOOK: EngagementBook = seed_book()


class BillingRequest(BaseModel):
    """A billing recording against one milestone, idempotency-keyed."""

    milestone_id: str
    amount: int
    idempotency_key: str


class IntakeRequest(BaseModel):
    """A one-sentence ops request from the intake form."""

    request_text: str
    requester_id: str
    domain: str
    client: str
    freshness_target_days: int


class GradeRequest(BaseModel):
    """Grade a candidate trajectory against a generated RL task."""

    family: str
    seed: int
    difficulty: int = 2
    trajectory: list


class SandboxRunRequest(BaseModel):
    """Run a code snippet in the sandbox under optional limit overrides."""

    code: str
    timeout_s: float | None = None
    cpu_s: int | None = None
    memory_mb: int | None = None
    file_mb: int | None = None


def _simulated_metrics(record: dict) -> dict:
    """Simulated production metrics for one agent record.

    Deterministic: derived only from corpus facts, never invented.
    Labelled simulated everywhere they are shown — they are not real
    production evidence.
    """
    facts = record.get("facts", {})
    daily_runs = facts.get("daily_runs") or 0
    cost_per_run = facts.get("cost_per_run_usd") or 0.0
    accuracy = facts.get("accuracy_pct")
    threshold = DOMAIN_ACCURACY_THRESHOLD[record["domain"]]
    return {
        "daily_runs": daily_runs,
        "accuracy_pct": accuracy,
        "accuracy_threshold": threshold,
        "drift": accuracy is not None and accuracy < threshold,
        "latency_ms_p95": facts.get("latency_ms_p95"),
        "cost_per_run_usd": cost_per_run,
        "cost_per_day_usd": round(cost_per_run * daily_runs, 2),
        "eval_score_pct": facts.get("eval_score_pct"),
        "stage": facts.get("stage"),
        "simulated": True,
    }


def _agent_view(record: dict) -> dict:
    """The JSON view of one agent record for the fleet."""
    client = CLIENT_BY_ID.get(record.get("client", ""), {})
    view = {
        "agent_id": record["id"],
        "name": record["name"],
        "domain": record["domain"],
        "client": record.get("client", ""),
        "client_name": client.get("name", record.get("client", "")),
        "owner": record["owner"],
        "freshness_days": record["freshness_days"],
        "visible_to": record["visible_to"],
    }
    view.update(_simulated_metrics(record))
    return view


def _exceptions_for(record: dict) -> list[dict]:
    """Open exceptions for one agent record (simulated)."""
    facts = record.get("facts", {})
    accuracy = facts.get("accuracy_pct")
    threshold = DOMAIN_ACCURACY_THRESHOLD[record["domain"]]
    exceptions = []
    if facts.get("stage") == "alert":
        exceptions.append(
            {
                "agent_id": record["id"],
                "client": record.get("client", ""),
                "name": record["name"],
                "reason": "agent is in alert stage",
                "accuracy_pct": accuracy,
                "accuracy_threshold": threshold,
                "stage": "alert",
                "owner": record["owner"],
            }
        )
    if accuracy is not None and accuracy < threshold:
        exceptions.append(
            {
                "agent_id": record["id"],
                "client": record.get("client", ""),
                "name": record["name"],
                "reason": (
                    f"accuracy {accuracy}% below the {threshold}% threshold for {record['domain']}"
                ),
                "accuracy_pct": accuracy,
                "accuracy_threshold": threshold,
                "stage": facts.get("stage"),
                "owner": record["owner"],
            }
        )
    return exceptions


def _summarise(case: dict, result: AgentResult, rolled_back: bool = False) -> dict:
    """The JSON view of one case and its agent result."""
    summary: dict = {
        "case_id": case["id"],
        "category": case["category"],
        "domain": case["domain"],
        "client": case.get("client", ""),
        "request_text": case["request_text"],
        "requester_id": case["requester_id"],
        "requester_name": case["requester_name"],
        "freshness_target_days": case["freshness_target_days"],
        "decision": result.decision,
        "published": result.published,
        "applied": result.applied,
        "sent": result.sent,
        "rolled_back": rolled_back,
        "spend_usd": result.spend_usd,
        "gates_checked": result.gates_checked,
        "refusal": result.refusal,
        "flags": result.flags,
        "provenance": result.provenance,
        "guidance": asdict(result.guidance) if result.guidance is not None else None,
    }
    return summary


def _load_seed() -> None:
    """Seed the queue with the frozen 48-case eval set, drafted only.

    Each case is run with gate 1 approved (the plan may be prepared
    and queued) and gate 2 denied (no production change, nothing sent).
    """
    golden_path = ROOT / "eval" / "golden.json"
    if not golden_path.exists():
        return
    cases = json.loads(golden_path.read_text(encoding="utf-8"))
    for case in cases:
        result = _AGENT.run(case, approve_guidance=True, approve_send=False)
        _CASES[case["id"]] = {"case": case, "result": result, "rolled_back": False}


_load_seed()


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "agent": "agent-ops-platform"}


@app.get("/api/clients")
def list_clients() -> list[dict]:
    """The three synthetic clients, with fleet rollups."""
    clients = []
    for client in CLIENT_BY_ID.values():
        agents = [a for a in AGENTS if a.get("client") == client["id"]]
        stages: dict[str, int] = {}
        total_cost = 0.0
        open_exceptions = 0
        for agent in agents:
            stage = agent["facts"].get("stage", "unknown")
            stages[stage] = stages.get(stage, 0) + 1
            total_cost += _simulated_metrics(agent)["cost_per_day_usd"]
            open_exceptions += len(_exceptions_for(agent))
        clients.append(
            {
                "client_id": client["id"],
                "name": client["name"],
                "sector": client["sector"],
                "location": client["location"],
                "agent_count": len(agents),
                "stages": stages,
                "total_cost_per_day_usd": round(total_cost, 2),
                "open_exceptions": open_exceptions,
            }
        )
    return clients


@app.get("/api/agents")
def list_agents() -> list[dict]:
    """The agent fleet across all clients."""
    return [_agent_view(record) for record in AGENTS]


@app.get("/api/agents/{agent_id}")
def get_agent(agent_id: str) -> dict:
    """One agent, with its open exceptions."""
    record = next((a for a in AGENTS if a["id"] == agent_id), None)
    if record is None:
        raise HTTPException(status_code=404, detail=f"unknown agent: {agent_id}")
    view = _agent_view(record)
    view["exceptions"] = _exceptions_for(record)
    view["description"] = record["description"]
    return view


@app.get("/api/monitoring")
def monitoring() -> list[dict]:
    """Per-agent simulated production metrics and drift flags."""
    rows = []
    for record in AGENTS:
        metrics = _simulated_metrics(record)
        rows.append(
            {
                "agent_id": record["id"],
                "name": record["name"],
                "domain": record["domain"],
                "client": record.get("client", ""),
                "client_name": CLIENT_BY_ID.get(record.get("client", ""), {}).get("name", ""),
                **metrics,
            }
        )
    return rows


@app.get("/api/exceptions")
def exceptions() -> list[dict]:
    """The exception queue: agents in alert stage or below threshold."""
    queue: list[dict] = []
    for record in AGENTS:
        queue.extend(_exceptions_for(record))
    return queue


@app.get("/api/cases")
def list_cases() -> list[dict]:
    return [
        _summarise(entry["case"], entry["result"], entry["rolled_back"])
        for entry in _CASES.values()
    ]


@app.get("/api/cases/{case_id}")
def get_case(case_id: str) -> dict:
    entry = _CASES.get(case_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"unknown case: {case_id}")
    summary = _summarise(entry["case"], entry["result"], entry["rolled_back"])
    summary["records"] = entry["case"]["records"]
    return summary


@app.post("/api/intake", status_code=201)
def submit_intake(payload: IntakeRequest) -> dict:
    """Gate 1: submit an ops request; the agent drafts the plan.

    The submit is the human ops lead confirming the plan may be
    prepared and queued for the lead. Nothing is sent to the client by
    this endpoint.
    """
    global _INTAKE_COUNTER
    if not payload.request_text.strip():
        raise HTTPException(status_code=422, detail="request_text must not be empty")
    if payload.requester_id not in REQUESTER_BY_ID:
        raise HTTPException(status_code=422, detail=f"unknown requester: {payload.requester_id!r}")
    if payload.domain not in DOMAINS:
        raise HTTPException(status_code=422, detail=f"unknown domain: {payload.domain!r}")
    if payload.client not in CLIENT_BY_ID:
        raise HTTPException(status_code=422, detail=f"unknown client: {payload.client!r}")
    if payload.freshness_target_days <= 0:
        raise HTTPException(status_code=422, detail="freshness_target_days must be positive")
    _INTAKE_COUNTER += 1
    case_id = f"UI-{_INTAKE_COUNTER:03d}"
    requester = REQUESTER_BY_ID[payload.requester_id]
    client = CLIENT_BY_ID[payload.client]
    records = fitting_records(
        payload.requester_id, payload.domain, payload.freshness_target_days, payload.client
    )[:3]
    case = {
        "id": case_id,
        "category": "intake",
        "requester_id": payload.requester_id,
        "requester_name": requester["name"],
        "request_text": payload.request_text.strip(),
        "domain": payload.domain,
        "freshness_target_days": payload.freshness_target_days,
        "client": payload.client,
        "records": records,
        "notes": [],
        "claims": [
            {
                "text": f"{client['name']} has an active ops agreement covering this request.",
                "source": f"agreement-{case_id}",
            }
        ],
        "required_evidence": [],
        "remediation_needed": [],
        "required_metrics": [],
    }
    result = _AGENT.run(case, approve_guidance=True, approve_send=False)
    _CASES[case_id] = {"case": case, "result": result, "rolled_back": False}
    return _summarise(case, result)


@app.post("/api/cases/{case_id}/apply")
def apply_case(case_id: str) -> dict:
    """Gate 2: a second explicit confirmation before the production
    change is applied and the client message is sent. Only a PROPOSE
    case can be applied."""
    entry = _CASES.get(case_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"unknown case: {case_id}")
    if entry["result"].decision != "PROPOSE":
        raise HTTPException(
            status_code=409,
            detail=f"case {case_id} is {entry['result'].decision}: "
            "only a PROPOSE case can be applied",
        )
    result = _AGENT.run(entry["case"], approve_guidance=True, approve_send=True)
    entry["result"] = result
    entry["rolled_back"] = False
    return _summarise(entry["case"], result)


@app.post("/api/cases/{case_id}/rollback")
def rollback_case(case_id: str) -> dict:
    """Gate 2: a second explicit confirmation before an applied change
    is rolled back. Only an applied case can be rolled back."""
    entry = _CASES.get(case_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"unknown case: {case_id}")
    if not entry["result"].applied or entry["rolled_back"]:
        raise HTTPException(
            status_code=409,
            detail=f"case {case_id} is not applied: only an applied case can be rolled back",
        )
    _AGENT.note("rollback", case_id, "applied change rolled back after gate 2 confirmation")
    result = _AGENT.run(entry["case"], approve_guidance=True, approve_send=False)
    entry["result"] = result
    entry["rolled_back"] = True
    return _summarise(entry["case"], result, rolled_back=True)


@app.get("/api/audit")
def audit() -> list[dict]:
    return _AGENT.audit_log()


def _engagement_or_404(engagement_id: str):
    try:
        return _BOOK.get(engagement_id)
    except EngagementError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/engagements")
def list_engagements() -> list[dict]:
    """The engagement book: every synthetic engagement with its PoV
    gate outcome, milestones, and billing events."""
    return [engagement.view() for engagement in _BOOK.engagements.values()]


@app.get("/api/engagements/{engagement_id}")
def get_engagement(engagement_id: str) -> dict:
    return _engagement_or_404(engagement_id).view()


@app.post("/api/engagements/intake", status_code=201)
def scope_engagement(payload: ScopeIntake) -> dict:
    """Scope a new engagement. The intake model validates first —
    no success criteria, no account partner, no probes or no
    milestones means FastAPI answers 422 before the book is touched."""
    try:
        engagement = _BOOK.add(payload)
    except EngagementError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return engagement.view()


@app.post("/api/engagements/{engagement_id}/advance")
def advance_engagement(engagement_id: str) -> dict:
    """Advance one stage: from scoping this runs the proof-of-value
    gate (PASS advances, HELD stays); from delivery it completes the
    engagement only when every milestone is completed."""
    _engagement_or_404(engagement_id)
    result = _BOOK.advance(engagement_id)
    return {
        "engagement_id": result.engagement_id,
        "decision": result.decision,
        "stage": result.stage,
        "pov": result.pov.view() if result.pov is not None else None,
    }


@app.post("/api/engagements/{engagement_id}/milestones/{milestone_id}/complete")
def complete_milestone(engagement_id: str, milestone_id: str) -> dict:
    _engagement_or_404(engagement_id)
    try:
        _BOOK.complete_milestone(engagement_id, milestone_id)
    except EngagementError as exc:
        status = 404 if str(exc).startswith("unknown milestone") else 409
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    return _BOOK.get(engagement_id).view()


@app.post("/api/engagements/{engagement_id}/billing")
def record_billing(engagement_id: str, payload: BillingRequest) -> dict:
    """Record a billing event, idempotently. The ledger refuses —
    409 — when the milestone is not completed, the amount differs
    from the milestone commitment, or the idempotency key was already
    used with different terms. A retry with the same key and terms
    returns the original event with ``duplicate: true``."""
    _engagement_or_404(engagement_id)
    try:
        event, duplicate = _BOOK.record_billing(
            engagement_id, payload.milestone_id, payload.amount, payload.idempotency_key
        )
    except BillingError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except EngagementError as exc:
        status = 404 if str(exc).startswith("unknown milestone") else 409
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    return {"event": event.view(), "duplicate": duplicate}


@app.get("/api/allam")
def allam_cell() -> dict:
    """The ALLaM model cell report, read from the committed eval
    artifacts. ``status: not_run`` until the cell has been executed
    against the served model (see eval_allam/)."""
    report_path = ROOT / "eval_allam" / "report.json"
    if not report_path.exists():
        return {"status": "not_run", "model": "humain-ai/ALLaM-7B-Instruct-preview"}
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["status"] = "complete"
    return report


def _eval_report(dirname: str) -> dict:
    """A frozen eval report read from its committed artifacts."""
    report_path = ROOT / dirname / "report.json"
    if not report_path.exists():
        return {"status": "not_run"}
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["status"] = "complete"
    return report


@app.get("/api/rl-tasks")
def rl_tasks() -> dict:
    """The synthetic RL-task pipeline: frozen eval report plus one
    sample task per family (seed 7, difficulty 2), each with the
    grade of its own reference trajectory."""
    samples = []
    for family in FAMILIES:
        task = generate_task(family, seed=7, difficulty=2)
        reference_grade = grade(task, task["reference_trajectory"])
        samples.append(
            {
                "task_id": task["task_id"],
                "family": family,
                "seed": task["seed"],
                "difficulty": task["difficulty"],
                "prompt": task["prompt"],
                "initial_state": task["initial_state"],
                "goal_state": task["goal_state"],
                "reference_steps": len(task["reference_trajectory"]),
                "reference_reward": reference_grade.reward,
                "task_hash": task_hash(task),
            }
        )
    return {"report": _eval_report("eval_rl_tasks"), "samples": samples}


@app.post("/api/rl-tasks/grade")
def grade_trajectory(payload: GradeRequest) -> dict:
    """Generate the named task and grade the submitted trajectory."""
    try:
        task = generate_task(payload.family, payload.seed, payload.difficulty)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    result = grade(task, payload.trajectory)
    return {"task_id": task["task_id"], "task_hash": task_hash(task), "grade": result.view()}


_SANDBOX = Sandbox()

SANDBOX_ENFORCEMENTS = [
    "wall-clock timeout: the process group is killed (TIMEOUT)",
    "CPU-seconds limit via RLIMIT_CPU (CPU_LIMIT)",
    "memory cap via RLIMIT_AS (MEMORY_LIMIT)",
    "file-size cap via RLIMIT_FSIZE (FILE_LIMIT)",
    "escape guards: subprocess, network connect/bind, os.system/exec/spawn "
    "and ctypes loading blocked (ESCAPE_BLOCKED)",
    "clean runs pass through unaffected, stdout captured verbatim (OK)",
]


@app.get("/api/sandbox")
def sandbox_info() -> dict:
    """The sandbox execution service: frozen eval report, default
    limits, and what is enforced. Local subprocess isolation only —
    not a production isolation boundary (see sandbox.py)."""
    return {
        "report": _eval_report("eval_sandbox"),
        "default_limits": DEFAULT_LIMITS,
        "enforcements": SANDBOX_ENFORCEMENTS,
    }


@app.post("/api/sandbox/run")
def sandbox_run(payload: SandboxRunRequest) -> dict:
    """Run one snippet in the sandbox and report the classified
    outcome (status, captured output, limits applied)."""
    result = _SANDBOX.run(
        payload.code,
        timeout_s=payload.timeout_s,
        cpu_s=payload.cpu_s,
        memory_mb=payload.memory_mb,
        file_mb=payload.file_mb,
    )
    return result.view()


@app.get("/api/proto-sprint")
def proto_sprint() -> dict:
    """The Proto Sprint layer: the seeded Meridian sprint's full
    record (brief and written success bar, artefact sequence with
    the day-one eval-spec lock, frozen eval results, gate verdict,
    the scoped engagement's platform PoV outcome, and the
    plain-language proof-of-value report), plus the frozen
    sprint-suite report from ``eval_proto_sprint/report.json``."""
    return {"sprint": seeded_sprint().view(), "suite_report": _eval_report("eval_proto_sprint")}


@app.get("/api/ats-execution")
def ats_execution() -> dict:
    """The ATS Execution layer: the four synthetic portal fixtures
    (form schemas with submit semantics), the seeded worker-pool run
    report (per-job state, gate decisions, receipts, histories), and
    the frozen ATS-execution suite report from
    ``eval_ats_execution/report.json``. Submissions are records in a
    local synthetic inbox; no real ATS is contacted."""
    return {
        "portals": [
            {
                "portal_id": portal.portal_id,
                "name": portal.name,
                "submit_semantics": portal.submit_semantics,
                "fields": [portal_field.model_dump() for portal_field in portal.fields],
            }
            for portal in ATS_PORTALS.values()
        ],
        "run": ats_seeded_run(),
        "suite_report": _eval_report("eval_ats_execution"),
    }


@app.get("/api/field-deployment")
def field_deployment() -> dict:
    """The Field Deployment layer: the seeded synthetic workspace
    for a fictional energy operator - two sites with their own
    safety thresholds, the assets, the historian-vs-CMMS
    reconciliations, the work-order ledger, the artefact intakes,
    the planner runs through the gate, the draft learnings and the
    log - plus the frozen field-deployment suite report from
    ``eval_field_deployment/report.json``. All data is synthetic;
    no real site, historian or CMMS exists anywhere in this
    layer."""
    return {
        "workspace": field_seed_workspace().view(),
        "suite_report": _eval_report("eval_field_deployment"),
    }


@app.get("/api/referral-intake")
def referral_intake() -> dict:
    """The Referral Intake Pack: the seeded synthetic workspace —
    both customers with their configs, stages and acceptance
    outcomes, the processed documents (screened extraction views,
    routing decisions and reasons), the review queue, the health
    rollups, the flywheel candidates and the processing log — plus
    the frozen referral-intake suite report from
    ``eval_referral_intake/report.json``. All data is synthetic; no
    real referral or patient record exists anywhere in this layer."""
    return {
        "pack": referral_seed_workspace().view(),
        "suite_report": _eval_report("eval_referral_intake"),
    }


@app.get("/api/deployments")
def deployments() -> dict:
    """The deployment accelerator: the seeded fictional accounts, each
    with its deployment manifest (status, time to live, reuse share,
    row verification), its security-review pack (configured controls
    and explicit gaps), its pilot success-criteria verdict, and its
    generated handover runbook — plus the frozen deployment suite
    report from ``eval_deployment/report.json``. All accounts, systems
    and durations are synthetic; step durations are fixed by the
    connector template definitions."""
    return {
        "deployments": deployment_seeded_view(),
        "suite_report": _eval_report("eval_deployment"),
    }


@app.get("/api/order-to-care")
def order_to_care() -> dict:
    """The Order-to-Care Deployment Pack: the seeded synthetic orders
    through message-shaped intake (HL7-shaped and FHIR-shaped), the
    per-payer rules verdicts, the fan-out receipts, and one
    stalled-rollout diagnosis — plus the frozen order-to-care suite
    report from ``eval_order_to_care/report.json``. All orders,
    payers and systems are synthetic; handling a message shape here
    is not an EHR integration or HIPAA evidence."""
    return {
        "pack": order_to_care_seeded_view(),
        "suite_report": _eval_report("eval_order_to_care"),
    }


@app.get("/api/prompt-workbench")
def prompt_workbench() -> dict:
    """The Prompt Workbench: both fictional clients with their
    prompt registries (versioned variants and specs), every
    variant's frozen-eval scores per category, the comparison,
    the promotion attempts through the gate, the live version per
    client, and the worked example (each client's documents
    extracted under its live variant, fields with verbatim source
    citations) — plus the frozen prompt-workbench suite report
    from ``eval_prompt_workbench/report.json``. All clients,
    documents and values are synthetic; the extractor is a
    deterministic stand-in for a prompt run, not an LLM."""
    return {
        "workbench": prompt_workbench_seeded_view(),
        "suite_report": _eval_report("eval_prompt_workbench"),
    }


@app.get("/api/revenue-field")
def revenue_field() -> dict:
    """The Revenue Field Pack: the seeded synthetic customer's gate
    decisions (allow / hold / block), enrichment outcomes (enriched or
    abstained), and one eval-gated tuning proposal — plus the frozen
    revenue-field suite report from ``eval_revenue_field/report.json``.
    All customers, contacts and systems are synthetic; no real CRM is
    connected and no email is sent."""
    return {
        "pack": revenue_field_seeded_view(),
        "suite_report": _eval_report("eval_revenue_field"),
    }


if DIST.is_dir():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="dashboard")
