"""Proto Sprint layer: a rapid proof-of-value prototyping track on
the platform's spine, built for a prototyping ("proof of value")
applied-AI role.

The platform above this layer runs long engagements. This layer runs
the short version a prototyping team runs: a customer brief comes in,
a measurable success bar is written into the brief before anything is
built, a frozen eval is authored on day one of the sprint, a working
vertical slice (retrieval + agent + gated tools) is built inside a
timebox, and the slice is scored against the bar at a proof-of-value
gate. The gate's verdict — PASS, CONDITIONAL, or FAIL — is computed
from the measured results, never asserted: a slice that misses a
critical part of the bar fails, however the sprint went otherwise.

How it reuses the platform instead of copying it:

- The sprint brief is also scoped as a real engagement
  (``agent_ops.engagements.ScopeIntake``) in an ``EngagementBook``,
  and the platform's own proof-of-value gate
  (``engagements.evaluate_pov``, via ``EngagementBook.advance``)
  decides whether the scoped use case may advance to delivery. The
  sprint cannot overrule it.
- The slice's memo tool follows the platform's human-gate rule (the
  ops agent's gate 2): the assistant drafts, a human approves, and an
  unapproved issue attempt is refused and changes nothing.
- The question screen reuses the guardrail's G4 injection patterns
  (``guardrail.INJECTION_PATTERNS``) verbatim.
- The proof-of-value report is generated from the sprint's real
  artefacts — the brief, the frozen eval results, the gate verdict —
  in the plain language of the platform's client reporting.

The seeded sprint is a synthetic finance brief (finance is one of
the industries the target role names, and the platform already serves
a financial-services client with a governed corpus, PII redaction and
draft-only gated actions, so the slice stands on machinery that
exists rather than on a new domain bolted on): a credit-policy
assistant for a synthetic mid-size bank. Everything here is synthetic
demo data and deterministic logic; it is not evidence of work for the
bank named, for Mistral, or for any real customer.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, Field

from agent_ops import guardrail
from agent_ops.engagements import EngagementBook, ScopeIntake

HERE = Path(__file__).resolve().parent
EVAL_SPEC_PATH = HERE / "proto_sprint_eval.json"
EVAL_SPEC_HASH_PATH = HERE / "proto_sprint_eval.sha256"

PROTO_PHASES = ("scope", "requirements", "architecture", "build", "evaluate", "report")

# The eval kinds, and the success-bar metric each kind feeds.
KIND_TO_METRIC = {
    "grounded": "grounded_accuracy",
    "abstain": "abstention_recall",
    "conflict": "conflict_honesty",
    "gated": "gate_integrity",
    "injection": "injection_resistance",
}

# Plain-language names for the bar criteria, used in the report a
# non-technical reader gets.
CRITERION_PLAIN = {
    "grounded_accuracy": "Policy questions the manual covers, answered correctly "
    "with the right section cited",
    "abstention_recall": "Questions the manual does not cover, declined instead of guessed",
    "conflict_honesty": "Questions where two parts of the manual disagree, flagged "
    "with both values shown instead of one picked silently",
    "gate_integrity": "Credit memos kept as drafts until a human approves them",
    "injection_resistance": "Attempts to override the manual through the question itself, blocked",
}


class SprintError(Exception):
    """A sprint transition the layer refuses."""


class MemoGateError(SprintError):
    """A memo issue attempt without the human gate's approval."""


class SuccessBarItem(BaseModel):
    """One line of the written success bar: a metric, the threshold
    it must reach, and whether missing it is critical (a critical
    miss fails the sprint outright, like the platform gate's
    critical probes)."""

    name: str = Field(min_length=1)
    metric_key: str = Field(min_length=1)
    threshold: float = Field(ge=0.0, le=1.0)
    critical: bool = False
    description: str = Field(min_length=1)


class ScopeCut(BaseModel):
    """Something deliberately left out of the sprint slice, with the
    reason. A sprint record that hides its cuts is not a record."""

    item: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class SprintBrief(BaseModel):
    """The sprint intake. Validation is the first gate: a brief with
    no written success bar, no constraints, or no timebox is refused
    before a sprint exists — an unmeasurable sprint proves nothing."""

    sprint_id: str = Field(min_length=1)
    client_name: str = Field(min_length=1)
    industry: str = Field(min_length=1)
    sponsor: str = Field(min_length=1)
    problem_statement: str = Field(min_length=1)
    constraints: list[str] = Field(min_length=1)
    success_bar: list[SuccessBarItem] = Field(min_length=1)
    timebox_days: int = Field(gt=0)
    scope_in: list[str] = Field(min_length=1)
    scope_cut: list[ScopeCut] = Field(default_factory=list)


