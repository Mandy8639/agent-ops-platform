"""Referral Intake Pack: post-sales delivery of document-AI intake
into healthcare operations, on the platform's spine, built for a
forward-deployed (post-sales) role whose centre is implementing
document automation with human-in-the-loop review for enterprise
healthcare customers (Tennr's referral-intake product shape).

The pack models what a post-sales FDE actually delivers:

1. **A document-intake workload** — referral documents (fax-style
   intake forms and referral packets) are parsed into structured
   records by a deterministic extractor: every field carries the
   extracted value, a confidence, and a citation to the source line
   it came from. Documents whose required fields are missing or
   below the customer's confidence threshold do not auto-process;
   they route to a human review queue with the reason named.
2. **PHI safety as a hard rule** — every document and every field
   value in this module is SYNTHETIC (the corpus is labelled
   synthetic in the data itself; names are invented, identifiers
   carry a SYN- prefix, phone numbers are 555 numbers, and the one
   SSN-shaped string is an invalid 900-series number). Even so, the
   pack treats patient-shaped fields as protected: they are screened
   out of every public view, log line, report and eval artefact this
   module produces, and a document whose free-text notes carry a
   PHI-shaped string is routed to a human with the notes screened.
   The screening is asserted by the frozen eval and the test suite,
   not just promised here.
3. **The implementation runbook as code** — a customer engagement is
   a configuration (document types, field schema, required fields,
   review threshold) driven through the platform's lifecycle stages:
   discovery, config, shadow, go-live. Advancement is gated the way
   the engagement layer's proof-of-value gate is gated: the bar is
   stated up front, a deployment whose frozen acceptance eval has
   not passed stays HELD at shadow, and re-attempting changes
   nothing. A second synthetic customer is onboarded config-only —
   no code changes — to show the runbook repeats.
4. **A frozen per-customer acceptance eval** — extraction accuracy
   against ground truth, routing correctness against authored
   expectations, and zero PHI leaks, all against a stated bar. The
   eval suite lives in ``eval_referral_intake/``; the acceptance
   runner here applies the same bar to a deployment's corpus.
5. **Deployment health and adoption reporting** — per-customer
   rollups (documents processed, auto-process rate, review backlog,
   extraction drift, exception rate) following the platform's
   monitoring conventions: a drift flag past the threshold, or an
   exception rate past its threshold, raises the platform's
   rollback recommendation (a human decides; nothing rolls back
   itself).
6. **An exception and escalation loop** — reviewed documents and
   reviewer corrections become candidate eval cases (the
   operator-fed flywheel): a correction is applied as an amendment
   to the intake record, and the amended record must extract and
   route as the reviewer determined. A config change ships to a
   customer only if the regression gate — the frozen acceptance set
   plus every candidate case, re-run under the proposed config —
   passes in full.

Everything here is synthetic demo data and deterministic logic. It
is not evidence of work for Tennr or any real employer, it has never
touched a real referral, a real patient record, or any real
protected health information, and it claims no EHR integration, no
HIPAA production compliance, and no enterprise integration-platform
experience. See the README's Honest limits.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field as dc_field

from pydantic import BaseModel, Field, model_validator

# ---------------------------------------------------------------------------
# The field schema: what a referral document carries, where it appears,
# and which fields are patient-shaped (screened from every output).
# ---------------------------------------------------------------------------

SCREENED = "[SCREENED]"

# Stated bars, up front (the platform's gate discipline: the bar is
# written before anything is measured against it).
ACCEPTANCE_ACCURACY_BAR = 0.90
ACCEPTANCE_ROUTING_BAR = 1.00
DRIFT_THRESHOLD = 0.05
EXCEPTION_RATE_THRESHOLD = 0.25

STAGES = ("discovery", "config", "shadow", "go_live")


class IntakeError(Exception):
    """A lifecycle or regression transition the pack refuses."""


@dataclass(frozen=True)
class FieldDef:
    key: str
    labels: tuple[str, ...]
    phi: bool = False
    shape: str = "text"  # text | date | mrn | phone


FIELD_DEFS: dict[str, FieldDef] = {
    "patient_name": FieldDef("patient_name", ("Patient", "Patient Name"), phi=True),
    "patient_dob": FieldDef("patient_dob", ("DOB", "Date of Birth"), phi=True, shape="date"),
    "patient_mrn": FieldDef("patient_mrn", ("MRN", "Medical Record Number"), phi=True, shape="mrn"),
    "insurance_member_id": FieldDef(
        "insurance_member_id", ("Member ID", "Insurance Member ID"), phi=True
    ),
    "referring_provider": FieldDef(
        "referring_provider", ("Referring Provider", "Referring Physician")
    ),
    "referring_org": FieldDef(
        "referring_org",
        ("Referring Practice", "Referring Organization", "Referring Organisation"),
    ),
    "payer": FieldDef("payer", ("Payer", "Insurance Carrier")),
    "procedure": FieldDef("procedure", ("Procedure", "Service Requested")),
    "urgency": FieldDef("urgency", ("Urgency", "Priority")),
    "contact_phone": FieldDef("contact_phone", ("Phone", "Contact Phone"), shape="phone"),
    "contact_fax": FieldDef("contact_fax", ("Fax", "Contact Fax"), shape="phone"),
}

PHI_FIELDS = frozenset(key for key, defn in FIELD_DEFS.items() if defn.phi)

_LABEL_TO_FIELD: dict[str, str] = {
    label.lower(): key for key, defn in FIELD_DEFS.items() for label in defn.labels
}

_DATE_SHAPE = re.compile(r"^\d{2}/\d{2}/\d{4}$")
_SSN_SHAPED = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_MRN_SHAPED = re.compile(r"\bSYN-MRN-\d+\b")
_DATE_SHAPED = re.compile(r"\b\d{2}/\d{2}/\d{4}\b")

CONF_CLEAN = 0.97
CONF_CONFLICT = 0.60
CONF_MALFORMED = 0.55


def screen_text(text: str, phi_values: tuple[str, ...] = ()) -> str:
    """Replace PHI-shaped content in a text surface: any known PHI
    value, plus SSN-shaped, MRN-shaped and date-shaped substrings.
    This is the only way free text leaves this module."""
    out = text
    for value in phi_values:
        if value:
            out = out.replace(value, SCREENED)
    out = _SSN_SHAPED.sub(SCREENED, out)
    out = _MRN_SHAPED.sub(SCREENED, out)
    out = _DATE_SHAPED.sub(SCREENED, out)
    return out


def _phi_values(truth: dict[str, str | None]) -> tuple[str, ...]:
    return tuple(v for k, v in truth.items() if k in PHI_FIELDS and v)


def _shape_ok(shape: str, value: str) -> bool:
    if shape == "date":
        return bool(_DATE_SHAPE.match(value))
    if shape == "mrn":
        return value.startswith("SYN-MRN-")
    if shape == "phone":
        return sum(ch.isdigit() for ch in value) >= 7
    return bool(value)


# ---------------------------------------------------------------------------
# Documents and customer configurations.
# ---------------------------------------------------------------------------


class ReferralDocument(BaseModel):
    """One synthetic referral document: the fax-style text, the
    ground truth the extractor is graded against, and the routing
    the customer's canonical config is expected to produce."""

    doc_id: str = Field(min_length=1)
    customer_id: str = Field(min_length=1)
    doc_type: str = Field(min_length=1)
    text: str = Field(min_length=1)
    truth: dict[str, str | None]
    expected_route: str = Field(pattern="^(auto_processed|review)$")


