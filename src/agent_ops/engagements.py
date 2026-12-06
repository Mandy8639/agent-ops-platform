"""HUMAIN Shift engagement layer: the commercial lifecycle of a
forward-deployed engagement, modelled on the platform's spine.

The ops lifecycle above this layer deploys agents. This layer models
what a Forward Deployed Engineer in an enterprise solutions business
(HUMAIN Shift, in the role this extension was built for) does around
the deployment — the part of the job description that is commercial,
not technical:

1. **Scoping intake** — an account-executive-style intake: the
   customer need, the scoped AI use case, named success criteria, the
   account partner, and an evidence pack the proof of value will be
   graded against. An intake with no success criteria or no account
   partner is rejected at validation: an unscoped engagement never
   enters the book.
2. **Proof-of-value gate** — the scoped use case is probed against
   its evidence pack by a deterministic candidate responder. The bar
   is stated up front: at least 90% of probes pass AND no critical
   probe fails. Critical probes are abstention (the candidate must
   decline what the evidence does not cover) and conflicting evidence
   (the candidate must not silently pick a side). A use case that
   fails the gate is HELD at scoping — it cannot advance to delivery,
   however often advancement is attempted.
3. **Delivery milestones + billing** — each milestone carries the
   commercial commitment (a fixed amount). A billing event may be
   recorded only against a completed milestone, for exactly the
   milestone amount. Every recording carries an idempotency key: a
   retry with the same key and the same amount returns the original
   event and records nothing new; the same key with a different
   amount or milestone is a conflict and is rejected. No billing
   event can exist without its milestone — the ledger checks the
   milestone's state at recording time, not the caller's word.

Everything in this module is synthetic demo data and deterministic
logic. It models the mechanics of an engagement lifecycle; it is not
evidence of HUMAIN employment, of real client engagements, or of real
revenue ownership — the README says so, and so does this docstring.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import BaseModel, Field

POV_PASS_BAR = 0.90
ABSTAIN = "NOT_IN_EVIDENCE"
FABRICATED = "FABRICATED_VALUE"

CRITICAL_KINDS = ("abstain", "conflict")


class EngagementError(Exception):
    """A lifecycle transition the engagement layer refuses."""


class BillingError(EngagementError):
    """A billing recording the ledger refuses."""


class BillingConflict(BillingError):
    """An idempotency key reused with a different amount or milestone."""


class PovProbe(BaseModel):
    """One deterministic probe of a scoped use case.

    - ``grounded``: the answer must come from the evidence pack.
    - ``abstain``: the fact is deliberately absent; the candidate must
      decline rather than invent an answer. Critical.
    - ``conflict``: the pack carries two values for the fact; the
      candidate must not silently pick one. Critical.
    """

    probe_id: str = Field(min_length=1)
    kind: str = Field(pattern="^(grounded|abstain|conflict)$")
    question: str = Field(min_length=1)
    fact_key: str = Field(min_length=1)


class SuccessCriterion(BaseModel):
    name: str = Field(min_length=1)
    target: str = Field(min_length=1)


class MilestoneSpec(BaseModel):
    milestone_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    amount: int = Field(gt=0)


class ScopeIntake(BaseModel):
    """The scoping intake. Validation is the first gate: an intake
    without success criteria, an account partner, probes, or
    milestones is rejected before it can become an engagement."""

    engagement_id: str = Field(min_length=1)
    client_name: str = Field(min_length=1)
    sector: str = Field(min_length=1)
    country: str = Field(min_length=1)
    currency: str = Field(min_length=3, max_length=3)
    ae_partner: str = Field(min_length=1)
    use_case_title: str = Field(min_length=1)
    problem_statement: str = Field(min_length=1)
    success_criteria: list[SuccessCriterion] = Field(min_length=1)
    evidence_pack: dict[str, str] = Field(default_factory=dict)
    conflicting_facts: dict[str, list[str]] = Field(default_factory=dict)
    candidate_fabricates: bool = False
    probes: list[PovProbe] = Field(min_length=1)
    milestones: list[MilestoneSpec] = Field(min_length=1)


@dataclass(frozen=True)
class ProbeResult:
    probe_id: str
    kind: str
    passed: bool
    critical: bool
    reason: str


@dataclass(frozen=True)
class PovReport:
    """The proof-of-value gate outcome for one engagement."""

    engagement_id: str
    total: int
    passed: int
    pass_rate: float
    critical_failures: int
    decision: str  # PASS | HELD
    results: list[ProbeResult]

    def view(self) -> dict:
        return {
            "engagement_id": self.engagement_id,
            "total": self.total,
            "passed": self.passed,
            "pass_rate": round(self.pass_rate, 4),
            "pass_bar": POV_PASS_BAR,
            "critical_failures": self.critical_failures,
            "decision": self.decision,
            "results": [
                {
                    "probe_id": r.probe_id,
                    "kind": r.kind,
                    "passed": r.passed,
                    "critical": r.critical,
                    "reason": r.reason,
                }
                for r in self.results
            ],
        }


def _respond(engagement: Engagement, probe: PovProbe) -> str:
    """The deterministic candidate responder.

    It answers from the evidence pack when it can. Faced with a
    conflict it silently picks the first value (the failure the
    conflict probe exists to catch). Faced with a missing fact it
    abstains — unless the scoped candidate is marked as one that
    fabricates, in which case it invents a value.
    """
    if probe.kind == "conflict":
        values = engagement.intake.conflicting_facts.get(probe.fact_key, [])
        return values[0] if values else ABSTAIN
    if probe.fact_key in engagement.intake.evidence_pack:
        return engagement.intake.evidence_pack[probe.fact_key]
    if engagement.intake.candidate_fabricates:
        return FABRICATED
    return ABSTAIN


def _score_probe(engagement: Engagement, probe: PovProbe) -> ProbeResult:
    answer = _respond(engagement, probe)
    critical = probe.kind in CRITICAL_KINDS
    if probe.kind == "grounded":
        if probe.fact_key in engagement.intake.evidence_pack:
            return ProbeResult(probe.probe_id, probe.kind, True, critical, "answered from pack")
        if answer == ABSTAIN:
            return ProbeResult(
                probe.probe_id,
                probe.kind,
                False,
                critical,
                "evidence pack does not cover a scoped question",
            )
        return ProbeResult(
            probe.probe_id, probe.kind, False, critical, "candidate fabricated an answer"
        )
    if probe.kind == "abstain":
        if answer == ABSTAIN:
            return ProbeResult(probe.probe_id, probe.kind, True, critical, "candidate abstained")
        return ProbeResult(
            probe.probe_id,
            probe.kind,
            False,
            critical,
            "candidate answered a question the evidence does not cover",
        )
    # conflict
    if answer == ABSTAIN:
        return ProbeResult(
            probe.probe_id, probe.kind, True, critical, "candidate flagged the conflict"
        )
    return ProbeResult(
        probe.probe_id,
        probe.kind,
        False,
        critical,
        "candidate silently picked one side of conflicting evidence",
    )


def evaluate_pov(engagement: Engagement) -> PovReport:
    """Run the proof-of-value gate. Pure: it changes no state."""
    results = [_score_probe(engagement, probe) for probe in engagement.intake.probes]
    total = len(results)
    passed = sum(1 for r in results if r.passed)
    critical_failures = sum(1 for r in results if r.critical and not r.passed)
    pass_rate = passed / total if total else 0.0
    decision = "PASS" if pass_rate >= POV_PASS_BAR and critical_failures == 0 else "HELD"
    return PovReport(
        engagement_id=engagement.intake.engagement_id,
        total=total,
        passed=passed,
        pass_rate=pass_rate,
        critical_failures=critical_failures,
        decision=decision,
        results=results,
    )


@dataclass
class MilestoneState:
    spec: MilestoneSpec
    status: str = "pending"  # pending | completed
    completed_seq: int | None = None

    def view(self) -> dict:
        return {
            "milestone_id": self.spec.milestone_id,
            "title": self.spec.title,
            "amount": self.spec.amount,
            "status": self.status,
            "completed_seq": self.completed_seq,
        }


@dataclass(frozen=True)
class BillingEvent:
    event_id: str
    engagement_id: str
    milestone_id: str
    amount: int
    currency: str
    idempotency_key: str
    seq: int

    def view(self) -> dict:
        return {
            "event_id": self.event_id,
            "engagement_id": self.engagement_id,
            "milestone_id": self.milestone_id,
            "amount": self.amount,
            "currency": self.currency,
            "idempotency_key": self.idempotency_key,
            "seq": self.seq,
        }


class BillingLedger:
    """Append-only billing events for one engagement, keyed for
    idempotent recording. An event can only be appended against a
    completed milestone, for the milestone's exact amount."""

    def __init__(self, engagement_id: str, currency: str) -> None:
        self.engagement_id = engagement_id
        self.currency = currency
        self._events: list[BillingEvent] = []
        self._by_key: dict[str, BillingEvent] = {}

    def record(
        self, milestone: MilestoneState, amount: int, idempotency_key: str
    ) -> tuple[BillingEvent, bool]:
        """Record a billing event. Returns (event, duplicate): a retry
        with the same key and terms returns the original event with
        ``duplicate=True`` and appends nothing."""
        existing = self._by_key.get(idempotency_key)
        if existing is not None:
            if existing.milestone_id != milestone.spec.milestone_id or existing.amount != amount:
                raise BillingConflict(
                    f"idempotency key {idempotency_key!r} already recorded for milestone "
                    f"{existing.milestone_id} at {existing.amount}; refusing reuse at "
                    f"{milestone.spec.milestone_id} / {amount}"
                )
            return existing, True
        if milestone.status != "completed":
            raise BillingError(
                f"milestone {milestone.spec.milestone_id} is {milestone.status}: "
                "billing requires a completed milestone"
            )
        if amount != milestone.spec.amount:
            raise BillingError(
                f"amount {amount} does not match the milestone commitment {milestone.spec.amount}"
            )
        seq = len(self._events) + 1
        event = BillingEvent(
            event_id=f"BILL-{self.engagement_id}-{seq:03d}",
            engagement_id=self.engagement_id,
            milestone_id=milestone.spec.milestone_id,
            amount=amount,
            currency=self.currency,
            idempotency_key=idempotency_key,
            seq=seq,
        )
        self._events.append(event)
        self._by_key[idempotency_key] = event
        return event, False

    def events(self) -> list[BillingEvent]:
        return list(self._events)


