"""Bounded, project-scoped GraphQL API with embedded SDL documentation.

Serves all Studio & Agent DevTools operations (Cases, Reviews, Members,
Executions, Fork & Replay, Comparisons, and Electric Sync status) over
``POST /api/projects/{project-uuid}/graphql``, with documented SDL exposed at
``GET /api/projects/{project-uuid}/graphql/schema``.
"""

from __future__ import annotations

from typing import Any

from graphql import (
    FieldNode,
    GraphQLError,
    OperationDefinitionNode,
    OperationType,
    SelectionSetNode,
    build_schema,
    execute_sync,
    parse,
    validate,
)

from vitryc.fork_guard import ForkUnavailable

from .errors import Conflict, Forbidden, NotFound, Unauthorized

Json = dict[str, Any]
MAX_BODY = 256 * 1024

SCHEMA_SDL = '''
"""Root read operations scoped to the project UUID in the request URL."""
type Query {
    """Project revision and summary list of cases, most recently updated first."""
    overview: Overview!
    """One case's summary, canonical SHA-256 pin, and append-only review history."""
    case(id: ID!): Case!
    """Recent append-only ingestion and review events for this project."""
    activity: ActivityFeed!
    """Project memberships (owner role required)."""
    members: MemberList!
    """Live status of the Electric Postgres Sync connection (https://electric.ax/)."""
    electricStatus: ElectricStatus!
    """Recorded DevTools agent executions and forked replays for this project."""
    runs: [ExecutionRun!]!
    """Detailed execution run including full recorded span payloads and evidence status."""
    run(id: ID!): ExecutionRun!
    """Side-by-side comparison between an original run and a forked experiment."""
    compareRuns(original: ID!, experiment: ID!): RunComparison!
    """Rank suspect upstream steps and propose ready-to-apply overrides for a trace."""
    suggestFixes(runId: ID!, limit: Int): [FixSuggestion!]!
    """Zero-runner counterfactual audit report (phases, Stage 1->2 attribution, and presets)."""
    auditRun(runId: ID!): String!
    """Null unless the recording matches a question configured by the operator."""
    differential(runId: ID!, branches: [ID!]! = [], at: Int, known: Int): Differential
    """Recompute with independent local records. Never executes the agent."""
    verifyReceipt(canonical: String!, pin: String!, at: Int!, known: Int!): VerifiedReceipt!
}

type ExperimentQuestion {
    subject: String!, contract: String!, positive: String!, negative: String!, at: Int!, known: Int!
}
type ReferenceFinding { status: String!, contract_pin: String!, target: String!, failed: [String!]!, missing: [String!]! }
type ChangeAxes { decision: Boolean, support: Boolean, path: Boolean }
type ExperimentRun {
    run: ID!, decision: String, support: String!, measured: Boolean!, status: String!
    replayed: Int!, changed: ChangeAxes
}
type EvidenceSource { name: String!, at: String!, seen: String! }
type Differential {
    sources: [EvidenceSource!]!
    question: ExperimentQuestion!, reference: ReferenceFinding!, runs: [ExperimentRun!]!
    models: [String!]!, runnable: Boolean!
}
type ModelTrial {
    run: ID!, round: Int!, requested: String!, reported: String, control: Boolean!, excluded: String
}
type ModelMatrix {
    stopped: Boolean!, planned: Int!, trials: [ModelTrial!]!, comparison: TrialComparison!
}
type TrialComparison { runs: [ExperimentRun!]! }
input CandidateEdit { spanId: ID!, outputJson: String! }
type ScreeningTrial { round: Int!, condition: String!, run: ID!, excluded: String }
type ScreenedCandidate {
    span: ID!, seq: Int!, name: String!, status: String!, reason: String, trials: [ScreeningTrial!]!
}
type Localization {
    status: String!, reason: String, candidates: [ScreenedCandidate!]!, comparison: TrialComparison!
}
type PortableReceipt { canonical: String!, pin: String! }
type ReceiptObservation { run: ID!, decision: String, support: String! }
type VerifiedReceipt { reference_status: String!, observations: [ReceiptObservation!]! }

"""Project-level summary of cases and current monotonic revision."""
type Overview {
    revision: Int!
    items: [Item!]!
}

"""Case metadata row in the project overview."""
type Item {
    id: ID!
    title: String!
    run: String!
    kind: String!
    status: String!
    source: String!
    disposition: String!
    version: Int!
    created: String!
    updated: String!
}

"""Case detail pairing metadata, SHA-256 pin, and review events."""
type Case {
    item: Item!
    pin: String!
    reviews: [Review!]!
}

"""Append-only reviewer disposition recorded against a specific case version."""
type Review {
    version: Int!
    actor: String!
    created: String!
    disposition: String!
}

"""Recent project activity feed."""
type ActivityFeed {
    events: [ActivityEvent!]!
}

"""One ingestion or review event in project history."""
type ActivityEvent {
    revision: Int!
    created: String!
    actor: String!
    case_id: ID!
    title: String!
    action: String!
}

"""Project member list returned to project owners."""
type MemberList {
    members: [Member!]!
}

"""One project member and assigned role."""
type Member {
    id: ID!
    actor: String!
    role: String!
}

"""Electric Postgres Sync connection and published shape tables."""
type ElectricStatus {
    enabled: Boolean!
    origin: String
    tables: [String!]!
}

type PreventionFinding { status: String!, case: String!, arm: String!, change: String!, cases: Int!, trials: Int! }

"""An operator-provisioned review, recomputed on the server. Invalid reports expose no payload."""
type RecordReview {
    state: String!, origin: String, source: String, field: String, op: String
    witness: String, corroboration: String, prevention: PreventionFinding
    revision: String, coverage: String
    claim: String, fact: String, reason: String, reference: String, verdict: String, at: String, known: String
    canonical: String
}

"""Recorded agent execution or forked experiment captured by Vitryc DevTools."""
type ExecutionRun {
    """Only available on an individual original run for the owner and reviewers."""
    recordReview: RecordReview
    id: ID!
    name: String!
    """Explicit execution mode: recorded, playback, simulation, or reexecution."""
    mode: String!
    status: String!
    parent_run_id: ID
    forked_from_span_id: ID
    evidence_status: String
    started_at: String!
    finished_at: String
    latency_ms: Float!
    input_tokens: Int!
    output_tokens: Int!
    span_count: Int!
    decisionJson: String
    evidenceJson: String
    overridesJson: String
    spans: [ExecutionSpan!]!
}

"""One recorded step (model, tool, retrieval, or evidence) in an agent execution."""
type ExecutionSpan {
    id: ID!
    seq: Int!
    parent_id: ID
    name: String!
    kind: String!
    effect: String!
    status: String!
    model: String
    error: String
    input_tokens: Int!
    output_tokens: Int!
    latency_ms: Float!
    replayed_from_span_id: ID
    overridden: Boolean!
    inputJson: String
    outputJson: String
    contextJson: String
}

"""Structured comparison between an original execution and a forked replay."""
type RunComparison {
    original_run_id: ID!
    experiment_run_id: ID!
    """Explicit execution mode of the experiment (reexecution or simulation)."""
    mode: String!
    forked_from_span_id: ID
    replayed_steps: Int!
    diverged_steps: Int!
    fingerprint: String!
    summaryJson: String!
    stepsJson: String!
}

"""Result returned by the forkRun mutation (persisted fork + original-vs-fork diff)."""
type ForkRunResult {
    run: ExecutionRun!
    comparison: RunComparison!
}

"""Ranked suspect upstream step and concrete suggested counterfactual override."""
type FixSuggestion {
    span_id: ID!
    seq: Int!
    name: String!
    kind: String!
    effect: String!
    score: Int!
    reasons: [String!]!
    currentOutputJson: String
    suggestedOverrideJson: String
}

"""One guarded counterfactual fork executed during automated localization (0 live writes)."""
type AutoLocalizeTrial {
    span_id: ID!
    seq: Int!
    name: String!
    fork_run_id: ID!
    original_decision: String
    fork_decision: String
    original_evidence: String
    fork_evidence: String
    replayed_steps: Int!
    blocked_writes: Int!
    resolved: Boolean!
}

"""Automated suspect ranking and guarded counterfactual confirmation result."""
type AutoLocalizeResult {
    run_id: ID!
    span_count: Int!
    suspects: [FixSuggestion!]!
    tested: [AutoLocalizeTrial!]!
    confirmed: AutoLocalizeTrial
}

"""Project-scoped write operations (role-checked server-side)."""
type Mutation {
    """Submit a metadata-only execution capture (writer or owner)."""
    submitCapture(input: CaptureInput!): Receipt!
    """Evaluate structured evidence against a server-pinned policy and save the case (owner)."""
    submitPlayback(requestJson: String!): Receipt!
    """Append an idempotent reviewer note/disposition to a case (reviewer or owner)."""
    submitReview(caseId: ID!, input: ReviewInput!): VersionReceipt!
    """Issue a delegated non-owner token or remove a project member (owner)."""
    manageMember(input: MemberMutationInput!): MemberMutationResult!
    """Fork a recorded agent run from a step with cassette replay and write-tool guardrails (reviewer or owner)."""
    forkRun(runId: ID!, input: ForkRunInput!): ForkRunResult!
    """Rank suspect steps and run guarded forks (0 live writes) to confirm which step resolves a violation."""
    autoLocalize(runId: ID!, maxCandidates: Int): AutoLocalizeResult!
    """Run live write-locked Stage 2 atomic attribution + optional degree-2 Walsh/Banzhaf pairs (0 live writes)."""
    attributeRun(runId: ID!, interactions: Boolean): String!
    """Run write-locked ranked-context susceptibility audit (order control, top-1 demote, mirrored swap)."""
    runContextAudit(runId: ID!, spanId: ID): String!
    """Run write-locked ToolRobustBench stage-wise fault injection audit (0 live writes)."""
    runToolRobustnessAudit(runId: ID!, spanId: ID): String!
    """Bounded control-first requests against the server's model allowlist."""
    modelMatrix(runId: ID!, spanId: ID!, models: [String!]!, repeats: Int! = 2, at: Int!, known: Int!): ModelMatrix!
    """Two reversed rounds of control, same-value sham and candidate edit."""
    localize(runId: ID!, candidates: [CandidateEdit!]!, at: Int!, known: Int!): Localization!
    issueReceipt(runId: ID!, branches: [ID!]!, at: Int!, known: Int!): PortableReceipt!
}

"""Immutable storage receipt returned after ingestion."""
type Receipt {
    id: ID!
    pin: String!
}

"""Version receipt returned after appending a case review."""
type VersionReceipt {
    version: Int!
}

"""Result of issuing or removing a project member."""
type MemberMutationResult {
    token: String
    removed: String
}

"""Input for appending a case review."""
input ReviewInput {
    pin: String!
    submission: ID!
    expected_version: Int!
    disposition: String!
    note: String!
    before: Int
    after: Int
}

"""Input for issuing or removing a project member."""
input MemberMutationInput {
    actor: String
    role: String
    remove: ID
}

"""Input for forking a recorded execution from a chosen step."""
input ForkRunInput {
    """Exact span ID, 'name#seq', or integer sequence index to branch from."""
    fromSpan: String!
    """JSON object mapping span IDs / 'name#seq' / names to override values (output, context, model)."""
    overridesJson: String!
    """Run write, external and unlabelled tools for real. Default false: they are blocked. Code not wrapped as a Vitryc tool is never blocked."""
    allowSideEffects: Boolean
    """Optional custom label for the forked experiment run."""
    name: String
}

"""Metadata-only capture envelope (`vitryc-capture-1`)."""
input CaptureInput {
    format: String!
    run: String!
    source: String!
    status: CaptureStatus!
    duration_ms: Int!
    spans: [SpanInput!]!
}

"""One span entry inside a metadata-only capture."""
input SpanInput {
    name: String!
    kind: SpanKind!
    status: CaptureStatus!
    duration_ms: Int!
    input_tokens: Int
    output_tokens: Int
}

"""Real-time event pushed over GraphQL-over-SSE when project state changes."""
type ProjectEvent {
    revision: Int
    type: String!
    project: ID!
}

"""Event-driven GraphQL subscriptions streamed over Server-Sent Events (zero polling)."""
type Subscription {
    """Live stream of revision and mutation notifications for the scoped project."""
    projectEvents: ProjectEvent!
}

enum CaptureStatus { ok error }
enum SpanKind { model tool step }
'''

