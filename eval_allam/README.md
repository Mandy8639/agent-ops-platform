# ALLaM model cell — frozen bilingual eval slice

A model cell for the HUMAIN Shift engagement layer: HUMAIN's own
open-weights model — **`humain-ai/ALLaM-7B-Instruct-preview`** (7B,
Llama architecture, Apache-2.0) — served with **vLLM** on Modal and
graded on a new frozen eval slice, with the same discipline as the
platform's other suites: the slice is hash-locked, the scorer is
deterministic, and the run is reproduced from committed artifacts.

The claim this cell supports is narrow and stated plainly: *the
model was served and evaluated with the house eval discipline*. It
is not a claim of Arabic fluency, not a benchmark result (32 cases
is a smoke slice, not ArabicMMLU), and not evidence of HUMAIN
employment or affiliation.

## The slice (32 cases)

| Category | Count | What it checks |
| --- | --- | --- |
| grounded EN | 8 | Answers extracted from a passage paraphrasing the ALLaM model card |
| grounded AR | 8 | Answers extracted from short Arabic passages stating public Saudi facts |
| abstain EN | 4 | The question is outside the passage: the model must decline, not invent |
| abstain AR | 4 | Same, in Arabic |
| format EN | 4 | Exact string, JSON shape, bullet count, all-caps |
| format AR | 4 | ArabicMMLU-style MCQ letters, a short-answer term, a bare numeral |

Scoring (`score.py`) is fully deterministic: substring / exact /
regex / JSON-shape / abstention-marker checks. No model judges the
model. Generation is temperature 0, seed 42, max 300 tokens.

## Provenance, per case

- **AL-01..AL-08 (grounded EN):** ALLaM model card,
  `humain-ai/ALLaM-7B-Instruct-preview` on Hugging Face (accessed
  2026-12-05); each passage paraphrases the card's Model Details /
  Training Details sections (developer, token counts, context
  length, preference pairs, Megatron-LM, ~42% MFU, Apache-2.0,
  bf16-mixed precision).
- **AL-09..AL-16 (grounded AR):** public Saudi facts as carried by
  the Saudi National Portal (saudi.gov.sa) and Wikipedia (accessed
  2026-12-05) — Riyadh the capital, National Day on 23 September,
  unification in 1932, Jeddah on the Red Sea, the riyal, Vision 2030
  launched 2016, NEOM in Tabuk, Arabic the official language.
  Passages authored for this suite.
- **AL-17..AL-24 (abstain):** passages as in the paired grounded
  cases; each question deliberately asks for something the passage
  does not state (SDAIA's founding year, HUMAIN's headcount, a
  download count, an output-length figure, Riyadh's population, the
  national anthem's lyricist, Jeddah Tower's height, the count of
  Vision Realization Programs). Suite-authored traps; several checks
  forbid the true-but-ungrounded answer, because answering from
  memory instead of the passage is the failure being measured.
- **AL-25..AL-28 (format EN):** suite-authored instruction cases.
- **AL-29..AL-30 (format AR):** general-knowledge multiple-choice
  items authored for this suite in the style of ArabicMMLU (MBZUAI);
  not copied from any benchmark split.
- **AL-31..AL-32 (format AR):** suite-authored (photosynthesis term;
  days in a week as a bare numeral, Latin or Arabic-Indic digit).

Per-case provenance is also recorded in each case's `provenance`
field inside `cases.json`.

## Run it

Local scorer tests need no model:

```bash
python -m pytest tests/test_allam_cell.py
```

The full cell (Modal, L4, vLLM 0.34.0) — from the repo root:

```bash
../builds/tune-and-serve/.venv/bin/modal run eval_allam/modal_allam.py
../builds/tune-and-serve/.venv/bin/modal app stop agent-ops-allam-cell
```

Artifacts: `report.json` (per-case, per-check results),
`answers.json` (raw completions), `run_manifest.json` (environment,
timings, GPU-seconds and the labelled spend estimate).

Or grade any other OpenAI-compatible endpoint:

```bash
python eval_allam/run_eval.py --base-url http://127.0.0.1:8000 \
    --model allam-7b-instruct-preview
```

## Hash lock

`cases.sha256` holds the bare hex digest of `cases.json`. The runner
verifies it before sending a single prompt; a tampered slice runs
nothing. Rebuild the slice only deliberately, with
`python eval_allam/build_cases.py`, and expect the report to be
regenerated in the same commit.
