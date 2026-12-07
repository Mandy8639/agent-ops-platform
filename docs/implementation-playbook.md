# Implementation playbook — Referral Intake Pack

The delivery method the Referral Intake Pack
(`src/agent_ops/referral_intake.py`) evidences, written the way a
post-sales forward deployed engineer runs an implementation:
discovery, operational audit, configuration, a dry-run/UAT gate,
go-live, and the operate-and-expand loop after it. Every stage below
names the artefact this repo produces for it, so the method is
checkable against the code, not just described.

This playbook is a method artefact for a synthetic portfolio build.
The customers, documents and data in the pack are invented and
labelled synthetic; nothing here is a record of delivering for a
real healthcare customer, and it claims no EHR integration, no
HIPAA production compliance, and no enterprise integration-platform
experience.

## 1. Discovery

**Goal:** understand the customer's referral operation before
configuring anything — where referrals arrive (fax, portal,
email), which document layouts each referring office actually sends,
which fields the downstream workflow cannot proceed without, and
where a human must stay in the loop.

**Artefacts:** the scoping questions become the customer's
`IntakeConfig` fields — `document_types`, `field_schema`,
`required_fields`, `review_threshold` — and the success criteria
become the acceptance bar (extraction accuracy, routing
correctness, zero PHI leaks), stated in writing before the build
starts, the same discipline as the platform's proof-of-value gate.

**Exit gate:** the engagement advances from `discovery` to
`config` only with a config that validates — required fields a
subset of the schema, a threshold in range. An unscoped engagement
never enters the book.

## 2. Operational audit

**Goal:** grade the customer's real document stream before
promising automation rates. Run the extractor over a representative
sample and read the failures as an audit, not as bugs: unknown
labels from offices using their own form layouts (the pack's A-03,
payer stated as "Insurer:"), smudged or malformed values (A-04's
date of birth), conflicting versions of one packet (A-06), and
PHI quoted where it should never be written down (A-05's notes).

**Artefacts:** per-field confidences and citations on every
document, the routing reasons named per document, and the PHI
findings list. The audit output is what sets the review threshold
with the customer — the number is negotiated from evidence, not
picked.

## 3. Configuration

**Goal:** express the customer's operation as configuration, not
code: document types, field schema, required fields, routing
threshold. Configuration freezes before shadow mode
(`Deployment.freeze_config`); a frozen config is the thing the
acceptance eval grades, so what was tested is what goes live.

**Repeatability rule:** onboarding the next customer is a new
config and a new corpus — the pack's Harborview Imaging Network
was onboarded exactly this way, with different document types,
required fields and threshold, and no code changes.

## 4. Dry-run / UAT gate (shadow mode)

**Goal:** run the frozen configuration against the customer's
frozen acceptance set in shadow — every document processed, nothing
auto-filed — and grade it against the bar agreed at discovery:
field accuracy at or above 0.90, routing correctness at 1.00, zero
PHI values in any public surface.

**Exit gate:** `shadow → go_live` refuses unless the acceptance
report is recorded and passed. A failed acceptance leaves the
deployment HELD at shadow, and re-attempting the advance changes
nothing — the fix is a config revision and a fresh acceptance run,
not a louder request. The pack's eval suite carries both sides of
this gate: a config that requires a field no document carries fails
on routing and is held (RI-010); the passing path advances in
order (RI-011).

## 5. Go-live

**Goal:** turn on auto-processing for the documents that clear the
customer's rules, with the review queue staffed for the rest.
Go-live is a stage change on the deployment, recorded with the
acceptance report that cleared it — the evidence travels with the
decision.

**Rollback posture:** go-live is reversible by config change, and
any config change after go-live returns the deployment to shadow
to re-clear acceptance (see §6). There is no silent path back to
live.

## 6. Operate: health, exceptions, and the flywheel

**Health reporting.** Per-customer rollups on the platform's
monitoring conventions: documents processed, auto-process rate,
review backlog, extraction drift (mean confidence, first half of
the stream vs second half), and exception rate. Drift past 0.05 or
an exception rate past 0.25 raises a rollback recommendation — a
signal a human decides on; the pack recommends, it never rolls
back itself. In the seeded scenario, Northgate's stream degrades
the way real fax intake does and its rollup recommends exactly
that review.

**Exception and escalation loop.** Every routed document carries
its reason; reviewers work the queue in reason order (missing
fields, low confidence, conflicts, PHI findings). PHI findings
escalate first: the document is held, its notes are screened in
every surface, and the finding is recorded by kind only, never by
the matched string.

**The flywheel.** A completed review amends the intake record with
the reviewer's correction, and the amended record becomes a
candidate eval case: it must extract the corrected values and
route the way the reviewer determined. Candidate cases join the
regression set.

**Regression gate for changes.** Any config change — a new
threshold, a new required field, a new document type — is proposed,
never applied directly: the frozen acceptance set plus every
candidate case is re-run under the proposed config, and any failure
refuses the change with the live config untouched. The seeded pack
demonstrates both directions: a 0.99 threshold is refused (it would
route clean documents to review), and a 0.85 threshold applies and
returns the live deployment to shadow to re-clear acceptance.

## 7. Expansion

A second document type, a second referring network, a second
customer: each is a config-and-corpus exercise graded by the same
acceptance discipline, not a new build. The delivery claim this
playbook supports is narrow and honest: the method above is
implemented, gated, and frozen-eval-verified on synthetic data. It
is the method an FDE would run on a real implementation; it is not
itself a real implementation.
