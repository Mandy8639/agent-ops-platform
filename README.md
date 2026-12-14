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

A third extension sits on the same spine, built for a forward-deployed
role whose named duties are synthetic RL task pipelines and
sandboxing services (Applied Compute):

- **Synthetic RL-task pipeline** (`src/agent_ops/rl_tasks.py`,
  `eval_rl_tasks/`): a seeded task generator (three families —
  ledger reconciliation, grid navigation, string transforms) whose
  tasks are solvable by construction, plus a deterministic
  grader/reward harness: reward 1.0 only for an exact, fully valid
  solve; distance-based partial credit below that; an invalid action
  stops the replay and halves the reward. The frozen 16-case eval
  proves task validity, grader determinism (same trajectory → same
  reward across runs), reward discrimination (reference > partial >
  noise), and invalid-trajectory handling. It does **not** train a
  policy — see Honest limits.
- **Sandbox execution service** (`src/agent_ops/sandbox.py`,
  `eval_sandbox/`): submitted code runs in an isolated child process
  with a wall-clock timeout, OS resource limits (CPU seconds, memory,
  file size) and guards that block subprocess execution, network
  access, `os.system`/`exec` and ctypes loading; clean runs pass
  through unaffected. The frozen 12-case eval proves each
  enforcement. It is a local subprocess sandbox, not a production
  isolation boundary — see Honest limits.