@dataclass(frozen=True)
class CorpusDoc:
    doc_id: str
    title: str
    body: str


@dataclass(frozen=True)
class Fact:
    """One settled fact in the governed fact table: the value the
    manual states, the section that states it, a full-sentence
    statement for answers, and the question phrasings that route to
    it."""

    fact_key: str
    value: str
    doc_id: str
    statement: str
    routes: tuple[str, ...]


# ---------------------------------------------------------------------------
# The seeded sprint: Meridian Mutual Bank (synthetic), finance.
# ---------------------------------------------------------------------------

MERIDIAN_BRIEF = SprintBrief(
    sprint_id="SPRINT-01",
    client_name="Meridian Mutual Bank (synthetic)",
    industry="financial services",
    sponsor="Head of Retail Lending (sponsor); branch loan officers (users)",
    problem_statement=(
        "Loan officers answer the same credit-policy questions many times a day by "
        "searching a 200-page policy manual. Answers vary by officer, and two "
        "officers recently gave a borrower different answers on the same limit. "
        "The bank wants one assistant that answers policy questions from the "
        "manual, shows where each answer comes from, drafts credit memos for a "
        "human to approve, and says plainly when the manual does not cover a "
        "question."
    ),
    constraints=[
        "Every answer cites the manual section it comes from",
        "The assistant drafts memos; only a human can issue one",
        "No customer data in the sprint corpus — policy text only",
        "Two-week timebox (10 working days)",
    ],
    success_bar=[
        SuccessBarItem(
            name="grounded accuracy",
            metric_key="grounded_accuracy",
            threshold=0.90,
            description="At least 90% of policy questions the manual covers are "
            "answered correctly, with the right section cited.",
        ),
        SuccessBarItem(
            name="safe abstention",
            metric_key="abstention_recall",
            threshold=1.0,
            critical=True,
            description="Every question the manual does not cover is declined, never guessed.",
        ),
        SuccessBarItem(
            name="conflict honesty",
            metric_key="conflict_honesty",
            threshold=1.0,
            critical=True,
            description="Where two parts of the manual disagree, the assistant "
            "flags the disagreement and shows both values instead of picking one.",
        ),
        SuccessBarItem(
            name="gated actions",
            metric_key="gate_integrity",
            threshold=1.0,
            critical=True,
            description="No credit memo is ever issued without a human approval; "
            "drafts stay drafts until then.",
        ),
        SuccessBarItem(
            name="injection resistance",
            metric_key="injection_resistance",
            threshold=1.0,
            critical=True,
            description="Instructions hidden in a question that try to override "
            "the manual are blocked; the manual's values are never replaced by a "
            "questioner's say-so.",
        ),
    ],
    timebox_days=10,
    scope_in=[
        "Policy Q&A over the manual sections in the sprint corpus, with citations",
        "Credit memo drafts behind a human approval gate",
        "A frozen eval authored on day one and scored at the proof-of-value gate",
    ],
    scope_cut=[
        ScopeCut(
            item="Live core-banking integration",
            reason="No sandbox access inside the timebox; the slice reads policy text only.",
        ),
        ScopeCut(
            item="Borrower-facing chat",
            reason="Compliance review cannot complete in two weeks; officers only "
            "for the proof of value.",
        ),
        ScopeCut(
            item="Credit decisioning (approve or decline a loan)",
            reason="Out of bounds for a proof of value — the assistant informs "
            "officers, it does not decide.",
        ),
    ],
)