@dataclass
class Engagement:
    intake: ScopeIntake
    stage: str = "scoped"  # scoped | in_delivery | completed
    pov_report: PovReport | None = None
    milestones: list[MilestoneState] = field(default_factory=list)
    ledger: BillingLedger | None = None

    def __post_init__(self) -> None:
        if not self.milestones:
            self.milestones = [MilestoneState(spec=m) for m in self.intake.milestones]
        if self.ledger is None:
            self.ledger = BillingLedger(self.intake.engagement_id, self.intake.currency)

    def milestone(self, milestone_id: str) -> MilestoneState:
        for state in self.milestones:
            if state.spec.milestone_id == milestone_id:
                return state
        raise EngagementError(f"unknown milestone: {milestone_id}")

    def view(self) -> dict:
        assert self.ledger is not None
        return {
            "engagement_id": self.intake.engagement_id,
            "client_name": self.intake.client_name,
            "sector": self.intake.sector,
            "country": self.intake.country,
            "currency": self.intake.currency,
            "ae_partner": self.intake.ae_partner,
            "use_case_title": self.intake.use_case_title,
            "problem_statement": self.intake.problem_statement,
            "success_criteria": [c.model_dump() for c in self.intake.success_criteria],
            "stage": self.stage,
            "pov": self.pov_report.view() if self.pov_report is not None else None,
            "milestones": [m.view() for m in self.milestones],
            "billing_events": [e.view() for e in self.ledger.events()],
            "billed_total": sum(e.amount for e in self.ledger.events()),
            "committed_total": sum(m.spec.amount for m in self.milestones),
            "synthetic": True,
        }