_SCHEMA = build_schema(SCHEMA_SDL)

_MUTATION_ROLES: dict[str, set[str]] = {
    "submitCapture": {"owner", "writer"},
    "submitPlayback": {"owner"},
    "submitReview": {"owner", "reviewer"},
    "manageMember": {"owner"},
    "forkRun": {"owner", "reviewer"},
    "autoLocalize": {"owner", "reviewer"},
    "attributeRun": {"owner", "reviewer"},
    "runContextAudit": {"owner", "reviewer"},
    "runToolRobustnessAudit": {"owner", "reviewer"},
    "modelMatrix": {"owner", "reviewer"},
    "localize": {"owner", "reviewer"},
    "issueReceipt": {"owner", "reviewer"},
}


def _not_found(info: Any, **kwargs: Any) -> None:
    raise NotFound


# Experiments are bound to one project and need an execution store. Elsewhere these fields
# have no resolver, and null is not a valid answer for them. `differential` is nullable.
_UNBOUND = dict.fromkeys(("modelMatrix", "localize", "issueReceipt", "verifyReceipt"), _not_found)


def schema_sdl() -> str:
    """Return the documented GraphQL SDL for embedded docs and tooling."""
    return SCHEMA_SDL.strip() + "\n"


def _bounded(selection: SelectionSetNode, depth: int = 1) -> bool:
    # Check before schema validation: no fragment expansion, introspection, or
    # multiplying the same list/column under many different response aliases.
    if depth > 5:
        return False
    seen = set()
    for field in selection.selections:
        if not isinstance(field, FieldNode):
            return False
        name = field.name.value
        if name.startswith("__") or name in seen:
            return False
        seen.add(name)
        if field.selection_set and not _bounded(field.selection_set, depth + 1):
            return False
    return True