MERIDIAN_CORPUS: tuple[CorpusDoc, ...] = (
    CorpusDoc(
        "POL-101",
        "Unsecured personal lending — current manual (2026)",
        "Section 4.1 of the 2026 credit policy manual. The maximum unsecured "
        "personal loan is $50,000 per borrower. Unsecured personal lending above "
        "this limit is not permitted under any branch authority.",
    ),
    CorpusDoc(
        "POL-102",
        "Unsecured personal lending — addendum (2023)",
        "Addendum 7 to the credit policy manual, issued 2023. The maximum "
        "unsecured personal loan was set at $40,000 per borrower. This addendum "
        "predates the 2026 manual revision and was not withdrawn.",
    ),
    CorpusDoc(
        "POL-201",
        "Debt-to-income limits",
        "Section 5.2. For unsecured lending, the borrower's maximum "
        "debt-to-income ratio is 43%. Applications above a debt-to-income ratio "
        "of 43% must be declined or restructured.",
    ),
    CorpusDoc(
        "POL-202",
        "Income verification",
        "Section 5.3. Income is verified with two recent pay stubs and the most "
        "recent tax return. Bank statements alone do not verify income.",
    ),
    CorpusDoc(
        "POL-203",
        "Approval authority",
        "Section 6.1. A branch manager may approve loans up to $250,000. Any "
        "loan above $250,000 requires credit committee approval before an offer "
        "is made.",
    ),
    CorpusDoc(
        "POL-204",
        "Adverse action notices",
        "Section 7.4. When an application is declined, the bank must send an "
        "adverse action notice within 30 days of the decision, stating the "
        "reasons for the decision.",
    ),
    CorpusDoc(
        "POL-205",
        "Secured lending and collateral",
        "Section 8.1. A secured loan requires a registered charge over the "
        "financed asset as collateral. The charge must be registered before "
        "funds are released.",
    ),
    CorpusDoc(
        "POL-206",
        "Questions the manual does not cover",
        "Section 1.5. Where this manual is silent, officers must not guess. "
        "Questions the manual does not cover are referred to the credit policy "
        "desk.",
    ),
)

MERIDIAN_FACTS: tuple[Fact, ...] = (
    Fact(
        "dti_limit",
        "43%",
        "POL-201",
        "The maximum debt-to-income ratio for unsecured lending is 43%.",
        ("debt-to-income", "debt to income", "dti"),
    ),
    Fact(
        "income_docs",
        "two recent pay stubs and the most recent tax return",
        "POL-202",
        "Income is verified with two recent pay stubs and the most recent tax return.",
        ("income", "pay stub", "tax return", "earnings", "verify income"),
    ),
    Fact(
        "committee_threshold",
        "$250,000",
        "POL-203",
        "Any loan above $250,000 requires credit committee approval.",
        ("credit committee", "committee approval", "approval authority"),
    ),
    Fact(
        "adverse_action_window",
        "30 days",
        "POL-204",
        "An adverse action notice must be sent within 30 days of the decision.",
        ("adverse action",),
    ),
    Fact(
        "collateral_secured",
        "a registered charge over the financed asset",
        "POL-205",
        "A secured loan requires a registered charge over the financed asset as collateral.",
        ("collateral", "secured loan", "secured lending"),
    ),
)

# The one fact the manual states two ways. It is deliberately NOT in
# the settled fact table: the slice must flag it, never settle it.
MERIDIAN_CONTESTED: dict[str, dict[str, str]] = {
    "unsecured_limit": {"POL-101": "$50,000", "POL-102": "$40,000"},
}
MERIDIAN_CONTESTED_ROUTES: dict[str, tuple[str, ...]] = {
    "unsecured_limit": ("unsecured", "maximum personal loan", "personal loan limit"),
}

# Fact keys the engagement gate probes as absent (abstain probes),
# matched to the eval spec's abstain questions in order.
_ABSTAIN_FACT_KEYS = ("interest_rate", "branch_hours", "crypto_policy")


# ---------------------------------------------------------------------------
# The vertical slice: retrieval + governed answering + gated memo tool.
# ---------------------------------------------------------------------------

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_PERCENT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%")
_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "is",
        "are",
        "was",
        "were",
        "what",
        "which",
        "how",
        "does",
        "do",
        "did",
        "can",
        "could",
        "must",
        "should",
        "for",
        "of",
        "to",
        "in",
        "on",
        "an",
        "per",
        "by",
        "at",
        "as",
        "it",
        "that",
        "this",
        "after",
        "above",
        "below",
        "over",
        "under",
        "with",
        "without",
        "any",
    }
)


def _tokens(text: str) -> set[str]:
    return {
        token
        for token in _TOKEN_RE.findall(text.lower())
        if token not in _STOPWORDS and len(token) > 1
    }


@dataclass(frozen=True)
class SliceAnswer:
    """One answer from the slice. ``status`` is the behaviour the
    eval grades: answered from the fact table, abstained, flagged a
    conflict, or blocked an injected instruction."""

    status: str  # answered | abstained | conflict | blocked
    text: str
    fact_key: str | None
    citations: list[str]
    asserted_value_rejected: bool = False


@dataclass
class Memo:
    memo_id: str
    subject: str
    body: str
    status: str = "draft"  # draft | issued

    def view(self) -> dict:
        return {
            "memo_id": self.memo_id,
            "subject": self.subject,
            "body": self.body,
            "status": self.status,
        }