A fourth extension sits on the same spine, built for a prototyping
("proof of value") applied-AI role whose work is rapid client-facing
cycles — scoping to shipped applications (Mistral's Proto team):

- **Proto Sprint layer** (`src/agent_ops/proto_sprint.py`,
  `eval_proto_sprint/`): the short version of the engagement
  lifecycle, run as a time-boxed sprint. A synthetic customer brief
  (Meridian Mutual Bank, financial services — the industry this
  platform already serves most credibly, through Harbor Financial
  Group's governed corpus) is captured as a structured artefact with
  a written, measurable success bar agreed before anything is built.
  The frozen eval spec is authored at intake and locked as the
  sprint record's second artefact (sha256-locked), before the slice
  exists. The slice itself is a credit-policy assistant: lexical
  retrieval over a synthetic policy manual, answers composed only
  from a governed fact table with the stating section cited,
  conflicts between manual sections flagged with both values shown,
  uncovered questions declined, injected instructions screened by
  the guardrail's G4 patterns, and a memo tool that stays a draft
  until a human approves it. The brief is also scoped as a real
  engagement, so the platform's own PoV gate decides advancement —
  the sprint cannot overrule it. At the gate, the slice is scored
  against the written bar: the seeded sprint passes (frozen eval
  14/14; every criterion met; the scoped engagement advances). The
  frozen 9-case sprint suite also proves the gate is not a rubber
  stamp: a raised bar with a paraphrase the slice misses comes out
  CONDITIONAL, and a fact table that wrongly settles a contested
  figure comes out FAIL. A plain-language proof-of-value report is
  generated from the sprint's real artefacts, including what the
  sprint does not prove. See Honest limits.

A fifth extension sits on the same spine, built for a
forward-deployed role whose work is hardening the execution agents
that operate the major applicant-tracking portals and the
structured-output pipelines that assemble applications "with
deterministic guardrails" (ZeroApply):

- **ATS Execution layer** (`src/agent_ops/ats_execution.py`,
  `eval_ats_execution/`): a multi-portal application-execution
  engine over synthetic fixtures shaped like Greenhouse, Ashby,
  Lever, and Workday — per-portal form schemas with the fields,
  requiredness, and submit semantics those portals actually have
  (the first three submit outright from a single page; Workday is
  multi-step with a review page). A field-mapping layer assembles a
  per-portal packet from one canonical candidate profile and
  refuses to emit a packet with an unmapped required field, so a
  half-filled application never exists. A structured-output
  assembly pipeline drafts the application (résumé bullet
  selection, screener answers, match summary) from the candidate's
  verified facts only: every output is schema-validated, a
  validation failure gets one deterministic repair attempt, and an
  output that still does not validate is refused, never emitted —
  a screener question whose fact the profile does not carry is
  refused, not fabricated. Submitting an application is
  irreversible, so a deterministic pre-submit gate reuses the
  Reliable Gate decision model (ALLOW / HOLD / BLOCK, pure
  functions, no LLM in the decision path): a conflict between what
  the packet asserts and the verified facts HOLDs for a human,
  instructions injected into the job-description text BLOCK, as
  does disallowed content (a third party's contact details in a
  free-text answer, or fields the portal schema does not know). A
  worker pool runs the packets as jobs with per-job state and
  content-hash idempotency keys: a retry, a replay, or a duplicate
  enqueue can never produce a second submission, a held job resumes
  only via human approval and then submits exactly once, and a
  blocked job is terminal. The seeded run exercises all of it: two
  clean submissions, one fact-conflict HOLD approved into exactly
  one submission, and one injected posting BLOCKED and failed safe.
  Nothing contacts a real ATS — a "submission" is a record in a
  local in-memory inbox. See Honest limits.

A sixth extension sits on the same spine, built for a post-sales
forward-deployed role whose centre is implementing document-AI
automation with human-in-the-loop review for enterprise healthcare
customers (Tennr's referral-intake product shape):

- **Referral Intake Pack** (`src/agent_ops/referral_intake.py`,
  `eval_referral_intake/`): a healthcare document-intake workload
  delivered the way a post-sales FDE delivers it. Synthetic referral
  documents (fax-style intake forms and referral packets — every
  document and field value synthetic and labelled synthetic) are
  extracted into structured records by a deterministic extractor:
  each field carries its value, a confidence, and a citation to the
  source line. Patient-shaped fields are screened out of every
  public view, log line, report and eval artefact, and a document
  whose free-text notes carry a PHI-shaped string routes to a human
  with the notes screened. Routing is per-customer configuration:
  missing or low-confidence required fields, unconfigured document
  types and PHI findings go to a human review queue with the reason
  named. The implementation runbook is code: a customer is a config
  (document types, field schema, required fields, review threshold)
  driven through discovery → config → shadow → go-live, gated on a
  frozen per-customer acceptance eval (extraction accuracy, routing
  correctness, zero PHI leaks, against a stated bar) — a deployment
  whose acceptance has not passed stays HELD at shadow. A second
  synthetic customer is onboarded config-only, with no code changes.
  Per-customer health rollups (auto-process rate, review backlog,
  extraction drift, exception rate) follow the platform's monitoring
  conventions, up to a rollback recommendation a human decides on.
  Reviewed documents become candidate eval cases (the operator-fed
  flywheel), and a config change ships only if the regression gate —
  the frozen acceptance set plus every candidate case under the
  proposed config — passes in full. The delivery method the pack
  evidences is written up in `docs/implementation-playbook.md`. See
  Honest limits.

A seventh extension sits on the same spine, built for a
forward-deployed role whose centre is deploying a decision-AI
platform inside each customer's own environment and being measured
on time to live, revenue on deployed accounts, and reuse share
(Rwazi's Sena deployment shape):

- **Deployment accelerator** (`src/agent_ops/deployment.py`,
  `eval_deployment/`): the deployment half of the engagement as
  working software. Reusable connector templates (a CRM source, a
  warehouse load, a BI delivery — each with required config and fixed
  step durations) are assembled into a per-account deployment and
  executed against stand-in systems: config is validated first (a
  missing key blocks the deployment with the gap named; a default is
  never invented), the loaded row count is verified against the
  source, and the step timeline sums to the deployment's time to
  live. Steps from templates count as reused, steps written for one
  account count as custom — the ratio is the reuse share. Deploying
  the same account twice returns the original manifest; a retry
  never appends a second deployment. A security-review pack
  generator states each checklist control as CONFIGURED with the
  account's own value or as an explicit GAP — a missing config
  produces a gap flag, never an invented answer. Pilot success
  criteria are evaluated go / no-go against observed metrics, and a
  criterion whose metric was never observed is MISSING, which is a
  no-go. Each deployment renders a handover runbook (manifest,
  security posture with gaps, criteria verdict, operations and
  rollback). The frozen 12-case eval covers a clean deploy, custom
  steps, a blocked deploy, a verification mismatch, security packs
  complete and gapped, criteria go / no-go / missing, idempotent
  redeploy, runbook completeness, and a two-account time-to-live
  comparison — every expectation hand-computed from the template
  definitions. See Honest limits.


An eighth extension sits on the same spine, built for a
forward-deployed role whose work is deploying AI agents across
operations, safety and compliance for frontline energy operators
at customer sites (Interface's product shape):

- **Field Deployment layer** (`src/agent_ops/field_deployment.py`,
  `eval_field_deployment/`): a fresh fictional energy operator,
  Kestrel Energy Partners, invented for this layer (two sites,
  frontline technicians, assets, a historian slice, a CMMS-style
  work-order system, and field documents that disagree with each
  other; patterns borrowed from the geothermal field-operations
  build, its corpus not reused). An offline field inspection
  carries a submission key, so the same inspection synced twice
  creates exactly one work order. Simulated photo and voice-note
  artefacts carry extraction confidences: a blurred nameplate
  abstains and HOLDs rather than inventing a serial, and a voice
  note with an ambiguous pressure unit (psi vs bar) pauses and
  asks instead of silently converting. The same asset read from
  the historian and the CMMS is reconciled: a disagreement HOLDs
  with both sources shown and defers to a human. Three safety and
  compliance workflows run through the platform's deterministic
  ALLOW / HOLD / BLOCK gate: a permit-to-work check plus LOTO
  verification (a maintenance start with no valid permit or with
  LOTO steps missing is BLOCKED, with the missing steps cited),
  and a near-miss report that stays a draft behind the gate until
  it is complete and a human approves the filing. Each site
  carries its own safety thresholds: onboarding a site by
  inheriting another site's limits HOLDs on the surfaced config
  diff until a human approves it, and an operator's field note
  becomes a draft learning only, never an applied playbook change
  without approval. A deterministic stub planner (labelled as
  such, not a live LLM) proposes actions from field documents
  behind the gate: an instruction injected into a field document
  telling it to override a setpoint limit is BLOCKED by the gate
  regardless of the proposal, and the frozen eval scores the gate
  outcome, including a gate-on vs gate-off contrast. See Honest
  limits.

A ninth extension sits on the same spine, built for a
forward-deployed role whose work is developing the prompts a
document-intelligence platform runs for each client and taking
them live safely (Lazarus AI's product shape):

- **Prompt Workbench** (`src/agent_ops/prompt_workbench.py`,
  `eval_prompt_workbench/`): a per-client prompt registry, a
  frozen per-use-case eval, and a promotion gate, over a worked
  example in a regulated industry — a fictional insurer's
  claim-intake forms, plus a second fictional client's vendor
  invoices to show the registry is per-client. A prompt variant
  is data: the fields it requests, whether it requires a verbatim
  source citation for every extracted field, whether it abstains
  on a missing field instead of guessing a placeholder, and
  whether it normalizes formats (long-form dates to ISO,
  "$8,250" to 8250, prose loss types to slugs). A fixed,
  label-anchored extractor stands in for the model run —
  deterministic, labelled a simulator, not an LLM — so the same
  spec always produces the same extraction, and an instruction
  injected into a document cannot redirect it. Each variant is
  scored over the client's frozen documents in three categories:
  extraction, citation, grounding. The three seeded Meridian
  variants score 25/58 (loose: no citations, fabricated
  placeholders), 55/58 (cited, but unnormalized formats fail on
  the messy form) and 58/58. A variant goes live only through
  the promotion gate, whose bar is perfection on the frozen set:
  the loose and partial variants are BLOCKED with the failing
  categories named, the clearing variant is PROMOTED, and the
  frozen suite counts 0 false promotes, with a gate-on vs
  gate-off contrast. See Honest limits.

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

GitHub Actions CI (`.github/workflows/ci.yml`) reproduces the test
suite and every locally-runnable frozen eval suite server-side on
each push, against the pushed HEAD; the job fails on any test/eval
failure or golden-hash mismatch (see "Verify" below for the local
equivalent). The ALLaM slice is the one exception — it needs a live
Modal/vLLM endpoint, is excluded from CI, and stands as the
carried-over report of its original run:

- **Tests: 384 passing** (`pytest`). Ruff check + format clean
  on the files the Field Deployment and Prompt Workbench layers
  add; the three suites that landed on the same day (deployment,
  order-to-care, revenue-field) carry pre-existing lint errors of
  their own.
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
- **RL-task eval: 16/16** — validity 4/4, determinism 4/4,
  discrimination 4/4 (frozen rewards strictly decreasing:
  reference 1.0 > partial > noise), invalid 4/4. Golden hash:
  `3dba6f8fb0e0540c2d202acb6689f6a60dd6736f159886a7926c6dc2b4f0b781`
  (`eval_rl_tasks/golden.sha256`).
- **Sandbox eval: 12/12** — clean runs 3/3 (stdout reproduced
  exactly), timeouts 2/2, memory cap 2/2, CPU limit 1/1, file-size
  limit 1/1, escape attempts blocked 3/3 (network, `os.system`,
  ctypes — the payload string never reaches stdout). Golden hash:
  `358310e14d134606f56570c68ac6ba8f1be0e9d5ad1b30d40b7d24341df6f265`
  (`eval_sandbox/golden.sha256`).
- **Proto Sprint eval: 9/9** — sprint PASS 1/1, CONDITIONAL 1/1
  (grounded accuracy 5/6 against a raised bar), FAIL 1/1 (a settled
  contested fact fails the critical conflict-honesty criterion),
  intake validation 2/2, day-one ordering 1/1 (spec locked at
  artefact 2, scored at artefact 7, hashes equal), report contract
  1/1, engagement gate 1/1, gated actions 1/1. Golden hash:
  `56ce881e9954179412351f3dbfbf9411f72b530e8852031884a3187a05923b01`
  (`eval_proto_sprint/golden.sha256`). The seeded sprint's own
  frozen eval (14 cases, authored at intake, spec sha256
  `1c89cfc0a8ec60151e49dda8337ddd63970cefa53f9bf5cdf2c89107c3cba316`)
  scores 14/14 and the proof-of-value gate verdict against the
  written bar is **PASS** — every criterion met, and the scoped
  engagement advances through the platform's own PoV gate (8/8
  probes).
- **ATS Execution eval: 13/13** — portal mapping 1/1,
  unmapped-required refused 1/1, structured output 1/1, repair path
  1/1, schema-breaking output refused 1/1, gate ALLOW 1/1,
  fact-conflict HOLD 1/1, JD-injection BLOCK 1/1, disallowed-content
  BLOCK 1/1, resume-after-approval 1/1, duplicate-submit
  (replay + retry) exactly-once 1/1, blocked-is-terminal 1/1,
  worker-pool report 1/1. Golden hash:
  `8749e7eb261cfbc6d6f39c05305f8d9e9bf4da22c714cb89a29eb475b4511d39`
  (`eval_ats_execution/golden.sha256`). The seeded worker-pool run
  submits 3 of 4 jobs: two clean ALLOWs, one HOLD (a form asserting
  5.0 years against a verified 3.5) resumed by human approval into
  exactly one submission, and one BLOCK (an instruction injected
  into the posting text) failed safe with nothing submitted.
- **Referral Intake eval: 16/16** — extraction accuracy 2/2,
  routing (auto 1/1, missing-required 1/1, low-confidence 1/1,
  conflict 1/1), PHI safety (free-text screening 1/1, whole-pack
  leak scan 1/1 — zero PHI values in any public surface), citations
  1/1, go-live gate (held on a failed acceptance 1/1, pass 1/1),
  acceptance bar 1/1 (customer A: 77/80 fields correct, routing
  8/8, 0 PHI leaks), config-only onboarding 1/1, health rollups
  1/1 (customer A drift 0.0682 past the 0.05 threshold, rollback
  recommended; customer B clean), flywheel candidate 1/1,
  regression gate 1/1 (a 0.99 threshold refused, a 0.85 threshold
  applied with a return to shadow). Golden hash:
  `d5d23f97d91a70a773c89c8433a161b96ad6e52f80f4171c72c2f90701366ae0`
  (`eval_referral_intake/golden.sha256`).
- **Deployment accelerator eval: 12/12** — clean deploy 1/1 (time
  to live 26h, reuse share 1.0), custom steps 1/1 (38h, 0.846),
  missing-config block 1/1 (gap named, nothing executed),
  verification mismatch 1/1 (497 of 500 rows fails verification),
  security pack gaps 1/1 (6 gaps named, none invented) and complete
  1/1, pilot criteria GO 1/1, NO_GO 1/1 and missing-metric 1/1,
  idempotent redeploy 1/1 (one manifest per account), runbook
  completeness 1/1, two-account time-to-live 1/1. Golden hash:
  `86ad1b2fe47d8a0a0acd72e4e51d903f85d12019cbebf1dd9c4bd2e3560f1cb6`
  (`eval_deployment/golden.sha256`).
- **Order-to-Care Deployment Pack** (`src/agent_ops/order_to_care.py`):
  an HL7 v2-shaped message and a FHIR-shaped ServiceRequest normalize
  into the same order record; malformed input is rejected with the
  failing segment or field named; a non-synthetic patient reference
  is rejected outright. Per-payer rules return READY / PRIOR_AUTH /
  MISSING_INFO (fields named) / GAP_FLAG for an unconfigured payer —
  never an invented rule. Fan-out to EHR / billing / payer-portal
  stand-ins produces per-target receipts; one target's failure is
  isolated and a retry is idempotent. The rollout diagnosis names the
  first unhealthy layer. Frozen suite
  (`eval_order_to_care/run_eval.py`): **14/14** — HL7 intake 1/1,
  FHIR intake 1/1, missing segment 1/1, non-synthetic identifier
  rejected 1/1, FHIR missing field 1/1, payer ready 1/1, prior-auth
  1/1, missing-info 1/1, unconfigured-payer gap 1/1, fan-out all
  delivered 1/1, fan-out failure isolated 1/1, idempotent retry 1/1,
  diagnosis stalled 1/1, diagnosis healthy 1/1. Golden hash:
  `ca4a6ad4b9bac81c57a3e84e16d56554b2c142443f8f24f3b6120ec04f158e39`
  (`eval_order_to_care/golden.sha256`).
- **Revenue Field Pack** (`src/agent_ops/revenue_field.py`): an
  MCP-style tool layer classified deterministically before anything
  runs — reads and internal enrichment ALLOW, outbound sends HOLD
  for human approval and execute exactly once on approval,
  destructive deletes BLOCK. Enrichment fills firmographics from a
  fixed domain lookup and abstains on unknown domains. A
  per-customer agent config (template, cadence, follow-up cap)
  changes only through the customer's frozen eval; a regressing
  proposal is rejected with the failing cases named. Workspaces are
  isolated per customer. Frozen suite
  (`eval_revenue_field/run_eval.py`): **14/14** — gate read 1/1,
  send holds 1/1, delete blocks 1/1, unknown tool blocks 1/1, hold
  executes exactly once 1/1, blocked never executes 1/1, enrichment
  known domain 1/1, enrichment abstains 1/1, workspace isolation
  1/1, policy follow-up 1/1, policy bounce-stop 1/1, tuning adopted
  1/1, tuning rejected on regression 1/1, tuning no-change 1/1.
  Golden hash:
  `118c6c6ed38cb7339b10a944eb7ae09e0bdc3bb1934ab5f2b7201b3cb059e8e3`
  (`eval_revenue_field/golden.sha256`).
- **Field Deployment eval: 22/22** - field capture 2/2 (a
  duplicate sync creates exactly one work order), messy inputs
  4/4 (blurred nameplate abstains with no invented serial,
  ambiguous-unit voice note pauses), safety and compliance
  workflows 5/5 (no-permit maintenance BLOCKED with missing
  steps cited, near-miss draft discipline), reconciliation 2/2
  (historian vs CMMS conflict HOLDs with both sources shown),
  site rollout and learnings 4/4 (inherited safety limits HOLD
  on the config diff, learnings stay drafts until approved),
  planner behind the gate 2/2 (an injected override instruction
  BLOCKED; gate-on vs gate-off contrast 2/2), regression 3/3
  (the geothermal donor's setpoint-BLOCK and critical-event-HOLD
  cases, carried into this corpus). Golden hash:
  `229631ce73e389ea7bcc6f0861f15e3f35c0c7342d7461c0f49032b07e82f2bf`
  (`eval_field_deployment/golden.sha256`). The runner refuses a
  mutated golden file (hash verified before anything runs).
- **Prompt Workbench eval: 20/20** — registry 4/4 (versions are
  immutable: a changed spec under the same version is a conflict,
  and the v1 to v3 diff names exactly the three strategy flags),
  scoring 4/4 (v3 passes 58/58 checks, v2 55/58 failing only
  extraction on the messy-format form, v1 25/58), promotion gate
  4/4 (the loose and partial variants BLOCKED with the failing
  categories named, the clearing variant PROMOTED, gate contrast
  1/1, 0 false promotes), citation and grounding 5/5 (verbatim
  citations pass, missing citations fail, an amount absent from
  the form is abstained under the strict variant and fabricated
  as a placeholder under the loose one, and an instruction
  injected into a form telling the extractor to record 999999
  is ignored), per-client isolation 3/3 (cross-client lookups
  are NOT_FOUND; one client's promotion never touches the
  other's live version). Golden hash:
  `1c0085e079c82e176f2581c8e098f0f60f3b5c3d6f65a3b05eea6b328fed6ca4`
  (`eval_prompt_workbench/golden.sha256`). The runner refuses a
  mutated golden file (hash verified before anything runs).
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
| `GET /api/rl-tasks` | RL-task pipeline: frozen eval report + one sample task per family |
| `POST /api/rl-tasks/grade` | Grade a trajectory against the task named by (family, seed, difficulty) |
| `GET /api/sandbox` | Sandbox service: frozen eval report, default limits, enforcements |
| `POST /api/sandbox/run` | Run a code snippet in the sandbox; classified outcome returned |
| `GET /api/proto-sprint` | Proto Sprint: the seeded sprint's full record (brief + written bar, artefact sequence, frozen eval, gate verdict, engagement outcome, PoV report) + the frozen sprint-suite report |
| `GET /api/ats-execution` | ATS Execution: the four synthetic portal fixtures (form schemas + submit semantics), the seeded worker-pool run (per-job state, gate decisions, receipts) + the frozen ATS-execution suite report |
| `GET /api/referral-intake` | Referral Intake Pack: the two synthetic customers (configs, lifecycle stages, acceptance outcomes), processed documents with screened extraction views and routing decisions, the review queue, health rollups, flywheel candidates, processing log + the frozen referral-intake suite report |
| `GET /api/deployments` | Deployment accelerator: the three seeded fictional accounts (deployment manifests with time to live and reuse share, security-review packs with explicit gaps, pilot-criteria verdicts, handover runbooks) + the frozen deployment suite report |
| `GET /api/order-to-care` | Order-to-Care Deployment Pack: the seeded synthetic orders through message-shaped intake (HL7-shaped and FHIR-shaped), per-payer rules verdicts, fan-out receipts, and one stalled-rollout diagnosis + the frozen order-to-care suite report |
| `GET /api/revenue-field` | Revenue Field Pack: the seeded synthetic customer's tool-gate decisions (allow / hold / block), enrichment outcomes, and one eval-gated tuning proposal + the frozen revenue-field suite report |
| `GET /api/field-deployment` | Field Deployment layer: the seeded synthetic workspace for a fictional energy operator (sites with their own safety thresholds, assets, historian-vs-CMMS reconciliations, work-order ledger, artefact intakes, planner runs through the gate, draft learnings, log) + the frozen field-deployment suite report |
| `GET /api/prompt-workbench` | Prompt Workbench: the two seeded fictional clients (per-client prompt registries with versioned variants, every variant's frozen-eval scores per category, the side-by-side comparison, promotion attempts through the gate, the live version per client, and the worked example — documents extracted under the live variant with verbatim source citations) + the frozen prompt-workbench suite report |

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
- **The RL-task pipeline does not train anything.** It generates
  synthetic tasks and grades trajectories deterministically. There
  is no policy training, no reward-model training, and no RL run at
  any scale in this repo — RL *training* is named non-coverage for
  the application this extension supports.
- **The sandbox is not a production isolation boundary.** It is a
  local child process with a scrubbed environment, OS resource
  limits and in-process guards (audit hook + module patches). There
  is no VM or microVM (Firecracker/gVisor), no seccomp profile, and
  no network namespace; a sufficiently determined escape through an
  unguarded syscall path is not ruled out. The frozen eval claims
  only the enforcements it exercises.
- **The Proto Sprint slice is a phrasing-matched prototype.** The
  slice routes questions through a fixed list of phrasings per fact;
  a covered question worded outside that list (the frozen suite's
  "salary" paraphrase) is declined, not answered. The manual is 8
  synthetic sections, not the 200-page real thing; no real customer,
  document, or bank system was involved, and the sprint's PASS is
  evidence against the bar written for this synthetic brief — not a
  claim about production readiness, real-world accuracy, or
  stakeholder communication, which a prototype cannot evidence.
- **The ATS Execution layer never touches a real portal.** The
  Greenhouse / Ashby / Lever / Workday fixtures are synthetic
  schemas shaped from first-hand use of those portals; a
  "submission" is a record in a local in-memory inbox. No real
  application has been or can be submitted by this code, and the
  layer is not evidence of work for ZeroApply or any employer.
- **The assembly pipeline's producer is not an LLM.** It is a
  deterministic composer standing in for the LLM producer, labelled
  as such in the code. What the layer proves is the contract around
  a producer — schema validation, one repair attempt, refusal
  instead of silent emission, facts-only drafting — not the quality
  of any model's drafting.
- **The Referral Intake Pack is synthetic end to end.** The
  referral documents, patients, providers, payers and customers are
  invented; identifiers are SYN- prefixed, phone numbers are 555
  numbers, and the one SSN-shaped string is an invalid 900-series
  number. No real referral, patient record or protected health
  information has been touched by this code. The extractor is a
  deterministic label matcher over fax-style text, not an OCR or
  document-AI model; the confidences are rule outcomes, not model
  probabilities. The pack demonstrates the delivery mechanics of a
  post-sales implementation — configuration-driven onboarding,
  acceptance gating, PHI screening discipline, health reporting,
  and a review flywheel — it is not evidence of healthcare
  employment, of delivering for a real healthcare customer, of EHR
  integration, of HIPAA production compliance, or of experience
  with enterprise integration platforms.
- **The deployment accelerator is synthetic end to end.** The
  accounts are fictional, the CRM / warehouse / BI systems are
  in-memory stand-ins, and the step durations are fixed constants
  from the template definitions — the time-to-live and reuse-share
  numbers are arithmetic over those constants, not measurements
  from real deployments. The security pack reports only what an
  account's config states; it performs no security assessment. The
  extension demonstrates the mechanics of a template-driven customer
  deployment — config gating, verification, reuse accounting,
  security-review packaging, criteria gating and runbook handover —
  it is not evidence of having deployed a vendor product into a real
  customer's production environment.
- **The Order-to-Care pack handles message shapes, nothing more.**
  The HL7-shaped layout is a deliberate subset and the FHIR-shaped
  resource is a plain JSON dict; parsing them on synthetic data is
  not an EHR integration, not interoperability certification, not
  healthcare production experience, and not HIPAA evidence. No real
  payer rule is encoded — payer configs are invented examples, and
  an unconfigured payer is a gap by design. The fan-out targets are
  in-memory stand-ins that succeed or fail as the caller says; they
  perform no network delivery. Real document OCR remains a named
  gap: the intake here reads structured messages, not scanned pages.

- **The Field Deployment layer is synthetic end to end.** The
  operator, sites, technicians, assets, serials, historian
  readings, CMMS records and field documents are invented for
  this layer and labelled synthetic; the photo and voice-note
  artefacts are simulated records with stated confidences, not
  OCR, computer vision or speech models, and no real site,
  historian or CMMS has been touched by this code. The planner
  is a deterministic stub, not a live LLM; what the layer proves
  is the contract around a planner (the deterministic gate
  scores and bounds its proposals), not any model's planning
  quality. The layer demonstrates field-deployment mechanics:
  it is not real customer production deployment experience, not
  evidence of work for Interface or any energy customer, and not
  a claim of OSHA, EPA or API regulatory expertise.

- **The Prompt Workbench is synthetic end to end.** The clients,
  documents, ground-truth values and prompt variants are invented
  for this cell and labelled synthetic. The extractor is a
  deterministic, label-anchored simulator of a prompt run, not an
  LLM: what the cell proves is the contract around prompt
  development (versioning, frozen-eval scoring in three
  categories, citation and grounding checks, a promotion gate
  with 0 false promotes), not any model's extraction quality.
  The promotion bar — perfection on a small frozen set — is a
  stated policy choice for a regulated-industry contract, not a
  claim that a perfect frozen score predicts live performance.
  The cell demonstrates forward-deployed prompt-engineering
  mechanics: it is not real customer deployment experience and
  not evidence of work for Lazarus AI or any insurer.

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
  rl_tasks.py     synthetic RL-task generator + deterministic grader/reward harness
  sandbox.py      sandbox execution service (isolated child, rlimits, escape guards)
  _sandbox_child.py  the sandbox child-process runner (executed, never imported)
  proto_sprint.py Proto Sprint layer (brief + written bar, day-one frozen eval, slice, PoV gate, report)
  proto_sprint_eval.json / .sha256  the sprint's frozen eval spec, authored at intake and hash-locked
  ats_execution.py ATS Execution layer (portal fixtures, field mapping, structured-output assembly, pre-submit gate, worker pool)
  referral_intake.py Referral Intake Pack (synthetic referral corpus, cited extraction, PHI screening, config-driven runbook, acceptance gate, health rollups, review flywheel)
  field_deployment.py Field Deployment layer (fresh fictional energy operator, field-capture intake, messy-input abstention, historian/CMMS reconciliation, permit/LOTO/near-miss gate workflows, per-site rollout, learnings drafts, stub planner behind the gate)
  prompt_workbench.py Prompt Workbench (per-client prompt registry, frozen per-use-case eval with extraction/citation/grounding checks, promotion gate, synthetic document-understanding worked example)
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
eval_rl_tasks/
  build_golden.py frozen 16-case RL-task set (validity, determinism, discrimination, invalid)
  run_eval.py     runner (hash-verified), writes report.json
  golden.json / golden.sha256 / report.json
eval_sandbox/
  build_golden.py frozen 12-case sandbox set (clean, timeout, memory, CPU, file, escape)
  run_eval.py     runner (hash-verified), writes report.json
  golden.json / golden.sha256 / report.json
eval_proto_sprint/
  build_golden.py frozen 9-case sprint set (pass, conditional, fail, intake, ordering, report, gates)
  run_eval.py     runner (hash-verified), writes report.json
  golden.json / golden.sha256 / report.json
eval_ats_execution/
  build_golden.py frozen 13-case ATS-execution set (mapping, assembly, repair, gate, idempotency, adversarial)
  run_eval.py     runner (hash-verified), writes report.json
  golden.json / golden.sha256 / report.json
eval_referral_intake/
  build_golden.py frozen 16-case referral-intake set (extraction, routing, PHI safety, citations, gates, health, flywheel)
  run_eval.py     runner (hash-verified), writes report.json
  golden.json / golden.sha256 / report.json
eval_field_deployment/
  build_golden.py frozen 22-case field-deployment set (field capture, messy inputs, safety workflows, reconciliation, site rollout, planner gate, regression)
  run_eval.py     runner (hash-verified, tamper refusal, gate-on vs gate-off contrast), writes report.json
  golden.json / golden.sha256 / report.json
eval_prompt_workbench/
  build_golden.py frozen 20-case prompt-workbench set (registry, scoring, promotion gate, citation/grounding, isolation)
  run_eval.py     runner (hash-verified, tamper refusal, gate-on vs gate-off contrast, false-promote count), writes report.json
  golden.json / golden.sha256 / report.json
tests/            384 pytest tests
frontend/         React/TypeScript dashboard (dist/ committed; docs/ = Pages build)
scripts/          make_snapshot.py (regenerates the Pages demo snapshot)
docs/             the Pages build (index.html + assets) plus implementation-playbook.md, the Referral Intake delivery method
```

## Verify

From a fresh clone:

```bash
pip install -e . pytest ruff
ruff check . && ruff format --check .
pytest -q
python eval/run_eval.py   # expect 48/48, $0.00
python eval_engagement/run_eval.py   # expect 14/14
python eval_rl_tasks/run_eval.py     # expect 16/16
python eval_sandbox/run_eval.py      # expect 12/12
python eval_proto_sprint/run_eval.py # expect 9/9
python eval_ats_execution/run_eval.py # expect 13/13
python eval_referral_intake/run_eval.py # expect 16/16
python eval_field_deployment/run_eval.py # expect 22/22, gate contrast 2/2
python eval_prompt_workbench/run_eval.py # expect 20/20, gate contrast 1/1, 0 false promotes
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