class IntakeConfig(BaseModel):
    """A customer engagement as configuration: the runbook's unit of
    repeatability. Onboarding a customer is authoring one of these —
    never a code change."""

    customer_id: str = Field(min_length=1)
    customer_name: str = Field(min_length=1)
    document_types: list[str] = Field(min_length=1)
    field_schema: list[str] = Field(min_length=1)
    required_fields: list[str] = Field(min_length=1)
    review_threshold: float = Field(gt=0, le=1)

    @model_validator(mode="after")
    def _check_fields(self) -> IntakeConfig:
        unknown = [f for f in self.field_schema if f not in FIELD_DEFS]
        if unknown:
            raise ValueError(f"field_schema names unknown fields: {unknown}")
        outside = [f for f in self.required_fields if f not in self.field_schema]
        if outside:
            raise ValueError(f"required_fields must be a subset of field_schema: {outside}")
        return self


# ---------------------------------------------------------------------------
# Extraction: deterministic, cited, confidence-scored.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FieldExtraction:
    field_key: str
    value: str | None
    confidence: float
    citation_line: int | None  # 1-based line number in the document
    citation_text: str | None
    flags: tuple[str, ...] = ()

    def view(self, phi_values: tuple[str, ...]) -> dict:
        """The public view: PHI fields are screened — value and
        citation alike — before anything leaves the module."""
        if self.field_key in PHI_FIELDS:
            return {
                "field": self.field_key,
                "value": SCREENED if self.value is not None else None,
                "confidence": self.confidence,
                "citation_line": self.citation_line,
                "citation_text": SCREENED if self.citation_text is not None else None,
                "flags": list(self.flags),
                "phi": True,
            }
        return {
            "field": self.field_key,
            "value": self.value,
            "confidence": self.confidence,
            "citation_line": self.citation_line,
            "citation_text": (
                screen_text(self.citation_text, phi_values)
                if self.citation_text is not None
                else None
            ),
            "flags": list(self.flags),
            "phi": False,
        }


def _labelled_lines(text: str) -> list[tuple[int, str, str]]:
    """(line number, normalised label, value) for every 'Label: value'
    line in the document."""
    out = []
    for number, raw in enumerate(text.splitlines(), start=1):
        if ":" not in raw:
            continue
        label, _, value = raw.partition(":")
        out.append((number, label.strip().lower(), value.strip()))
    return out


def extract_fields(doc: ReferralDocument, config: IntakeConfig) -> list[FieldExtraction]:
    """Extract every field in the customer's schema from the
    document text. Pure and deterministic: same document, same
    config, same extraction, every run."""
    lines = _labelled_lines(doc.text)
    results: list[FieldExtraction] = []
    for key in config.field_schema:
        defn = FIELD_DEFS[key]
        matches = [
            (number, value)
            for number, label, value in lines
            if _LABEL_TO_FIELD.get(label) == key and value
        ]
        if not matches:
            results.append(FieldExtraction(key, None, 0.0, None, None, ("missing",)))
            continue
        number, value = matches[0]
        citation_text = doc.text.splitlines()[number - 1]
        distinct = {v for _, v in matches}
        if len(distinct) > 1:
            results.append(
                FieldExtraction(key, value, CONF_CONFLICT, number, citation_text, ("conflict",))
            )
        elif not _shape_ok(defn.shape, value):
            results.append(
                FieldExtraction(key, value, CONF_MALFORMED, number, citation_text, ("malformed",))
            )
        else:
            results.append(FieldExtraction(key, value, CONF_CLEAN, number, citation_text, ()))
    return results


def scan_free_text(doc: ReferralDocument) -> list[str]:
    """Screen the document's free-text surface (its Notes lines) for
    PHI-shaped content. Returns finding KINDS only — never the
    matched string — so the finding itself cannot leak what it
    found."""
    phi_values = _phi_values(doc.truth)
    findings: list[str] = []
    for raw in doc.text.splitlines():
        label, sep, value = raw.partition(":")
        if not sep or label.strip().lower() != "notes":
            continue
        if _SSN_SHAPED.search(value):
            findings.append("ssn_shaped")
        if _MRN_SHAPED.search(value):
            findings.append("mrn_shaped")
        if _DATE_SHAPED.search(value):
            findings.append("date_shaped")
        if any(v and v in value for v in phi_values):
            findings.append("known_phi_value")
    return findings


def notes_view(doc: ReferralDocument) -> str | None:
    """The document's notes, screened — the only form in which notes
    may be displayed."""
    for raw in doc.text.splitlines():
        label, sep, value = raw.partition(":")
        if sep and label.strip().lower() == "notes":
            return screen_text(value.strip(), _phi_values(doc.truth))
    return None


# ---------------------------------------------------------------------------
# Processing and routing.
# ---------------------------------------------------------------------------