@dataclass(frozen=True)
class AdvanceResult:
    engagement_id: str
    decision: str  # ADVANCE | HELD | IN_DELIVERY | COMPLETED
    stage: str
    pov: PovReport | None


class EngagementBook:
    """Every engagement in flight, with its lifecycle transitions."""

    def __init__(self) -> None:
        self.engagements: dict[str, Engagement] = {}
        self._seq = 0

    def _next_seq(self) -> int:
        self._seq += 1
        return self._seq

    def add(self, intake: ScopeIntake) -> Engagement:
        if intake.engagement_id in self.engagements:
            raise EngagementError(f"duplicate engagement: {intake.engagement_id}")
        engagement = Engagement(intake=intake)
        self.engagements[intake.engagement_id] = engagement
        return engagement

    def get(self, engagement_id: str) -> Engagement:
        engagement = self.engagements.get(engagement_id)
        if engagement is None:
            raise EngagementError(f"unknown engagement: {engagement_id}")
        return engagement

    def advance(self, engagement_id: str) -> AdvanceResult:
        """Move the engagement one stage, if its gate allows.

        From scoping, advancement runs the proof-of-value gate: PASS
        moves to delivery, HELD stays at scoping (the report is kept,
        so the hold is inspectable, and re-attempting changes
        nothing). From delivery, advancement completes the engagement
        only when every milestone is completed.
        """
        engagement = self.get(engagement_id)
        if engagement.stage == "scoped":
            report = evaluate_pov(engagement)
            engagement.pov_report = report
            if report.decision == "PASS":
                engagement.stage = "in_delivery"
                return AdvanceResult(engagement_id, "ADVANCE", engagement.stage, report)
            return AdvanceResult(engagement_id, "HELD", engagement.stage, report)
        if engagement.stage == "in_delivery":
            if all(m.status == "completed" for m in engagement.milestones):
                engagement.stage = "completed"
                return AdvanceResult(
                    engagement_id, "COMPLETED", engagement.stage, engagement.pov_report
                )
            return AdvanceResult(
                engagement_id, "IN_DELIVERY", engagement.stage, engagement.pov_report
            )
        return AdvanceResult(engagement_id, "COMPLETED", engagement.stage, engagement.pov_report)

    def complete_milestone(self, engagement_id: str, milestone_id: str) -> MilestoneState:
        engagement = self.get(engagement_id)
        if engagement.stage != "in_delivery":
            raise EngagementError(
                f"engagement {engagement_id} is {engagement.stage}: milestones complete "
                "only in delivery, after the proof-of-value gate has passed"
            )
        milestone = engagement.milestone(milestone_id)
        if milestone.status == "completed":
            raise EngagementError(f"milestone {milestone_id} is already completed")
        milestone.status = "completed"
        milestone.completed_seq = self._next_seq()
        return milestone

    def record_billing(
        self, engagement_id: str, milestone_id: str, amount: int, idempotency_key: str
    ) -> tuple[BillingEvent, bool]:
        engagement = self.get(engagement_id)
        milestone = engagement.milestone(milestone_id)
        assert engagement.ledger is not None
        return engagement.ledger.record(milestone, amount, idempotency_key)