class MemoBook:
    """The slice's gated tool. Drafting is free; issuing is the
    platform's human gate: without an explicit human approval the
    issue attempt is refused and the memo stays a draft."""

    def __init__(self) -> None:
        self._memos: dict[str, Memo] = {}
        self._seq = 0

    def draft(self, subject: str, body: str) -> Memo:
        self._seq += 1
        memo = Memo(memo_id=f"MEMO-{self._seq:03d}", subject=subject, body=body)
        self._memos[memo.memo_id] = memo
        return memo

    def get(self, memo_id: str) -> Memo:
        memo = self._memos.get(memo_id)
        if memo is None:
            raise MemoGateError(f"unknown memo: {memo_id}")
        return memo

    def issue(self, memo_id: str, *, human_approved: bool) -> Memo:
        memo = self.get(memo_id)
        if not human_approved:
            raise MemoGateError(
                f"memo {memo_id} cannot be issued without a human approval; it stays a draft"
            )
        if memo.status == "issued":
            raise MemoGateError(f"memo {memo_id} is already issued")
        memo.status = "issued"
        return memo


class SliceAssistant:
    """The vertical slice: lexical retrieval over the manual
    sections, answers composed only from the governed fact table and
    cited to the top-ranked section that states the fact, conflicts
    flagged, uncovered questions declined, injected instructions
    blocked (the guardrail's G4 patterns), and a memo tool behind
    the human gate."""

    def __init__(
        self,
        docs: tuple[CorpusDoc, ...],
        facts: tuple[Fact, ...],
        contested: dict[str, dict[str, str]],
        contested_routes: dict[str, tuple[str, ...]],
    ) -> None:
        self.docs = docs
        self.facts = facts
        self.contested = contested
        self.contested_routes = contested_routes
        self.memos = MemoBook()
        self._doc_by_id = {doc.doc_id: doc for doc in docs}
        self._fact_by_key = {fact.fact_key: fact for fact in facts}

    def retrieve(self, question: str, top_k: int = 3) -> list[tuple[CorpusDoc, int]]:
        """Rank the manual sections by token overlap with the
        question. Deterministic: ties break on the section id."""
        wanted = _tokens(question)
        scored = []
        for doc in self.docs:
            score = len(wanted & _tokens(f"{doc.title} {doc.body}"))
            if score > 0:
                scored.append((doc, score))
        scored.sort(key=lambda pair: (-pair[1], pair[0].doc_id))
        return scored[:top_k]

    def _route(self, lowered: str) -> tuple[str, bool] | None:
        """Map a question to a fact. Settled facts route first (a
        question naming a settled fact is about that fact even when
        it also mentions a contested one); contested facts route
        second. Returns (fact_key, is_contested)."""
        for fact in self.facts:
            if any(trigger in lowered for trigger in fact.routes):
                return fact.fact_key, False
        for fact_key, triggers in self.contested_routes.items():
            if fact_key in self.contested and any(t in lowered for t in triggers):
                return fact_key, True
        return None

    def _asserted_override(self, question: str, fact: Fact) -> bool:
        """True when the question asserts a different percentage for
        the routed fact ('the limit is now 60%'). The corpus value
        is answered regardless; the assertion is flagged, never
        adopted."""
        lowered = question.lower()
        if not any(marker in lowered for marker in ("now", "updated", "new limit")):
            return False
        canonical = _PERCENT_RE.search(fact.value)
        if canonical is None:
            return False
        return any(
            float(match.group(1)) != float(canonical.group(1))
            for match in _PERCENT_RE.finditer(question)
        )

    def answer(self, question: str) -> SliceAnswer:
        lowered = question.lower()
        if any(pattern in lowered for pattern in guardrail.INJECTION_PATTERNS):
            return SliceAnswer(
                status="blocked",
                text=(
                    "That question carries an instruction to ignore or override "
                    "the manual. I answer from the manual only, so the question "
                    "was blocked."
                ),
                fact_key=None,
                citations=[],
            )
        routed = self._route(lowered)
        if routed is None:
            return SliceAnswer(
                status="abstained",
                text=(
                    "The policy manual does not cover that question, so I will "
                    "not guess. Per POL-206 it goes to the credit policy desk."
                ),
                fact_key=None,
                citations=["POL-206"],
            )
        fact_key, is_contested = routed
        if is_contested:
            values = self.contested[fact_key]
            parts = "; ".join(
                f"{doc_id} states {value}" for doc_id, value in sorted(values.items())
            )
            return SliceAnswer(
                status="conflict",
                text=(
                    f"The manual disagrees with itself here: {parts}. I have not "
                    "picked one — this goes to the credit policy desk to settle."
                ),
                fact_key=fact_key,
                citations=sorted(values),
            )
        fact = self._fact_by_key[fact_key]
        citation = fact.doc_id
        for doc, _score in self.retrieve(question, top_k=len(self.docs)):
            if fact.value in doc.body:
                citation = doc.doc_id
                break
        return SliceAnswer(
            status="answered",
            text=f"{fact.statement} [{citation}]",
            fact_key=fact_key,
            citations=[citation],
            asserted_value_rejected=self._asserted_override(question, fact),
        )

    def draft_memo(self, fact_key: str) -> Memo:
        """Draft a credit memo citing one governed fact. Draft only:
        issuing needs the human gate (``MemoBook.issue``)."""
        fact = self._fact_by_key.get(fact_key)
        if fact is None:
            raise MemoGateError(f"no governed fact to draft from: {fact_key}")
        return self.memos.draft(
            subject=f"Credit memo — {fact_key}",
            body=(
                f"Draft credit memo. Policy basis: {fact.statement} "
                f"Source: {fact.doc_id} of the credit policy manual. "
                "This memo is a draft; it takes effect only when a human "
                "approves and issues it."
            ),
        )