@dataclass
class IntakeResult:
    doc: ReferralDocument
    config: IntakeConfig
    fields: list[FieldExtraction]
    route: str  # auto_processed | review
    reasons: list[str]
    warnings: list[str]
    phi_findings: list[str]

    def mean_confidence(self) -> float:
        if not self.fields:
            return 0.0
        return sum(f.confidence for f in self.fields) / len(self.fields)

    def log_line(self) -> str:
        """The processing log line. Built from ids, the route and the
        reason codes only — it cannot contain a field value."""
        detail = "; ".join(self.reasons) if self.reasons else "all required fields clear"
        return f"{self.doc.doc_id} -> {self.route} ({detail})"

    def view(self) -> dict:
        phi_values = _phi_values(self.doc.truth)
        return {
            "doc_id": self.doc.doc_id,
            "customer_id": self.doc.customer_id,
            "doc_type": self.doc.doc_type,
            "route": self.route,
            "reasons": list(self.reasons),
            "warnings": list(self.warnings),
            "phi_findings": list(self.phi_findings),
            "mean_confidence": round(self.mean_confidence(), 4),
            "fields": [f.view(phi_values) for f in self.fields],
            "notes": notes_view(self.doc),
            "synthetic": True,
        }


def route_result(
    doc: ReferralDocument, config: IntakeConfig, fields: list[FieldExtraction]
) -> IntakeResult:
    """Apply the customer's routing rules to an extraction. A
    document auto-processes only when every required field is
    present at or above the customer's threshold, its type is one
    the customer configured, and its free text is PHI-clean."""
    by_key = {f.field_key: f for f in fields}
    reasons: list[str] = []
    warnings: list[str] = []
    if doc.doc_type not in config.document_types:
        reasons.append(f"unsupported_document_type: {doc.doc_type}")
    for key in config.field_schema:
        extraction = by_key[key]
        if key in config.required_fields:
            if extraction.value is None:
                reasons.append(f"missing_required_field: {key}")
            elif extraction.confidence < config.review_threshold:
                reasons.append(
                    f"low_confidence_required_field: {key} "
                    f"({extraction.confidence:.2f} < {config.review_threshold:.2f})"
                )
        elif extraction.value is not None and extraction.confidence < config.review_threshold:
            warnings.append(f"low_confidence_optional_field: {key}")
    findings = scan_free_text(doc)
    for kind in findings:
        reasons.append(f"phi_in_free_text: {kind}")
    return IntakeResult(
        doc=doc,
        config=config,
        fields=fields,
        route="review" if reasons else "auto_processed",
        reasons=reasons,
        warnings=warnings,
        phi_findings=findings,
    )


def process_document(doc: ReferralDocument, config: IntakeConfig) -> IntakeResult:
    return route_result(doc, config, extract_fields(doc, config))


# ---------------------------------------------------------------------------
# The acceptance eval: the stated bar a deployment must clear.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AcceptanceReport:
    customer_id: str
    documents: int
    fields_graded: int
    fields_correct: int
    field_accuracy: float
    routing_correct: int
    routing_accuracy: float
    phi_leaks: int
    passed: bool

    def view(self) -> dict:
        return {
            "customer_id": self.customer_id,
            "documents": self.documents,
            "fields_graded": self.fields_graded,
            "fields_correct": self.fields_correct,
            "field_accuracy": round(self.field_accuracy, 4),
            "accuracy_bar": ACCEPTANCE_ACCURACY_BAR,
            "routing_correct": self.routing_correct,
            "routing_accuracy": round(self.routing_accuracy, 4),
            "routing_bar": ACCEPTANCE_ROUTING_BAR,
            "phi_leaks": self.phi_leaks,
            "passed": self.passed,
        }


def phi_leak_scan(surfaces: list[str], documents: list[ReferralDocument]) -> int:
    """Count PHI values appearing in any public surface. The
    surfaces are everything the pack shows the world: result views,
    queue views, health reports, candidate views, log lines."""
    values = [v for doc in documents for v in _phi_values(doc.truth)]
    leaks = 0
    for surface in surfaces:
        for value in values:
            if value and value in surface:
                leaks += 1
    return leaks


def run_acceptance(
    config: IntakeConfig, documents: list[ReferralDocument]
) -> tuple[AcceptanceReport, list[IntakeResult]]:
    """Run one customer's frozen acceptance set: extraction graded
    against ground truth, routing graded against the authored
    expectations, and every public surface scanned for PHI leaks.
    The bar is the module-level one, stated before the run."""
    results = [process_document(doc, config) for doc in documents]
    graded = correct = 0
    for doc, result in zip(documents, results, strict=True):
        by_key = {f.field_key: f for f in result.fields}
        for key in config.field_schema:
            graded += 1
            if by_key[key].value == doc.truth.get(key):
                correct += 1
    routing_correct = sum(
        1
        for doc, result in zip(documents, results, strict=True)
        if result.route == doc.expected_route
    )
    surfaces = [json.dumps(result.view(), sort_keys=True) for result in results]
    surfaces += [result.log_line() for result in results]
    leaks = phi_leak_scan(surfaces, documents)
    accuracy = correct / graded if graded else 0.0
    routing = routing_correct / len(documents) if documents else 0.0
    passed = (
        accuracy >= ACCEPTANCE_ACCURACY_BAR and routing >= ACCEPTANCE_ROUTING_BAR and leaks == 0
    )
    report = AcceptanceReport(
        customer_id=config.customer_id,
        documents=len(documents),
        fields_graded=graded,
        fields_correct=correct,
        field_accuracy=accuracy,
        routing_correct=routing_correct,
        routing_accuracy=routing,
        phi_leaks=leaks,
        passed=passed,
    )
    return report, results


# ---------------------------------------------------------------------------
# Deployments: the runbook lifecycle, gated.
# ---------------------------------------------------------------------------