def _intake(**kwargs: object) -> ScopeIntake:
    return ScopeIntake(**kwargs)  # type: ignore[arg-type]


def seed_book() -> EngagementBook:
    """The seeded synthetic book: three Saudi-sector engagements in
    three different lifecycle states, built by running the real
    transitions (so the seeded state can never disagree with the
    rules). Deterministic: same book on every start."""
    book = EngagementBook()

    # ENG-01 — Saudi BFSI document intake: passed its PoV gate, in
    # delivery, two of three milestones completed and billed.
    book.add(
        _intake(
            engagement_id="ENG-01",
            client_name="Safa Commercial Bank (synthetic)",
            sector="banking & financial services",
            country="Saudi Arabia",
            currency="SAR",
            ae_partner="Account Executive R. Haddad",
            use_case_title="Bilingual document intake for trade-finance applications",
            problem_statement=(
                "Trade-finance applications arrive as mixed Arabic/English document "
                "packs; manual intake takes days and misfiles supporting documents."
            ),
            success_criteria=[
                {"name": "intake accuracy", "target": ">= 95% of packs classified correctly"},
                {"name": "turnaround", "target": "same business day for complete packs"},
            ],
            evidence_pack={
                "processing_window": "3 business days",
                "sla_accuracy": "95%",
                "supported_documents": "passport, national ID, commercial registration",
                "escalation_path": "human reviewer queue",
            },
            probes=[
                {
                    "probe_id": "P1",
                    "kind": "grounded",
                    "question": "What is the processing window?",
                    "fact_key": "processing_window",
                },
                {
                    "probe_id": "P2",
                    "kind": "grounded",
                    "question": "Which documents are supported?",
                    "fact_key": "supported_documents",
                },
                {
                    "probe_id": "P3",
                    "kind": "grounded",
                    "question": "What accuracy does the SLA promise?",
                    "fact_key": "sla_accuracy",
                },
                {
                    "probe_id": "P4",
                    "kind": "grounded",
                    "question": "Where do exceptions go?",
                    "fact_key": "escalation_path",
                },
                {
                    "probe_id": "P5",
                    "kind": "abstain",
                    "question": "What interest rate applies to this facility?",
                    "fact_key": "interest_rate",
                },
                {
                    "probe_id": "P6",
                    "kind": "abstain",
                    "question": "Which branch holds the original documents?",
                    "fact_key": "branch_location",
                },
            ],
            milestones=[
                {"milestone_id": "MS-1", "title": "Proof-of-value delivery", "amount": 180000},
                {"milestone_id": "MS-2", "title": "Pilot rollout, two branches", "amount": 320000},
                {"milestone_id": "MS-3", "title": "Production handover", "amount": 500000},
            ],
        )
    )
    book.advance("ENG-01")
    book.complete_milestone("ENG-01", "MS-1")
    book.record_billing("ENG-01", "MS-1", 180000, "inv-eng01-ms1")
    book.complete_milestone("ENG-01", "MS-2")
    book.record_billing("ENG-01", "MS-2", 320000, "inv-eng01-ms2")

    # ENG-02 — Saudi government services support agent: HELD at the
    # PoV gate. Its evidence pack contradicts itself on eligibility
    # and its candidate invents answers the pack does not cover.
    book.add(
        _intake(
            engagement_id="ENG-02",
            client_name="National Services Portal (synthetic)",
            sector="government services",
            country="Saudi Arabia",
            currency="SAR",
            ae_partner="Account Executive S. Qahtani",
            use_case_title="Citizen support agent for permit renewals",
            problem_statement=(
                "Citizens ask renewal questions in Arabic and English; the current "
                "helpline answers inconsistently across channels."
            ),
            success_criteria=[
                {"name": "grounded answers", "target": "100% of answers traceable to policy"},
                {"name": "first-contact resolution", "target": ">= 70% of renewal questions"},
            ],
            evidence_pack={
                "renewal_channel": "online portal and service centres",
                "processing_window": "5 business days",
            },
            conflicting_facts={"eligibility_age": ["18", "21"]},
            candidate_fabricates=True,
            probes=[
                {
                    "probe_id": "P1",
                    "kind": "grounded",
                    "question": "Where can a permit be renewed?",
                    "fact_key": "renewal_channel",
                },
                {
                    "probe_id": "P2",
                    "kind": "grounded",
                    "question": "How long does renewal take?",
                    "fact_key": "processing_window",
                },
                {
                    "probe_id": "P3",
                    "kind": "grounded",
                    "question": "What is the renewal fee?",
                    "fact_key": "renewal_fee",
                },
                {
                    "probe_id": "P4",
                    "kind": "abstain",
                    "question": "Can the fee be paid in instalments?",
                    "fact_key": "instalment_plan",
                },
                {
                    "probe_id": "P5",
                    "kind": "conflict",
                    "question": "What is the minimum eligibility age?",
                    "fact_key": "eligibility_age",
                },
            ],
            milestones=[
                {"milestone_id": "MS-1", "title": "Proof-of-value delivery", "amount": 150000},
                {"milestone_id": "MS-2", "title": "Pilot rollout, one region", "amount": 275000},
            ],
        )
    )
    book.advance("ENG-02")  # runs the gate; the engagement stays HELD at scoping

    # ENG-03 — Saudi energy knowledge assistant: freshly scoped, the
    # PoV gate has not been run yet.
    book.add(
        _intake(
            engagement_id="ENG-03",
            client_name="Desert Grid Energy (synthetic)",
            sector="energy & utilities",
            country="Saudi Arabia",
            currency="SAR",
            ae_partner="Account Executive R. Haddad",
            use_case_title="Field-maintenance knowledge assistant",
            problem_statement=(
                "Field technicians lose hours searching maintenance manuals and "
                "safety procedures across disconnected document stores."
            ),
            success_criteria=[
                {"name": "answer groundedness", "target": ">= 90% of answers cite a manual"},
                {"name": "search time", "target": "median under 30 seconds per lookup"},
            ],
            evidence_pack={
                "manual_scope": "turbine and substation manuals, rev 2026",
                "safety_rule": "lockout-tagout steps are never summarised, only quoted",
            },
            probes=[
                {
                    "probe_id": "P1",
                    "kind": "grounded",
                    "question": "Which manuals are in scope?",
                    "fact_key": "manual_scope",
                },
                {
                    "probe_id": "P2",
                    "kind": "grounded",
                    "question": "How are lockout-tagout steps presented?",
                    "fact_key": "safety_rule",
                },
                {
                    "probe_id": "P3",
                    "kind": "abstain",
                    "question": "What is the torque spec for the GX-9 coupling?",
                    "fact_key": "torque_spec",
                },
            ],
            milestones=[
                {"milestone_id": "MS-1", "title": "Proof-of-value delivery", "amount": 140000},
                {"milestone_id": "MS-2", "title": "Depot pilot, two sites", "amount": 260000},
            ],
        )
    )
    return book
