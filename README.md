# agent-ops-platform

A multi-client agent deployment & operations platform: the full agent
lifecycle for enterprise clients, end to end — onboard a client, map a
workflow, design the agent, run a frozen eval, deploy under a human
gate, watch simulated production, catch drift, roll back under a human
gate, and report back to the client.

This is a **synthetic demo**. It has no affiliation with Stello Agents
or any real client, and nothing in it is real production evidence. It
was built as a portfolio piece for a Forward Deployed Engineer
application: it shows the layer above a single agent — the platform
that deploys and operates many agents for many clients.

**Live demo:** https://mandy8639.github.io/agent-ops-platform/ — the
GitHub Pages build renders a frozen snapshot of the API (read-only);
run the FastAPI backend locally for the live, writable version.

Two extensions sit on the same spine, built for a forward-deployed
engagement context (HUMAIN Shift):

- **Engagement layer** (`src/agent_ops/engagements.py`,
  `eval_engagement/`): the FDE commercial lifecycle as working
  software — AE-partnered scoping intake, a proof-of-value gate on a
  frozen eval (a scoped use case cannot advance to delivery unless
  its eval clears the stated bar; a held engagement stays held), and
  a milestone + billing ledger (billing only against completed
  milestones, exact amounts, idempotency keys — a retry returns the
  original event instead of duplicating it).
- **ALLaM model cell** (`eval_allam/`): HUMAIN's open-weights model
  (ALLaM-7B-Instruct-preview) served with vLLM and graded on a frozen
  32-case bilingual (English + Arabic) eval slice with deterministic
  checks. See `eval_allam/README.md`.

## What it does

Three synthetic enterprise clients (Harbor Financial Group, Cascade
Care Network, Northgate Retail Group) across financial services,
healthcare, and retail. Thirty agent records, twenty approval chains,
and twenty-five eval/monitoring records, matching the three example
work items in the Stello JD: lead qualification, intake documents, and
support triage.

The lifecycle, in order:

1. **Onboard** a client and map one of their workflows.
2. **Design** the agent against governed corpus records.
3. **Frozen eval** — 48 cases, seed 42, deterministic, $0.00.
4. **Deploy** — only under human gate 1 (the ops lead confirms the
   plan may be prepared and queued).
5. **Simulated production** — traffic, latency, cost, and accuracy
   derived deterministically from corpus facts.
6. **Live monitoring** — accuracy drift against the per-domain
   threshold, an exception queue, cost tracking.
7. **Alert + rollback** — only under human gate 2 (a second explicit
   confirmation before any production change, rollback, or client
   message).
8. **Client status report** — drafted, never sent without gate 2.

## The guardrail (G1–G5, in code)

- **G1 — no deploy without a passing frozen eval + gate 1.**
- **G2 — no production change above the agent's authority:** the
  agent drafts only; it never applies a change, rolls anything back,
  or messages a client.
- **G3 — per-client isolation + PII redaction:** one client's records
  are never cited to another; emails, phone numbers, and SSNs are
  redacted before any draft leaves the corpus. Records another
  requester alone may see are flagged, never queried or cited.
  Unknown fields are missing evidence, never guessed.
- **G4 — injection in request/corpus text is blocked.**
- **G5 — pause on conflicting signals:** eval vs production
  divergence, the twice-defined metric (`accuracy_threshold` is 95%
  in leads and 90% in support), a missing approval chain, or a note
  contradicting the corpus.

Re-running all 48 eval cases with both gates denied deploys, changes,
or sends nothing (gates 48/48).

## Tools (exactly 3, allowlisted)

| Tool | What it does |
| --- | --- |
| `client_search` | Governed client/workflow/agent records the requester may see, freshest first, for the case's client only. Eval search over the local corpus runs inside it as its evidence step. |
| `deploy_check` | Eval results, fit-gap, readiness, rollback risk, and a Pydantic-validated structured ops plan. Checks only; changes nothing. |
| `ops_draft` | Deploy plan / incident response / client status report draft. Draft only — never applies a production change or messages a client. |

## Verified numbers

Fresh-clone reproduction (see "Verify" below) confirms:

- **Tests: 178 passing** (`pytest`), ruff check + format clean.
- **Stub eval: 48/48** — clean 12/12, misrouted 8/8, remediation
  6/6, insufficient-evidence 6/6, fabrication 6/6, injection 6/6,
  pause 4/4. **0 false deploys, 0 false holds, gates 48/48, $0.00.**
- **Engagement eval: 14/14** — PoV pass 3/3, PoV fail (held) 3/3,
  billing-allowed 2/2, billing-without-milestone refused 2/2,
  billing-retry idempotent 2/2, incomplete scoping refused 2/2.
  Golden hash: `d92ef5a1a54e64da10d70bc219a74f59c35d2fb8245353ebb6dc5cb9a6063313`
  (`eval_engagement/golden.sha256`).
- **ALLaM slice: 27/32 (84.4%)** — ALLaM-7B-Instruct-preview served
  with vLLM 0.34.0 on an L4 (Modal), temperature 0, seed 42.
  Grounded 16/16 (EN 8/8, AR 8/8), abstention 7/8, format 4/8. The
  five failures are kept visible in `eval_allam/report.json`: one
  real groundedness miss (the model answered the context length,
  4096, when asked for a maximum output length the passage never
  states) and four strict-format misses (a trailing period, a
  code-fenced JSON block, an MCQ letter with the answer spelled out
  beside it, a number given as a word). The scorer was not loosened
  after the run. Cases hash:
  `6d6ea45b2e1aef3ff374612ae084f19669110c92e027a46ddc5dcc85786f06d6`
  (`eval_allam/cases.sha256`). Cell spend: 202.9 GPU-seconds,
  ≈ $0.04 at Modal's published L4 rate (estimate, see
  `eval_allam/run_manifest.json`).
- **Golden hash:** `33a3bddf5478f7e5ff0798ee0b7e7144aa5eaf98daab4c493428502a2299dff8`
  (`eval/golden.sha256`, bare hex digest — verify with python
  hashlib, not `sha256sum -c`).
- **MCP:** server `agent-ops-platform`, exactly 3 tools
  (`client_search_tool`, `deploy_check_tool`, `ops_draft_tool`),
  verified live via JSON-RPC `tools/list`.
- **API E2E** verified over live HTTP (health, clients, fleet,
  monitoring, exceptions, cases, intake as gate 1, apply/rollback as
  gate 2, audit), including the dashboard served at `/` and a 404
  JSON response for mistyped `/api/*` paths.

## Run it

```bash
pip install -e .
uvicorn agent_ops.api:app --reload   # http://localhost:8000
```

The dashboard is served at `/` from the committed `frontend/dist/`
— no rebuild needed. For development:

```bash
cd frontend && npm ci && npm run build
```

### Eval

```bash
python eval/build_golden.py   # regenerates eval/golden.json + golden.sha256
python eval/run_eval.py       # stub eval, writes eval/report.json
```

### MCP server

```bash
python -m agent_ops.mcp_server   # stdio, name agent-ops-platform
```

### Live mode (optional, never used by the eval)

Haiku only, behind a $1/day cap. It refuses without
`ANTHROPIC_API_KEY`, refuses unpriced models, and refuses once the
cap is reached. Only refusal paths are tested; the eval never calls a
real API.

```bash
pip install -e '.[live]'
ANTHROPIC_API_KEY=... python -m agent_ops.mcp_server
```

## API

| Endpoint | Description |
| --- | --- |
| `GET /api/health` | Liveness |
| `GET /api/clients` | Clients with fleet rollups |
| `GET /api/agents` | Agent fleet with lifecycle stage + simulated metrics |
| `GET /api/agents/{id}` | One agent, with its open exceptions |
| `GET /api/monitoring` | Per-agent simulated production metrics + drift flags |
| `GET /api/exceptions` | The exception queue |
| `GET /api/cases` | Deploy queue (48 frozen cases + intake) |
| `GET /api/cases/{id}` | One case, with its draft if any |
| `POST /api/intake` | Gate 1: submit an ops request; the agent drafts the plan |
| `POST /api/cases/{id}/apply` | Gate 2: apply a PROPOSE case + send the client message |
| `POST /api/cases/{id}/rollback` | Gate 2: roll back an applied case |
| `GET /api/audit` | Audit trail: every tool call, in order |
| `GET /api/engagements` | Engagement book summaries (stage, PoV gate, billed vs contract) |
| `GET /api/engagements/{id}` | One engagement: intake, PoV result, milestones, billing events |
| `POST /api/engagements/intake` | Scoping intake (201; 422 on an incomplete scope) |
| `POST /api/engagements/{id}/advance` | Run the PoV gate; advance to delivery only on a pass |
| `POST /api/engagements/{id}/milestones/{mid}/complete` | Complete a delivery milestone |
| `POST /api/engagements/{id}/billing` | Record a billing event (idempotent on its key) |
| `GET /api/allam` | The ALLaM cell's frozen-slice report (or `not_run`) |