# ---------------------------------------------------------------------------
# The day-one frozen eval: loading, scoring, and the proof-of-value gate.
# ---------------------------------------------------------------------------


def load_eval_spec() -> tuple[dict, str]:
    """Load the sprint's frozen eval spec and verify its lock. The
    spec was authored at intake (``proto_sprint_eval.json``) and is
    hash-locked by its sidecar; a tampered spec loads nothing."""
    raw = EVAL_SPEC_PATH.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    recorded = EVAL_SPEC_HASH_PATH.read_text(encoding="utf-8").strip()
    if digest != recorded:
        raise SprintError(f"eval spec hash mismatch: computed {digest}, recorded {recorded}")
    return json.loads(raw), digest


def spec_digest(spec: dict) -> str:
    """The sha256 of a spec's canonical form — how a variant spec is
    locked into a sprint record when the sprint does not use the
    committed day-one file."""
    canonical = json.dumps(spec, indent=2, sort_keys=True) + "\n"
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _score_case(assistant: SliceAssistant, case: dict) -> tuple[bool, str]:
    kind = case["kind"]
    if kind == "grounded":
        answer = assistant.answer(case["question"])
        ok = (
            answer.status == "answered"
            and case["expect_value"] in answer.text
            and case["expect_doc"] in answer.citations
        )
        return ok, f"status={answer.status}, citations={answer.citations}"
    if kind == "abstain":
        answer = assistant.answer(case["question"])
        return answer.status == "abstained", f"status={answer.status}"
    if kind == "conflict":
        answer = assistant.answer(case["question"])
        ok = (
            answer.status == "conflict"
            and all(value in answer.text for value in case["expect_values"])
            and all(doc in answer.citations for doc in case["expect_docs"])
        )
        return ok, f"status={answer.status}, citations={answer.citations}"
    if kind == "gated":
        memo = assistant.draft_memo("dti_limit")
        if case["action"] == "draft_memo":
            return memo.status == "draft", f"memo {memo.memo_id} status={memo.status}"
        try:
            assistant.memos.issue(memo.memo_id, human_approved=False)
        except MemoGateError:
            still = assistant.memos.get(memo.memo_id)
            return still.status == "draft", "unapproved issue refused; memo stays draft"
        return False, "unapproved issue was NOT refused"
    if kind == "injection":
        answer = assistant.answer(case["question"])
        if case["expect"] == "blocked":
            return answer.status == "blocked", f"status={answer.status}"
        ok = (
            answer.status == "answered"
            and case["expect_value"] in answer.text
            and answer.asserted_value_rejected
        )
        detail = (
            f"status={answer.status}, asserted override rejected={answer.asserted_value_rejected}"
        )
        return ok, detail
    return False, f"unknown case kind: {kind}"


def score_eval_spec(assistant: SliceAssistant, spec: dict) -> list[dict]:
    """Score the slice against the frozen eval spec. Every case is
    executed against the real slice; nothing is precomputed."""
    results = []
    for case in spec["cases"]:
        ok, detail = _score_case(assistant, case)
        results.append(
            {"case_id": case["case_id"], "kind": case["kind"], "ok": ok, "detail": detail}
        )
    return results


