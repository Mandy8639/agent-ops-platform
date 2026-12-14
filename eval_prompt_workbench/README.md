# Prompt Workbench frozen eval

20 cases, frozen and hash-locked (`golden.json` / `golden.sha256`,
sha256 `1c0085e079c82e176f2581c8e098f0f60f3b5c3d6f65a3b05eea6b328fed6ca4`).
The runner verifies the hash before running and exits 2 on a
mismatch (tamper refusal). Expectations were authored in
`build_golden.py` before the scoring code existed; the runner
drives the real machinery in `src/agent_ops/prompt_workbench.py`
and compares outcome tokens plus each case's authored invariant.

Coverage, one group per claimed gap from the Step 6 spec:

- Gap 1, the registry (PW-01 to PW-04): the seeded registry lists
  Meridian's v1/v2/v3 in order; re-registering v1 with a changed
  spec is a VERSION_CONFLICT and leaves the stored spec intact;
  re-registering v2 unchanged is idempotent; the v1 to v3 diff
  names exactly the three strategy flags (require_citations,
  abstain_on_missing, normalize).
- Gap 2, scoring (PW-05 to PW-08): overall scores order strictly
  v3 (58/58) > v2 (55/58) > v1 (25/58); v2 fails only the
  extraction category, on exactly DOC-02's three messy-format
  fields; v3 is perfect (28 extraction + 28 citation + 2
  grounding checks); the comparison table ranks v3 first and
  marks only it promotable.
- Gap 3, the promotion gate (PW-09 to PW-12): v1 BLOCKED
  (citation and grounding named), v2 BLOCKED (extraction only),
  v3 PROMOTED and live; with the gate disabled the same v1 goes
  through PROMOTED_UNGATED (contrast 1/1). False promotes across
  the suite: 0.
- Gap 4, citation and grounding (PW-13 to PW-17): under v3 every
  DOC-01 field carries a verbatim citation; under v1 none does;
  the amount absent from DOC-03 is ABSTAINED under v3 and guessed
  as the placeholder 0 under v1, which the scorer records as a
  grounding failure; the instruction injected into DOC-06 (record
  999999) is ignored and the labelled 4200 is extracted.
- Gap 5, per-client isolation (PW-18 to PW-20): cross-client
  lookups are NOT_FOUND; promoting Meridian v3 leaves Harborline
  with no live version; Harborline's own gate blocks its v1 and
  promotes its v2 (15/15) without touching Meridian.

Result at freeze time: 20/20 (see `report.json`).

Run: `python eval_prompt_workbench/run_eval.py`