def parse_subscription(body: Json, role: str) -> tuple[Any, Any, str | None] | None:
    """Validate a GraphQL Subscription operation for GraphQL-over-SSE streaming.

    Returns ``(document, variables, operation_name)`` if ``body`` is a valid
    ``subscription { projectEvents { ... } }`` operation, ``None`` if it is a
    Query/Mutation (or invalid), and raises ``Forbidden`` if ``role`` cannot
    subscribe.
    """
    query = body.get("query")
    variables = body.get("variables")
    name = body.get("operationName")
    if (
        body.keys() - {"query", "variables", "operationName"}
        or not isinstance(query, str)
        or len(query) > 8192
        or (variables is not None and not isinstance(variables, dict))
        or (name is not None and not isinstance(name, str))
    ):
        return None
    try:
        document = parse(query, max_tokens=512)
    except GraphQLError:
        return None
    if len(document.definitions) != 1:
        return None
    operation = document.definitions[0]
    if (
        not isinstance(operation, OperationDefinitionNode)
        or operation.operation != OperationType.SUBSCRIPTION
        or len(operation.selection_set.selections) != 1
        or not _bounded(operation.selection_set)
        or validate(_SCHEMA, document, max_errors=1)
    ):
        return None
    if role == "writer":
        raise Forbidden
    return (document, variables, name)