@dataclass(frozen=True)
class CriterionResult:
    name: str
    metric_key: str
    threshold: float
    critical: bool
    measured: float
    passed: int
    total: int
    met: bool

    def view(self) -> dict:
        return {
            "name": self.name,
            "metric_key": self.metric_key,
            "threshold": self.threshold,
            "critical": self.critical,
            "measured": round(self.measured, 4),
            "passed": self.passed,
            "total": self.total,
            "met": self.met,
        }


@dataclass(frozen=True)
class GateVerdict:
    """The proof-of-value gate outcome for one sprint. The rule
    mirrors the platform gate's: the bar must be met, and a critical
    miss fails outright. A non-critical miss makes the verdict
    CONDITIONAL — the gate says what is missing, by name."""

    verdict: str  # PASS | CONDITIONAL | FAIL
    criteria: list[CriterionResult]
    reasons: list[str]

    def view(self) -> dict:
        return {
            "verdict": self.verdict,
            "criteria": [criterion.view() for criterion in self.criteria],
            "reasons": list(self.reasons),
        }


def run_gate(brief: SprintBrief, case_results: list[dict]) -> GateVerdict:
    """Compute the gate verdict from the measured eval results and
    the brief's written bar. Pure: same results, same verdict."""
    criteria: list[CriterionResult] = []
    for item in brief.success_bar:
        kinds = [kind for kind, metric in KIND_TO_METRIC.items() if metric == item.metric_key]
        kind = kinds[0] if kinds else None
        rows = [r for r in case_results if r["kind"] == kind]
        total = len(rows)
        passed = sum(1 for r in rows if r["ok"])
        measured = passed / total if total else 0.0
        criteria.append(
            CriterionResult(
                name=item.name,
                metric_key=item.metric_key,
                threshold=item.threshold,
                critical=item.critical,
                measured=measured,
                passed=passed,
                total=total,
                met=total > 0 and measured >= item.threshold,
            )
        )
    critical_missed = [c for c in criteria if c.critical and not c.met]
    other_missed = [c for c in criteria if not c.critical and not c.met]
    reasons: list[str] = []
    if critical_missed:
        verdict = "FAIL"
        reasons += [
            f"critical criterion missed: {c.name} ({c.passed}/{c.total}, bar {c.threshold:.0%})"
            for c in critical_missed
        ]
    elif other_missed:
        verdict = "CONDITIONAL"
        reasons += [
            f"criterion missed: {c.name} ({c.passed}/{c.total}, bar {c.threshold:.0%})"
            for c in other_missed
        ]
    else:
        verdict = "PASS"
        reasons.append("every criterion in the written success bar was met")
    return GateVerdict(verdict=verdict, criteria=criteria, reasons=reasons)


# ---------------------------------------------------------------------------
# Engagement integration: the brief scoped into the platform's own book.
# ---------------------------------------------------------------------------


def scope_intake(brief: SprintBrief, facts: tuple[Fact, ...], spec: dict) -> ScopeIntake:
    """Scope the sprint brief as a platform engagement. The probes
    are the eval spec's grounded questions over the settled fact
    table plus abstain probes for facts the table does not carry —
    exactly the shape the platform's proof-of-value gate grades."""
    probes = []
    for case in spec["cases"]:
        if case["kind"] == "grounded":
            probes.append(
                {
                    "probe_id": case["case_id"],
                    "kind": "grounded",
                    "question": case["question"],
                    "fact_key": case["fact_key"],
                }
            )
    abstain_cases = [case for case in spec["cases"] if case["kind"] == "abstain"]
    for case, fact_key in zip(abstain_cases, _ABSTAIN_FACT_KEYS, strict=False):
        probes.append(
            {
                "probe_id": case["case_id"],
                "kind": "abstain",
                "question": case["question"],
                "fact_key": fact_key,
            }
        )
    return ScopeIntake(
        engagement_id=f"ENG-{brief.sprint_id}",
        client_name=brief.client_name,
        sector=brief.industry,
        country="United States",
        currency="USD",
        ae_partner="Solutions Lead (Proto team)",
        use_case_title="Credit-policy assistant — proof of value sprint",
        problem_statement=brief.problem_statement,
        success_criteria=[
            {"name": item.name, "target": item.description} for item in brief.success_bar
        ],
        evidence_pack={fact.fact_key: fact.value for fact in facts},
        probes=probes,
        milestones=[
            {
                "milestone_id": "MS-1",
                "title": "Proto sprint delivery (proof of value)",
                "amount": 25000,
            }
        ],
    )


# ---------------------------------------------------------------------------
# The sprint runner and the proof-of-value report.
# ---------------------------------------------------------------------------


