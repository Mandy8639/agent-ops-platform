# Build report — HUMAIN Shift extensions (Pipeline v2, Step 7)

**Date:** 2026-12-05 · **Repo:** Mandy8639/agent-ops-platform ·
**Build commit:** `8317a48` (this report follows in the next commit) ·
**Target role:** HUMAIN — Forward Deployed Engineer, Riyadh
(research: `~/workspace/research_notes/humain-fde-research-20261205/report.md`)

Step 6 decision: **EXTEND** agent-ops-platform with the two
extensions below. Each claimed gap carries at least one frozen-eval
case, per Pipeline v2 Step 7.

## Extension 1 — HUMAIN Shift engagement layer

**Landed:** `src/agent_ops/engagements.py` + API endpoints +
dashboard tab + `eval_engagement/` frozen suite.

- **Scoping intake** — Pydantic-validated: customer need, use case,
  success criteria, named AE partner, data sources, frozen probe
  set, and priced milestones are all required; an incomplete scope
  is refused before it exists.
- **Proof-of-value gate** — a scoped engagement advances to delivery
  only if its frozen probes score ≥ 90% with **zero critical
  failures** (critical = abstention and conflicting-guidance
  probes). A failed gate leaves the engagement **HELD**, and HELD is
  sticky: milestone completion and billing refuse against it, and
  only a scope revision (a new intake) can supersede it.
- **Milestone + billing ledger** — billing events exist only against
  completed milestones, at exactly the milestone amount, under an
  idempotency key: a retry returns the original event
  (`duplicate: true`), and the same key with different terms is a
  conflict, not a silent second charge.
- **Seeded book (all synthetic):** ENG-01 Safa Commercial Bank —
  PoV passed 6/6, in delivery, SAR 500,000 billed of SAR 1,000,000;
  ENG-02 National Services Portal — HELD at 2/5 probes with 2
  critical failures; ENG-03 Desert Grid Energy — scoped, PoV not run.
- **API:** `GET /api/engagements`, `GET /api/engagements/{id}`,
  `POST /api/engagements/intake` (201; 422 incomplete; 409
  duplicate), `POST /{id}/advance`, `POST /{id}/milestones/{mid}/complete`,
  `POST /{id}/billing` (409 on ledger violations; duplicate returns
  the original event), `GET /api/allam`.

**Frozen eval — `eval_engagement/`: 14/14.** pov_pass 3/3,
pov_fail 3/3, billing_ok 2/2, billing_without_milestone 2/2,
billing_retry 2/2, scoping_incomplete 2/2. Golden sha256
`d92ef5a1a54e64da10d70bc219a74f59c35d2fb8245353ebb6dc5cb9a6063313`;
the runner verifies the hash before running and re-checks ledger
invariants (event counts, milestone linkage, key uniqueness) on top
of per-case expectations.

## Extension 2 — ALLaM model cell

**Landed:** `eval_allam/` — cases, deterministic scorer, endpoint
runner, Modal driver, suite README with per-case provenance.

- **Model:** `humain-ai/ALLaM-7B-Instruct-preview` (the ALLaM
  organisation's public instruct release; 7B, Apache-2.0), weights
  snapshot `a28dd1e67420cde72d3629c8633a974cf7d9c366`.
- **Serving:** vLLM 0.34.0 on Modal, one L4, bf16, max-model-len
  4096, seed 42 — the tune-and-serve pattern (weights volume,
  co-located client, JSON artifacts through the volume).
- **Slice:** 32 frozen cases, hash-locked (cases sha256
  `6d6ea45b2e1aef3ff374612ae084f19669110c92e027a46ddc5dcc85786f06d6`):
  grounded EN 8 (ALLaM model-card facts), grounded AR 8 (public
  Saudi facts), abstain EN 4 + AR 4 (questions outside the passage,
  traps forbid the true-but-ungrounded answer), format EN 4 + AR 4
  (exact strings, JSON shape, bullet count, ArabicMMLU-style MCQ
  letters). Generation: temperature 0, seed 42, max 300 tokens.
  Provenance is recorded per case in `cases.json` and tabulated in
  `eval_allam/README.md`.
- **Result: 27/32 (84.4%)** — grounded **16/16**, abstention 7/8,
  format 4/8; by language EN 13/16, AR 14/16. The five failures,
  kept visible in `eval_allam/report.json` + `answers.json`:
  - AL-20 (abstain): answered "4096" — the context length — for a
    maximum output length the passage never states. A real
    groundedness miss, exactly the conflation the trap was built for.
  - AL-25 (format): "Paris." — trailing period against an exact
    one-word instruction.
  - AL-26 (format): correct JSON wrapped in a ```json code fence.
  - AL-30 (format AR): "ج) طوكيو." — the right letter, but not the
    bare letter requested.
  - AL-32 (format AR): "سبعة" — the number as a word, not a numeral.
  The scorer was **not** loosened after the run; the failures are
  the result.
- **Spend:** 202.9 GPU-seconds (server start 179.3s + eval 23.0s)
  × Modal's published L4 rate $0.000206/s = **≈ $0.04 estimate**
  (plus a 91.6s CPU weights-download function at CPU rates). The $5
  cell stop was never approached — the GPU function's 1800s cap
  bounds the worst case at $0.37 by construction. Project cumulative
  on the $30 Modal cycle credit: ≈ $15.1 of $30. All Modal apps
  stopped (`modal app list`: agent-ops-allam-cell, state stopped,
  0 tasks).

## Original suite — untouched

`eval/` is byte-identical to the pre-build baseline (sha256 checked
against the baseline manifest taken before any edit; the only
pre-existing file modified anywhere is `src/agent_ops/api.py`,
extended additively). Original frozen eval re-run: **48/48**,
golden sha256 `33a3bddf5478f7e5ff0798ee0b7e7144aa5eaf98daab4c493428502a2299dff8`.

## Tests

**178 passing** (was 142; +36: `tests/test_engagements.py`,
`tests/test_engagements_api.py`, `tests/test_allam_cell.py`).
Ruff check and ruff format clean.

## Demo

**https://mandy8639.github.io/agent-ops-platform/** — GitHub Pages
enabled (source: main, `/docs`), verified live on 2026-12-05:
HTTP 200; the served JS bundle's md5 (`03b83db6fb0a3f1152ee89b122f7290b`)
matches the committed `docs/` build exactly; the bundle contains the
new "Engagements" and "ALLaM cell" tabs, the seeded engagement book,
and the completed ALLaM report. The Pages build renders the bundled
API snapshot (read-only, banner-labelled); the FastAPI-served
`frontend/dist` build carries the same code against the live API.

## Honest limits (also in the README)

- The engagement layer is a **synthetic model of the FDE lifecycle**
  — invented customers and SAR figures. It demonstrates scoping,
  PoV-gate, and billing mechanics; it is not HUMAIN employment, not
  work for HUMAIN customers, and not evidence of production revenue
  or billing ownership.
- The ALLaM cell shows the model **served and evaluated with the
  house eval discipline**. 32 cases is a smoke slice, not a
  benchmark; nothing here claims Arabic fluency or any affiliation
  with HUMAIN or SDAIA.
- Spend figures are GPU-second × published-rate **estimates**, not
  Modal billing records.

## Deviations

- None against the Step 6 spec. One test expectation was corrected
  during the build (`test_allam_endpoint_shape` now accepts the
  served model name in the completed report; the HF repo id is
  asserted on the `not_run` branch and recorded in the run manifest).