def execute_subscription_event(
    document: Any,
    variables: Any,
    operation_name: str | None,
    event_payload: Json,
) -> Json:
    """Resolve one pushed event through graphql-core against the subscription selection set."""
    result = execute_sync(
        _SCHEMA,
        document,
        root_value={"projectEvents": event_payload},
        variable_values=variables,
        operation_name=operation_name,
    )
    if result.errors:
        return {"errors": [{"message": "Invalid or unsupported GraphQL subscription"}]}
    return {"data": result.data}


def execute(body: Json, role: str, root: Json) -> Json:
    query = body.get("query")
    variables = body.get("variables")
    name = body.get("operationName")
    if (
        body.keys() - {"query", "variables", "operationName"}
        or not isinstance(query, str)
        or len(query) > 8192
        or (variables is not None and not isinstance(variables, dict))
        or (name is not None and not isinstance(name, str))
    ):
        raise ValueError

    # Never return graphql-core messages: they can quote variables or internal errors.
    invalid = {"errors": [{"message": "Invalid or unsupported GraphQL operation"}]}
    try:
        document = parse(query, max_tokens=512)
    except GraphQLError:
        return invalid
    operation = document.definitions[0]
    if (
        len(document.definitions) != 1
        or not isinstance(operation, OperationDefinitionNode)
        or operation.operation not in (OperationType.QUERY, OperationType.MUTATION)
        or len(operation.selection_set.selections) != 1
        or not _bounded(operation.selection_set)
        or validate(_SCHEMA, document, max_errors=1)
    ):
        return invalid
    root_field = operation.selection_set.selections[0].name.value
    if operation.operation == OperationType.MUTATION:
        allowed = _MUTATION_ROLES.get(root_field, {"owner"})
        if role not in allowed:
            raise Forbidden
    elif role == "writer":
        raise Forbidden

    result = execute_sync(
        _SCHEMA,
        document,
        root_value={**_UNBOUND, **root},
        variable_values=variables,
        operation_name=name,
    )
    if result.errors:
        error = result.errors[0]
        if not error.path:
            return invalid  # Variable coercion or operation selection failed.
        # Only forward known client errors to Studio's HTTP status mapping.
        cause = error.original_error
        if isinstance(cause, (Unauthorized, Forbidden, NotFound, Conflict, ForkUnavailable, ValueError)):
            raise cause
        raise RuntimeError("Studio resolver unavailable") from None
    return {"data": result.data}