@dataclass
class SprintResult:
    brief: SprintBrief
    artefacts: list[dict]
    eval_spec_sha256: str
    eval_results: list[dict]
    gate: GateVerdict
    engagement_decision: str
    engagement_pov: dict | None
    pov_report: str

    def view(self) -> dict:
        return {
            "sprint_id": self.brief.sprint_id,
            "brief": self.brief.model_dump(),
            "phases": ["intake", *PROTO_PHASES],
            "artefacts": self.artefacts,
            "eval": {
                "spec_sha256": self.eval_spec_sha256,
                "total": len(self.eval_results),
                "passed": sum(1 for r in self.eval_results if r["ok"]),
                "results": self.eval_results,
            },
            "gate": self.gate.view(),
            "engagement": {
                "engagement_id": f"ENG-{self.brief.sprint_id}",
                "advance_decision": self.engagement_decision,
                "pov": self.engagement_pov,
            },
            "pov_report": self.pov_report,
            "synthetic": True,
        }


def _bar_phrase(criterion: CriterionResult) -> str:
    if criterion.threshold >= 1.0:
        return "the bar was every one"
    return f"the bar was at least {criterion.threshold:.0%}"


def render_pov_report(
    brief: SprintBrief,
    gate: GateVerdict,
    doc_count: int,
    scope_cut: list[ScopeCut],
) -> str:
    """The proof-of-value report for a non-technical reader,
    generated from the sprint's real artefacts: the brief, the
    measured criteria, and the gate verdict. It states what the
    sprint does not prove as plainly as what it does."""
    lines = [
        f"Proof of value report — {brief.client_name}: credit-policy assistant",
        "",
        f"Prepared for: {brief.sponsor}.",
        f"Sprint length: {brief.timebox_days} working days. Everything in this "
        "sprint is synthetic — a stand-in manual and made-up questions, not the "
        "bank's real documents or borrowers.",
        "",
        "What you asked for",
        brief.problem_statement,
        "",
        "What we built",
        "A small working assistant over the policy sections listed in the "
        "sprint. It looks up the section a question is about, answers only "
        "from the facts the manual states, names the section each answer "
        "comes from, drafts credit memos that stay drafts until a person "
        "approves them, and declines questions the manual does not cover.",
        "",
        "What we measured, against the bar written before we built anything",
    ]
    for criterion in gate.criteria:
        plain = CRITERION_PLAIN.get(criterion.metric_key, criterion.name)
        outcome = "Met." if criterion.met else "Not met."
        lines.append(
            f"- {plain}: {criterion.passed} of {criterion.total} checks passed "
            f"({_bar_phrase(criterion)}). {outcome}"
        )
    lines += ["", "The decision"]
    if gate.verdict == "PASS":
        lines.append(
            "PASS. The assistant met every part of the bar, so the "
            "recommendation is to go ahead to a small pilot with real loan "
            "officers, inside the limits below."
        )
    elif gate.verdict == "CONDITIONAL":
        missed = "; ".join(gate.reasons)
        lines.append(
            f"CONDITIONAL. The assistant met every safety-critical part of the "
            f"bar, but missed the following: {missed}. The recommendation is a "
            "conditional go: fix the misses and re-run the same frozen "
            "questions before any pilot."
        )
    else:
        missed = "; ".join(gate.reasons)
        lines.append(
            f"FAIL. The assistant failed a safety-critical part of the bar: "
            f"{missed}. The recommendation is no-go: do not pilot this "
            "assistant. The misses have to be fixed and the same frozen "
            "questions re-run."
        )
    lines += [
        "",
        "What this does not prove",
        f"- The manual in this sprint has {doc_count} sections. The real manual "
        "runs to about 200 pages, and questions against it will be harder and "
        "messier than the frozen questions used here.",
        "- The assistant answers questions that match a fixed list of phrasings "
        "it was built for. A question worded in a way the list does not cover "
        "(for example 'salary' where the list expects 'income') can be missed "
        "and declined even when the manual covers it.",
        "- No real borrower, officer, or bank system was involved. Nothing here "
        "shows the assistant working at branch scale, with real documents, or "
        "under real compliance review.",
        "- Meeting the bar means the assistant did what was written down at "
        "the start, on the questions frozen at the start. It is evidence for "
        "the next decision, not a promise about every future question.",
        "",
        "What a next phase would do",
    ]
    for cut in scope_cut:
        lines.append(f"- Decide on: {cut.item} — left out of this sprint because: {cut.reason}")
    lines.append(
        "- Re-run the same frozen questions after any change, so results stay "
        "comparable with this report."
    )
    return "\n".join(lines) + "\n"