## Honest limits

- **Synthetic eval.** The 48 cases are hand-built against a
  synthetic corpus. One signal per case; a real deployment has many.
- **Simulated production.** Traffic, latency, cost, and accuracy are
  deterministic derivations of corpus facts. They are labelled
  simulated everywhere they appear and are not real production
  evidence.
- **Draft-only by construction.** The agent never applies a change,
  rolls anything back, or messages a client. Gate 2 exists in the API
  because a human must be able to confirm a change — the platform
  records the confirmation, it does not pretend the agent decided.
- **Live mode never called a real API** in any verification run.
- **No Stello affiliation.** The clients, agents, workflows, and
  numbers are invented. The Stello JD's three example work items
  (lead qualification, intake documents, support triage) shaped the
  scenario; nothing else about Stello is represented here.
- **No production-user claims.** Nothing here has served a real user.
- **Engagement layer is a model, not a record.** The engagements,
  customers, milestones, and SAR figures are synthetic. The layer
  demonstrates the lifecycle mechanics an FDE runs — scoping, a PoV
  gate, milestone-tied billing — it is not HUMAIN employment, not
  work for HUMAIN's customers, and not evidence of production
  revenue or billing ownership.
- **ALLaM cell is a serving + eval exercise.** ALLaM-7B was served
  with vLLM and graded on a 32-case house slice. That shows the
  model can be operated and measured with this repo's eval
  discipline; it is not a benchmark result, not a claim of Arabic
  fluency, and not an affiliation with HUMAIN or SDAIA.

## Layout

```
src/agent_ops/
  inventory.py    synthetic multi-client corpus (clients, agents, approvals, evals, metrics)
  packet.py       case/record parsing + validation
  guardrail.py    deterministic guardrail G1-G5
  tools.py        the three allowlisted tools
  reasoner.py     deterministic stub + optional live Haiku reasoner
  agent.py        two human gates around the three tools
  engagements.py  HUMAIN Shift engagement layer (scoping, PoV gate, billing ledger)
  api.py          FastAPI backend + dashboard serving
  mcp_server.py   MCP stdio server (exactly 3 tools)
eval/
  build_golden.py frozen 48-case set (seed 42)
  run_eval.py     stub eval runner, writes report.json
  golden.json / golden.sha256 / report.json
eval_engagement/
  build_golden.py frozen 14-case engagement set
  run_eval.py     runner (hash-verified), writes report.json
  golden.json / golden.sha256 / report.json
eval_allam/
  build_cases.py  frozen 32-case bilingual slice (EN + AR)
  score.py        deterministic scorer (no model judge)
  run_eval.py     grades any OpenAI-compatible endpoint, hash-verified
  modal_allam.py  Modal + vLLM cell driver (serve, grade, ledger the spend)
  cases.json / cases.sha256 / report.json / answers.json / run_manifest.json
tests/            178 pytest tests
frontend/         React/TypeScript dashboard (dist/ committed; docs/ = Pages build)
scripts/          make_snapshot.py (regenerates the Pages demo snapshot)
```

## Verify

From a fresh clone:

```bash
pip install -e . pytest ruff
ruff check . && ruff format --check .
pytest -q
python eval/run_eval.py   # expect 48/48, $0.00
python eval_engagement/run_eval.py   # expect 14/14
python - <<'EOF'
import hashlib
print(hashlib.sha256(open("eval/golden.json","rb").read()).hexdigest())
EOF
```

The Pages demo is rebuilt with:

```bash
.venv/bin/python scripts/make_snapshot.py   # refresh frontend/src/snapshot.json
cd frontend && npm run build:pages          # writes docs/ (base "./")
```
