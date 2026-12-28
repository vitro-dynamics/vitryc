"""Stable SDK wire shapes. These are annotations, not a substitute for input validation."""

from os import PathLike
from typing import Any, Literal, Optional, TypedDict, Union

from vitryc.rules.gate import Receipt

PathInput = Union[str, PathLike[str]]
Document = dict[str, Any]
Objective = Literal["cost", "exposure"]
Status = Literal["clear", "violation", "unknown"]
Assertion = Literal["clear", "violation"]
Verdict = Literal["established", "refuted", "unknown"]
Sources = dict[str, tuple[bytes, PathInput]]


class SavedRun(TypedDict):
    run: str
    version: int
    created: bool


class Run(TypedDict):
    run: str
    version: int
    saved_utc: str


class Finding(TypedDict):
    run: str
    model: str
    contract: str
    engine: str
    target: str
    status: Status
    evidence_state: Literal["complete", "incomplete", "inconsistent"]
    at: int
    seen: int
    next: list[str]
    conflicts: list[str]
    missing_links: list[str]
    missing: list[str]
    pending: list[str]
    failed: list[str]
    earliest_observed: list[str]
    potentially_affected: list[str]
    events: list[Document]


class Change(TypedDict):
    before: Status
    after: Status
    added: list[str]
    revised: list[str]


class SourceHead(TypedDict):
    last: int
    pin: str


class SignedGate(TypedDict):
    format: Literal["vitryc-signed-gate-v1"]
    request_pin: str
    checked_at: int
    issued: dict[str, int]
    heads: dict[str, SourceHead]
    decision: Receipt
    status: Status
    passed: bool


class _WitnessProfile(TypedDict, total=False):
    witness_profile: Literal["vitryc-close-content-v1"]


class ConsumedGate(SignedGate, _WitnessProfile):
    consumed: Literal[True]
    version: int
    record_pin: str
    witness: str


class _JournalCounts(TypedDict, total=False):
    reviews: int
    tasks: int
    consumed: int


class Journal(_JournalCounts):
    journal: Literal["verified", "empty"]
    journal_pin: str
    runs: int
    versions: int


class TaskView(TypedDict):
    task: str
    contract: str
    pin: str
    model: str
    at: int
    known: int
    version: int
    state: Literal["awaiting_claim", "awaiting_evidence", "established", "refuted", "escalated"]
    verdict: Verdict
    contract_status: Status
    actor: Optional[str]
    assertion: Optional[Assertion]
    next: list[str]
    expired: list[str]
    failed: list[str]
    conflicts: list[str]
    missing_links: list[str]
    agents: list[str]
    cost: int
    exposure: int


class _TaskWrite(TypedDict):
    task: str
    version: int


class Created(_TaskWrite):
    created: Literal[True]
    view: TaskView


class Repeated(_TaskWrite):
    created: Literal[False]


TaskWrite = Union[Created, Repeated]


class Pending(TypedDict):
    items: list[TaskView]
    cursor: Optional[str]


class Frame(TaskView):
    change: str
    changed_fields: list[str]
    recorded: Optional[int]
    request: Optional[str]
    event: Optional[str]
    occurred: Optional[int]
    source: Optional[str]
    reason: Optional[str]
    check: str
    next_test: str


class Playback(TypedDict):
    current: TaskView
    frames: list[Frame]
    model_input_verified: Literal[False]


class Plan(TypedDict):
    view: TaskView
    action: Document


class Reference(TypedDict):
    version: int
    pin: str
    expected: Optional[Assertion]


class Roster(TypedDict):
    known: int
    tasks: dict[str, Reference]


class Rate(TypedDict):
    n: int
    of: int
    percent: Optional[float]


class Metrics(TypedDict):
    attempts: int
    answered: Rate
    no_answer: int
    ungraded: int
    correctness: Rate
    reference_coverage: Rate
    all_answer_bounds_pct: list[Optional[float]]
    confirmed_correct_per_attempt: Optional[Rate]
    evidence: Document
    wrong_answers: Document
    correct_answers_refuted: Rate
    process_pass: Rate
    correct_but_process_failed: int
    wrong_but_process_passed: int
    diagnostics: dict[str, int]


class Scorecard(TypedDict):
    format: Literal["vitryc-scorecard-v1"]
    overall: Metrics
    by_model: dict[str, Metrics]


class ProjectScorecard(Scorecard):
    known: int
    review: dict[str, Document]


class Observation(TypedDict):
    run: str
    step: int
    calls: int
    pending: list[str]
    succeeded: int
    failed: int
    response_sha256: Optional[str]
    neural_reports: int
    checkpoint: str


class PairSummary(TypedDict):
    pairs: int
    fixed: int
    regressed: int
    kept: int
    both_failed: int
    baseline: Document
    candidate: Document


PanelStatus = Literal["pass", "regression", "candidate_failed", "incomplete"]


class PanelCheck(PairSummary):
    format: Literal["vitryc-panel-check-v1"]
    pin: str
    status: PanelStatus
    has_evaluation: bool
    unfinished: bool