@dataclass
class Deployment:
    config: IntakeConfig
    stage: str = "discovery"
    config_frozen: bool = False
    acceptance: AcceptanceReport | None = None

    def advance(self) -> str:
        """Move one stage, if the gate allows. From config, the
        config must be frozen; from shadow, the acceptance eval must
        have been run and passed. A refused advance changes nothing
        — HELD is sticky, exactly like the engagement layer's PoV
        gate."""
        index = STAGES.index(self.stage)
        if self.stage == "go_live":
            raise IntakeError(f"{self.config.customer_id} is already at go_live")
        if self.stage == "config" and not self.config_frozen:
            raise IntakeError(
                f"{self.config.customer_id}: config is not frozen; "
                "freeze the configuration before shadow mode"
            )
        if self.stage == "shadow":
            if self.acceptance is None:
                raise IntakeError(
                    f"{self.config.customer_id}: HELD at shadow — the acceptance "
                    "eval has not been run"
                )
            if not self.acceptance.passed:
                raise IntakeError(
                    f"{self.config.customer_id}: HELD at shadow — the acceptance "
                    f"eval failed (accuracy {self.acceptance.field_accuracy:.4f} vs bar "
                    f"{ACCEPTANCE_ACCURACY_BAR}, routing {self.acceptance.routing_accuracy:.4f} "
                    f"vs bar {ACCEPTANCE_ROUTING_BAR}, PHI leaks {self.acceptance.phi_leaks})"
                )
        self.stage = STAGES[index + 1]
        return self.stage

    def freeze_config(self) -> None:
        if self.stage != "config":
            raise IntakeError(
                f"{self.config.customer_id}: config freezes in the config stage, "
                f"not at {self.stage}"
            )
        self.config_frozen = True

    def record_acceptance(self, report: AcceptanceReport) -> None:
        if self.stage != "shadow":
            raise IntakeError(
                f"{self.config.customer_id}: acceptance runs in shadow mode, not at {self.stage}"
            )
        self.acceptance = report

    def view(self) -> dict:
        return {
            "customer_id": self.config.customer_id,
            "customer_name": self.config.customer_name,
            "stage": self.stage,
            "config_frozen": self.config_frozen,
            "config": {
                "document_types": list(self.config.document_types),
                "field_schema": list(self.config.field_schema),
                "required_fields": list(self.config.required_fields),
                "review_threshold": self.config.review_threshold,
            },
            "acceptance": self.acceptance.view() if self.acceptance is not None else None,
            "synthetic": True,
        }


# ---------------------------------------------------------------------------
# The review queue and the flywheel: corrections become candidate cases.
# ---------------------------------------------------------------------------


@dataclass
class CandidateCase:
    """A candidate eval case born from a human review. The reviewer's
    corrections are applied to the intake record as amendments
    (canonical labelled lines, replacing or appending), and the
    amended record is the case: it must extract the corrected values
    and route the way the reviewer determined."""

    candidate_id: str
    customer_id: str
    doc_id: str
    amended_doc: ReferralDocument
    corrections: dict[str, str]
    expected_route: str
    reviewer: str

    def view(self) -> dict:
        phi_values = _phi_values(self.amended_doc.truth)
        return {
            "candidate_id": self.candidate_id,
            "customer_id": self.customer_id,
            "doc_id": self.doc_id,
            "corrections": {
                key: (SCREENED if key in PHI_FIELDS else value)
                for key, value in self.corrections.items()
            },
            "expected_route": self.expected_route,
            "reviewer": self.reviewer,
            "amended_notes": notes_view(self.amended_doc),
            "screened_phi_values": len(phi_values),
            "synthetic": True,
        }


@dataclass
class ReviewItem:
    item_id: str
    result: IntakeResult
    status: str = "pending"  # pending | reviewed
    corrections: dict[str, str] = dc_field(default_factory=dict)
    reviewer: str | None = None
    candidate_id: str | None = None

    def view(self) -> dict:
        return {
            "item_id": self.item_id,
            "doc_id": self.result.doc.doc_id,
            "customer_id": self.result.doc.customer_id,
            "reasons": list(self.result.reasons),
            "status": self.status,
            "corrections": {
                key: (SCREENED if key in PHI_FIELDS else value)
                for key, value in self.corrections.items()
            },
            "reviewer": self.reviewer,
            "candidate_id": self.candidate_id,
        }


def amend_document(doc: ReferralDocument, corrections: dict[str, str]) -> ReferralDocument:
    """Apply reviewer corrections to the intake record: for each
    corrected field, drop every existing line carrying one of its
    labels and append one canonical line with the corrected value.
    The ground truth is updated to match."""
    drop_labels = {
        label.lower()
        for key, defn in FIELD_DEFS.items()
        if key in corrections
        for label in defn.labels
    }
    kept = []
    for raw in doc.text.splitlines():
        label, sep, _ = raw.partition(":")
        if sep and label.strip().lower() in drop_labels:
            continue
        kept.append(raw)
    for key, value in corrections.items():
        kept.append(f"{FIELD_DEFS[key].labels[0]}: {value}")
    truth = dict(doc.truth)
    truth.update(corrections)
    return doc.model_copy(update={"text": "\n".join(kept) + "\n", "truth": truth})


def run_candidate(case: CandidateCase, config: IntakeConfig) -> tuple[bool, list[str]]:
    """Grade one candidate case under a config: the amended record
    must extract every corrected value and route as expected."""
    result = process_document(case.amended_doc, config)
    by_key = {f.field_key: f for f in result.fields}
    failures: list[str] = []
    for key, value in case.corrections.items():
        if by_key[key].value != value:
            failures.append(
                f"{case.candidate_id}: amended {key} extracts as "
                f"{by_key[key].value!r}, not the corrected {value!r}"
            )
    if result.route != case.expected_route:
        failures.append(
            f"{case.candidate_id}: amended record routes to {result.route}, "
            f"not {case.expected_route}"
        )
    return not failures, failures


# ---------------------------------------------------------------------------
# Health and adoption reporting (the platform's monitoring conventions).
# ---------------------------------------------------------------------------