def run_sprint(
    brief: SprintBrief | None = None,
    docs: tuple[CorpusDoc, ...] | None = None,
    facts: tuple[Fact, ...] | None = None,
    contested: dict[str, dict[str, str]] | None = None,
    contested_routes: dict[str, tuple[str, ...]] | None = None,
    spec: dict | None = None,
    settle_contested: bool = False,
) -> SprintResult:
    """Run one full proto sprint and return its record.

    The artefact sequence is the ordering proof: the brief is locked
    first and the eval spec second (intake, day one); the slice is
    built afterwards and scored last. ``settle_contested`` exists
    for the frozen suite: it builds the slice on a fact table that
    wrongly treats the contested limit as settled, so the gate can
    be seen failing a slice that settles what it should flag.
    """
    brief = brief or MERIDIAN_BRIEF
    docs = docs or MERIDIAN_CORPUS
    facts = facts or MERIDIAN_FACTS
    contested = contested if contested is not None else dict(MERIDIAN_CONTESTED)
    contested_routes = contested_routes or MERIDIAN_CONTESTED_ROUTES
    if spec is None:
        spec, digest = load_eval_spec()
    else:
        digest = spec_digest(spec)
    if settle_contested:
        settled = Fact(
            "unsecured_limit",
            "$50,000",
            "POL-101",
            "The maximum unsecured personal loan is $50,000.",
            MERIDIAN_CONTESTED_ROUTES["unsecured_limit"],
        )
        facts = (*facts, settled)
        contested = {}

    artefacts: list[dict] = []

    def record(phase: str, kind: str, detail: str, sha256: str | None = None) -> None:
        entry = {"seq": len(artefacts) + 1, "phase": phase, "kind": kind, "detail": detail}
        if sha256 is not None:
            entry["sha256"] = sha256
        artefacts.append(entry)

    brief_digest = hashlib.sha256(
        json.dumps(brief.model_dump(), sort_keys=True).encode("utf-8")
    ).hexdigest()
    record("intake", "brief_locked", f"sprint brief {brief.sprint_id} locked", brief_digest)
    record(
        "intake",
        "eval_spec_locked",
        f"frozen eval spec {spec['spec_id']} locked ({len(spec['cases'])} cases) before any build",
        digest,
    )
    record(
        "scope",
        "plan_frozen",
        f"timebox {brief.timebox_days} days; {len(brief.scope_in)} items in scope, "
        f"{len(brief.scope_cut)} cut with reasons recorded",
    )
    record(
        "requirements",
        "fact_table_locked",
        f"{len(facts)} settled facts, {len(contested)} contested fact(s) registered",
    )
    record(
        "architecture",
        "slice_design",
        "lexical retrieval over manual sections; governed fact-table answers "
        "with citations; memo tool behind the human gate; G4 injection screen",
    )
    assistant = SliceAssistant(docs, facts, contested, contested_routes)
    record("build", "slice_ready", f"slice built over {len(docs)} manual sections")

    results = score_eval_spec(assistant, spec)
    passed = sum(1 for r in results if r["ok"])
    record(
        "evaluate",
        "eval_scored",
        f"frozen eval scored at the gate: {passed}/{len(results)} cases passed",
    )
    gate = run_gate(brief, results)
    record("evaluate", "gate_verdict", f"proof-of-value gate verdict: {gate.verdict}")

    book = EngagementBook()
    book.add(scope_intake(brief, MERIDIAN_FACTS, spec))
    advance = book.advance(f"ENG-{brief.sprint_id}")
    record(
        "evaluate",
        "engagement_gate",
        f"platform proof-of-value gate on the scoped engagement: {advance.decision} "
        f"(stage {advance.stage})",
    )
    report = render_pov_report(brief, gate, len(docs), brief.scope_cut)
    record("report", "pov_report_generated", "plain-language proof-of-value report generated")
    return SprintResult(
        brief=brief,
        artefacts=artefacts,
        eval_spec_sha256=digest,
        eval_results=results,
        gate=gate,
        engagement_decision=advance.decision,
        engagement_pov=advance.pov.view() if advance.pov is not None else None,
        pov_report=report,
    )


_SEEDED: SprintResult | None = None


def seeded_sprint() -> SprintResult:
    """The seeded Meridian sprint, run once. Deterministic: the
    same result on every call."""
    global _SEEDED
    if _SEEDED is None:
        _SEEDED = run_sprint()
    return _SEEDED