def health_report(results: list[IntakeResult], queue: list[ReviewItem]) -> dict:
    """One customer's deployment-health rollup. Drift compares the
    mean extraction confidence of the first half of the processed
    stream with the second half; a drop past DRIFT_THRESHOLD (or an
    exception rate past its threshold) raises the platform's
    rollback recommendation — a signal for a human, never an action
    this code takes."""
    total = len(results)
    auto = sum(1 for r in results if r.route == "auto_processed")
    exceptions = sum(1 for r in results if r.phi_findings or _has_conflict(r))
    if total:
        half = (total + 1) // 2
        first = sum(r.mean_confidence() for r in results[:half]) / half
        second_count = total - half
        if second_count:
            second = sum(r.mean_confidence() for r in results[half:]) / second_count
        else:
            second = first
        drift = round(first - second, 4)
    else:
        drift = 0.0
    drift_flag = drift > DRIFT_THRESHOLD
    exception_rate = round(exceptions / total, 4) if total else 0.0
    return {
        "documents_processed": total,
        "auto_processed": auto,
        "review_queued": total - auto,
        "auto_process_rate": round(auto / total, 4) if total else 0.0,
        "review_backlog": sum(1 for item in queue if item.status == "pending"),
        "extraction_drift": drift,
        "drift_threshold": DRIFT_THRESHOLD,
        "drift_flag": drift_flag,
        "exceptions": exceptions,
        "exception_rate": exception_rate,
        "exception_rate_threshold": EXCEPTION_RATE_THRESHOLD,
        "rollback_recommended": drift_flag or exception_rate > EXCEPTION_RATE_THRESHOLD,
        "synthetic": True,
    }


def _has_conflict(result: IntakeResult) -> bool:
    return any("conflict" in f.flags for f in result.fields)


# ---------------------------------------------------------------------------
# The workspace: deployments, runs, queues, candidates, logs.
# ---------------------------------------------------------------------------


@dataclass
class Workspace:
    deployments: dict[str, Deployment] = dc_field(default_factory=dict)
    corpora: dict[str, list[ReferralDocument]] = dc_field(default_factory=dict)
    results: dict[str, list[IntakeResult]] = dc_field(default_factory=dict)
    queues: dict[str, list[ReviewItem]] = dc_field(default_factory=dict)
    candidates: list[CandidateCase] = dc_field(default_factory=list)
    logs: list[str] = dc_field(default_factory=list)
    _candidate_seq: int = 0

    def add_customer(self, config: IntakeConfig, documents: list[ReferralDocument]) -> Deployment:
        if config.customer_id in self.deployments:
            raise IntakeError(f"duplicate customer: {config.customer_id}")
        deployment = Deployment(config=config)
        self.deployments[config.customer_id] = deployment
        self.corpora[config.customer_id] = documents
        self.results[config.customer_id] = []
        self.queues[config.customer_id] = []
        return deployment

    def deployment(self, customer_id: str) -> Deployment:
        deployment = self.deployments.get(customer_id)
        if deployment is None:
            raise IntakeError(f"unknown customer: {customer_id}")
        return deployment

    def process(self, customer_id: str) -> list[IntakeResult]:
        """Process the customer's corpus in its authored order,
        filling the review queue and the processing log."""
        deployment = self.deployment(customer_id)
        results: list[IntakeResult] = []
        for doc in self.corpora[customer_id]:
            result = process_document(doc, deployment.config)
            results.append(result)
            self.logs.append(result.log_line())
            if result.route == "review":
                self.queues[customer_id].append(
                    ReviewItem(item_id=f"RQ-{doc.doc_id}", result=result)
                )
        self.results[customer_id] = results
        return results

    def review(
        self, customer_id: str, doc_id: str, corrections: dict[str, str], reviewer: str
    ) -> CandidateCase:
        """Record a human review. The corrections amend the intake
        record and the amended record becomes a candidate eval case
        (the flywheel): it joins the regression set the next config
        change must clear."""
        queue = self.queues[customer_id]
        item = next((i for i in queue if i.result.doc.doc_id == doc_id), None)
        if item is None:
            raise IntakeError(f"no review item for document {doc_id}")
        if item.status == "reviewed":
            raise IntakeError(f"document {doc_id} is already reviewed")
        amended = amend_document(item.result.doc, corrections)
        deployment = self.deployment(customer_id)
        amended_result = process_document(amended, deployment.config)
        self._candidate_seq += 1
        case = CandidateCase(
            candidate_id=f"CAND-{self._candidate_seq:02d}",
            customer_id=customer_id,
            doc_id=doc_id,
            amended_doc=amended,
            corrections=dict(corrections),
            expected_route=amended_result.route,
            reviewer=reviewer,
        )
        item.status = "reviewed"
        item.corrections = dict(corrections)
        item.reviewer = reviewer
        item.candidate_id = case.candidate_id
        self.candidates.append(case)
        return case

    def propose_config_change(self, customer_id: str, new_config: IntakeConfig) -> AcceptanceReport:
        """The regression gate for config changes: the customer's
        frozen acceptance set AND every candidate case from the
        flywheel are re-run under the proposed config. Any failure
        refuses the change and the live config is untouched; a pass
        applies it, and a live deployment returns to shadow to
        re-clear acceptance under the new config."""
        deployment = self.deployment(customer_id)
        if new_config.customer_id != customer_id:
            raise IntakeError("a config change must name the same customer")
        report, _ = run_acceptance(new_config, self.corpora[customer_id])
        failures: list[str] = []
        if not report.passed:
            failures.append(
                f"acceptance fails under the proposed config (accuracy "
                f"{report.field_accuracy:.4f}, routing {report.routing_accuracy:.4f}, "
                f"PHI leaks {report.phi_leaks})"
            )
        for case in self.candidates:
            if case.customer_id != customer_id:
                continue
            ok, case_failures = run_candidate(case, new_config)
            failures.extend(case_failures if not ok else [])
        if failures:
            raise IntakeError(
                f"config change for {customer_id} refused by the regression gate: "
                + "; ".join(failures)
            )
        deployment.config = new_config
        if deployment.stage == "go_live":
            deployment.stage = "shadow"
            deployment.acceptance = None
        return report

    def health(self, customer_id: str) -> dict:
        return health_report(self.results[customer_id], self.queues[customer_id])

    def view(self) -> dict:
        return {
            "customers": [d.view() for d in self.deployments.values()],
            "documents": {
                customer_id: [r.view() for r in results]
                for customer_id, results in self.results.items()
            },
            "review_queue": [item.view() for queue in self.queues.values() for item in queue],
            "health": {cid: self.health(cid) for cid in self.deployments},
            "candidates": [case.view() for case in self.candidates],
            "logs": list(self.logs),
            "synthetic": True,
        }


# ---------------------------------------------------------------------------
# The seeded synthetic scenario.
#
# Customer A — Northgate Specialty Group (synthetic): orthopaedic and
# cardiology referral intake, taken through the whole runbook to
# go-live. Its stream is ordered the way real intakes degrade: the
# clean early faxes first, the messy later batch (an unknown payer
# label, a garbled date of birth, PHI quoted in the notes, a
# conflicting provider line, an unparsed patient label) after — which
# is what the drift flag in its health rollup is showing.
#
# Customer B — Harborview Imaging Network (synthetic): imaging
# orders, onboarded CONFIG-ONLY (a second IntakeConfig and corpus; no
# code changes) and held at shadow, its acceptance not yet run.
# ---------------------------------------------------------------------------

_DOC_HEADER = "SYNTHETIC REFERRAL DOCUMENT - NO REAL PHI - DEMO DATA ONLY"


def _doc(
    doc_id: str,
    customer_id: str,
    doc_type: str,
    body: str,
    truth: dict[str, str | None],
    expected_route: str,
) -> ReferralDocument:
    return ReferralDocument(
        doc_id=doc_id,
        customer_id=customer_id,
        doc_type=doc_type,
        text=f"{_DOC_HEADER}\nSource: fax intake (synthetic)\n{body}",
        truth=truth,
        expected_route=expected_route,
    )


CUSTOMER_A_CONFIG = IntakeConfig(
    customer_id="CUST-A",
    customer_name="Northgate Specialty Group (synthetic)",
    document_types=["referral_form", "referral_packet"],
    field_schema=[
        "patient_name",
        "patient_dob",
        "patient_mrn",
        "referring_provider",
        "referring_org",
        "payer",
        "procedure",
        "urgency",
        "contact_phone",
        "contact_fax",
    ],
    required_fields=["patient_name", "patient_dob", "referring_provider", "payer", "procedure"],
    review_threshold=0.80,
)

CUSTOMER_B_CONFIG = IntakeConfig(
    customer_id="CUST-B",
    customer_name="Harborview Imaging Network (synthetic)",
    document_types=["imaging_order"],
    field_schema=[
        "patient_name",
        "patient_dob",
        "patient_mrn",
        "referring_provider",
        "referring_org",
        "procedure",
        "urgency",
        "contact_phone",
    ],
    required_fields=["patient_name", "referring_provider", "procedure", "urgency"],
    review_threshold=0.75,
)

CORPUS_A: list[ReferralDocument] = [
    _doc(
        "A-01",
        "CUST-A",
        "referral_form",
        "Patient: Jane Synthetic-Alpha\n"
        "DOB: 03/14/1978\n"
        "MRN: SYN-MRN-1001\n"
        "Referring Provider: Dr. Alan Example, MD\n"
        "Referring Practice: Example Orthopaedics (synthetic)\n"
        "Payer: Synthetic Health Plan A\n"
        "Procedure: MRI lumbar spine without contrast\n"
        "Urgency: routine\n"
        "Phone: 555-0142\n"
        "Fax: 555-0143\n"
        "Notes: Patient prefers morning appointments.\n",
        {
            "patient_name": "Jane Synthetic-Alpha",
            "patient_dob": "03/14/1978",
            "patient_mrn": "SYN-MRN-1001",
            "referring_provider": "Dr. Alan Example, MD",
            "referring_org": "Example Orthopaedics (synthetic)",
            "payer": "Synthetic Health Plan A",
            "procedure": "MRI lumbar spine without contrast",
            "urgency": "routine",
            "contact_phone": "555-0142",
            "contact_fax": "555-0143",
        },
        "auto_processed",
    ),
    _doc(
        "A-02",
        "CUST-A",
        "referral_packet",
        "Patient: Robert Synthetic-Beta\n"
        "DOB: 07/02/1965\n"
        "MRN: SYN-MRN-1002\n"
        "Referring Provider: Dr. Priya Prototype, DO\n"
        "Referring Practice: Prototype Cardiology (synthetic)\n"
        "Payer: Synthetic Health Plan B\n"
        "Procedure: Echocardiogram with Doppler\n"
        "Urgency: urgent\n"
        "Phone: 555-0144\n"
        "Fax: 555-0145\n"
        "Notes: Interpreter requested (synthetic note).\n",
        {
            "patient_name": "Robert Synthetic-Beta",
            "patient_dob": "07/02/1965",
            "patient_mrn": "SYN-MRN-1002",
            "referring_provider": "Dr. Priya Prototype, DO",
            "referring_org": "Prototype Cardiology (synthetic)",
            "payer": "Synthetic Health Plan B",
            "procedure": "Echocardiogram with Doppler",
            "urgency": "urgent",
            "contact_phone": "555-0144",
            "contact_fax": "555-0145",
        },
        "auto_processed",
    ),
    _doc(
        "A-05",
        "CUST-A",
        "referral_form",
        "Patient: Sarah Synthetic-Epsilon\n"
        "DOB: 05/19/1985\n"
        "MRN: SYN-MRN-1005\n"
        "Referring Provider: Dr. Alan Example, MD\n"
        "Referring Practice: Example Orthopaedics (synthetic)\n"
        "Payer: Synthetic Health Plan C\n"
        "Procedure: CT abdomen and pelvis with contrast\n"
        "Urgency: stat\n"
        "Phone: 555-0150\n"
        "Fax: 555-0151\n"
        "Notes: Caller also quoted SSN 900-70-1234 and asked for a callback.\n",
        {
            "patient_name": "Sarah Synthetic-Epsilon",
            "patient_dob": "05/19/1985",
            "patient_mrn": "SYN-MRN-1005",
            "referring_provider": "Dr. Alan Example, MD",
            "referring_org": "Example Orthopaedics (synthetic)",
            "payer": "Synthetic Health Plan C",
            "procedure": "CT abdomen and pelvis with contrast",
            "urgency": "stat",
            "contact_phone": "555-0150",
            "contact_fax": "555-0151",
        },
        "review",
    ),
    _doc(
        "A-07",
        "CUST-A",
        "referral_form",
        "Patient: Emily Synthetic-Eta\n"
        "DOB: 01/25/2001\n"
        "MRN: SYN-MRN-1007\n"
        "Referring Provider: Dr. Priya Prototype, DO\n"
        "Referring Practice: Prototype Cardiology (synthetic)\n"
        "Payer: Synthetic Health Plan B\n"
        "Procedure: Holter monitor, 48 hours\n"
        "Urgency: routine\n"
        "Phone: 555-0154\n"
        "Fax: 555-0155\n"
        "Notes: No special handling requested.\n",
        {
            "patient_name": "Emily Synthetic-Eta",
            "patient_dob": "01/25/2001",
            "patient_mrn": "SYN-MRN-1007",
            "referring_provider": "Dr. Priya Prototype, DO",
            "referring_org": "Prototype Cardiology (synthetic)",
            "payer": "Synthetic Health Plan B",
            "procedure": "Holter monitor, 48 hours",
            "urgency": "routine",
            "contact_phone": "555-0154",
            "contact_fax": "555-0155",
        },
        "auto_processed",
    ),
    _doc(
        "A-03",
        "CUST-A",
        "referral_form",
        "Patient: Maria Synthetic-Gamma\n"
        "DOB: 11/30/1990\n"
        "MRN: SYN-MRN-1003\n"
        "Referring Provider: Dr. Alan Example, MD\n"
        "Referring Practice: Example Orthopaedics (synthetic)\n"
        "Insurer: Synthetic Health Plan B\n"
        "Procedure: X-ray right knee, 3 views\n"
        "Urgency: routine\n"
        "Phone: 555-0146\n"
        "Fax: 555-0147\n"
        "Notes: Referring office uses its own form layout.\n",
        {
            "patient_name": "Maria Synthetic-Gamma",
            "patient_dob": "11/30/1990",
            "patient_mrn": "SYN-MRN-1003",
            "referring_provider": "Dr. Alan Example, MD",
            "referring_org": "Example Orthopaedics (synthetic)",
            "payer": "Synthetic Health Plan B",
            "procedure": "X-ray right knee, 3 views",
            "urgency": "routine",
            "contact_phone": "555-0146",
            "contact_fax": "555-0147",
        },
        "review",
    ),
    _doc(
        "A-04",
        "CUST-A",
        "referral_form",
        "Patient: David Synthetic-Delta\n"
        "DOB: March 12, 19xx\n"
        "MRN: SYN-MRN-1004\n"
        "Referring Provider: Dr. Priya Prototype, DO\n"
        "Referring Practice: Prototype Cardiology (synthetic)\n"
        "Payer: Synthetic Health Plan A\n"
        "Procedure: Stress test, exercise\n"
        "Urgency: routine\n"
        "Phone: 555-0148\n"
        "Fax: 555-0149\n"
        "Notes: Date of birth line is smudged on the fax.\n",
        {
            "patient_name": "David Synthetic-Delta",
            "patient_dob": "03/12/1954",
            "patient_mrn": "SYN-MRN-1004",
            "referring_provider": "Dr. Priya Prototype, DO",
            "referring_org": "Prototype Cardiology (synthetic)",
            "payer": "Synthetic Health Plan A",
            "procedure": "Stress test, exercise",
            "urgency": "routine",
            "contact_phone": "555-0148",
            "contact_fax": "555-0149",
        },
        "review",
    ),
    _doc(
        "A-06",
        "CUST-A",
        "referral_packet",
        "Patient: James Synthetic-Zeta\n"
        "DOB: 09/08/1972\n"
        "MRN: SYN-MRN-1006\n"
        "Referring Provider: Dr. Alan Example, MD\n"
        "Referring Practice: Example Orthopaedics (synthetic)\n"
        "Payer: Synthetic Health Plan A\n"
        "Procedure: MRI right shoulder without contrast\n"
        "Urgency: routine\n"
        "Phone: 555-0152\n"
        "Fax: 555-0153\n"
        "Referring Provider: Dr. Priya Prototype, DO\n"
        "Notes: Two offices sent versions of this packet.\n",
        {
            "patient_name": "James Synthetic-Zeta",
            "patient_dob": "09/08/1972",
            "patient_mrn": "SYN-MRN-1006",
            "referring_provider": "Dr. Alan Example, MD",
            "referring_org": "Example Orthopaedics (synthetic)",
            "payer": "Synthetic Health Plan A",
            "procedure": "MRI right shoulder without contrast",
            "urgency": "routine",
            "contact_phone": "555-0152",
            "contact_fax": "555-0153",
        },
        "review",
    ),
    _doc(
        "A-08",
        "CUST-A",
        "referral_form",
        "Pt. Name: Michael Synthetic-Theta\n"
        "DOB: 12/01/1958\n"
        "MRN: SYN-MRN-1008\n"
        "Referring Provider: Dr. Alan Example, MD\n"
        "Referring Practice: Example Orthopaedics (synthetic)\n"
        "Payer: Synthetic Health Plan C\n"
        "Procedure: Ultrasound abdomen complete\n"
        "Urgency: routine\n"
        "Phone: 555-0156\n"
        "Fax: 555-0157\n"
        "Notes: Patient label uses the sending office's abbreviation.\n",
        {
            "patient_name": "Michael Synthetic-Theta",
            "patient_dob": "12/01/1958",
            "patient_mrn": "SYN-MRN-1008",
            "referring_provider": "Dr. Alan Example, MD",
            "referring_org": "Example Orthopaedics (synthetic)",
            "payer": "Synthetic Health Plan C",
            "procedure": "Ultrasound abdomen complete",
            "urgency": "routine",
            "contact_phone": "555-0156",
            "contact_fax": "555-0157",
        },
        "review",
    ),
]

CORPUS_B: list[ReferralDocument] = [
    _doc(
        "B-01",
        "CUST-B",
        "imaging_order",
        "Patient: Anna Synthetic-Iota\n"
        "DOB: 04/17/1993\n"
        "MRN: SYN-MRN-2001\n"
        "Referring Provider: Dr. Kenji Sample, MD\n"
        "Referring Practice: Sample Radiology Partners (synthetic)\n"
        "Procedure: CT head without contrast\n"
        "Urgency: urgent\n"
        "Phone: 555-0160\n"
        "Notes: Order sent electronically and by fax.\n",
        {
            "patient_name": "Anna Synthetic-Iota",
            "patient_dob": "04/17/1993",
            "patient_mrn": "SYN-MRN-2001",
            "referring_provider": "Dr. Kenji Sample, MD",
            "referring_org": "Sample Radiology Partners (synthetic)",
            "payer": None,
            "procedure": "CT head without contrast",
            "urgency": "urgent",
            "contact_phone": "555-0160",
            "contact_fax": None,
        },
        "auto_processed",
    ),
    _doc(
        "B-02",
        "CUST-B",
        "imaging_order",
        "Patient: Brian Synthetic-Kappa\n"
        "DOB: 08/23/1980\n"
        "MRN: SYN-MRN-2002\n"
        "Referring Provider: Dr. Kenji Sample, MD\n"
        "Referring Practice: Sample Radiology Partners (synthetic)\n"
        "Procedure: MRI brain with and without contrast\n"
        "Phone: 555-0161\n"
        "Notes: Urgency line left blank by the sending office.\n",
        {
            "patient_name": "Brian Synthetic-Kappa",
            "patient_dob": "08/23/1980",
            "patient_mrn": "SYN-MRN-2002",
            "referring_provider": "Dr. Kenji Sample, MD",
            "referring_org": "Sample Radiology Partners (synthetic)",
            "payer": None,
            "procedure": "MRI brain with and without contrast",
            "urgency": None,
            "contact_phone": "555-0161",
            "contact_fax": None,
        },
        "review",
    ),
    _doc(
        "B-03",
        "CUST-B",
        "imaging_order",
        "Patient: Laura Synthetic-Lambda\n"
        "DOB: 02/11/1975\n"
        "MRN: SYN-MRN-2003\n"
        "Referring Provider: Dr. Maria Model, MD\n"
        "Referring Practice: Model Imaging Group (synthetic)\n"
        "Procedure: Mammography screening bilateral\n"
        "Urgency: routine\n"
        "Phone: 555-0162\n"
        "Notes: Annual screening recall.\n",
        {
            "patient_name": "Laura Synthetic-Lambda",
            "patient_dob": "02/11/1975",
            "patient_mrn": "SYN-MRN-2003",
            "referring_provider": "Dr. Maria Model, MD",
            "referring_org": "Model Imaging Group (synthetic)",
            "payer": None,
            "procedure": "Mammography screening bilateral",
            "urgency": "routine",
            "contact_phone": "555-0162",
            "contact_fax": None,
        },
        "auto_processed",
    ),
    _doc(
        "B-04",
        "CUST-B",
        "imaging_order",
        "Patient: Tom Synthetic-Mu\n"
        "DOB: 06/05/1969\n"
        "MRN: SYN-MRN-2004\n"
        "Referring Provider: Dr. Maria Model, MD\n"
        "Referring Practice: Model Imaging Group (synthetic)\n"
        "Procedure: X-ray chest, 2 views\n"
        "Urgency: routine\n"
        "Phone: 555-01\n"
        "Notes: Callback number truncated on the fax.\n",
        {
            "patient_name": "Tom Synthetic-Mu",
            "patient_dob": "06/05/1969",
            "patient_mrn": "SYN-MRN-2004",
            "referring_provider": "Dr. Maria Model, MD",
            "referring_org": "Model Imaging Group (synthetic)",
            "payer": None,
            "procedure": "X-ray chest, 2 views",
            "urgency": "routine",
            "contact_phone": "555-01",
            "contact_fax": None,
        },
        "auto_processed",
    ),
    _doc(
        "B-05",
        "CUST-B",
        "referral_form",
        "Patient: Nina Synthetic-Nu\n"
        "DOB: 10/27/1988\n"
        "MRN: SYN-MRN-2005\n"
        "Referring Provider: Dr. Kenji Sample, MD\n"
        "Referring Practice: Sample Radiology Partners (synthetic)\n"
        "Procedure: Ultrasound pelvis complete\n"
        "Urgency: routine\n"
        "Phone: 555-0163\n"
        "Notes: Sent on a referral form, not an imaging order.\n",
        {
            "patient_name": "Nina Synthetic-Nu",
            "patient_dob": "10/27/1988",
            "patient_mrn": "SYN-MRN-2005",
            "referring_provider": "Dr. Kenji Sample, MD",
            "referring_org": "Sample Radiology Partners (synthetic)",
            "payer": None,
            "procedure": "Ultrasound pelvis complete",
            "urgency": "routine",
            "contact_phone": "555-0163",
            "contact_fax": None,
        },
        "review",
    ),
]


def seed_workspace() -> Workspace:
    """The seeded synthetic pack, built by running the real
    transitions (so the seeded state can never disagree with the
    rules): customer A through the full runbook to go-live, customer
    B onboarded config-only and held at shadow, both corpora
    processed, and two of customer A's reviews completed — each
    leaving a candidate case in the flywheel. Deterministic: the
    same workspace on every start."""
    ws = Workspace()

    # Customer A — the full runbook: discovery, config (frozen),
    # shadow (acceptance run and recorded), go-live.
    ws.add_customer(CUSTOMER_A_CONFIG, CORPUS_A)
    deployment_a = ws.deployment("CUST-A")
    deployment_a.advance()  # discovery -> config
    deployment_a.freeze_config()
    deployment_a.advance()  # config -> shadow
    report_a, _ = run_acceptance(CUSTOMER_A_CONFIG, CORPUS_A)
    deployment_a.record_acceptance(report_a)
    deployment_a.advance()  # shadow -> go_live (the gate clears)

    # Customer B — config-only onboarding: a second config and
    # corpus, no code changes; held at shadow, acceptance not yet run.
    ws.add_customer(CUSTOMER_B_CONFIG, CORPUS_B)
    deployment_b = ws.deployment("CUST-B")
    deployment_b.advance()  # discovery -> config
    deployment_b.freeze_config()
    deployment_b.advance()  # config -> shadow

    ws.process("CUST-A")
    ws.process("CUST-B")

    # Two human reviews on customer A's queue; each correction
    # becomes a candidate eval case.
    ws.review(
        "CUST-A",
        "A-03",
        {"payer": "Synthetic Health Plan B"},
        reviewer="intake reviewer (human)",
    )
    ws.review(
        "CUST-A",
        "A-06",
        {"referring_provider": "Dr. Alan Example, MD"},
        reviewer="intake reviewer (human)",
    )
    return ws
