"""A bounded, project-scoped GraphQL API with embedded SDL documentation."""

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

from .errors import Conflict, Forbidden, NotFound, Unauthorized

Json = dict[str, Any]
MAX_BODY = 128 * 1024

SCHEMA_SDL = '''
"""Root read operations scoped to the project UUID in the request URL."""
type Query {
    """Project revision and summary list of cases, most recently updated first."""
    overview: Overview!
    """One case's summary, canonical SHA-256 pin, and append-only review history."""
    case(id: ID!): Case!
    """Recorded DevTools agent executions and forked replays for this project."""
    runs: [ExecutionRun!]!
    """Detailed execution run including full recorded spans and evidence status."""
    run(id: ID!): ExecutionRun!
    """Side-by-side diff between an original run and a forked experiment."""
    compareRuns(original: ID!, experiment: ID!): RunComparison!
}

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

"""Recorded agent execution or forked experiment captured by Vitryc DevTools."""
type ExecutionRun {
    id: ID!
    name: String!
    status: String!
    parent_run_id: ID
    forked_from_span_id: ID
    evidence_status: String
    started_at: String!
    finished_at: String
    latency_ms: Float!
    input_tokens: Int!
    output_tokens: Int!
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
}

"""Structured comparison between an original execution and a forked replay."""
type RunComparison {
    original_run_id: ID!
    experiment_run_id: ID!
    forked_from_span_id: ID
    replayed_steps: Int!
    diverged_steps: Int!
    fingerprint: String!
}

"""Project-scoped write operations (role-checked server-side)."""
type Mutation {
    """Submit a metadata-only execution capture (writer or owner)."""
    submitCapture(input: CaptureInput!): Receipt!
    """Evaluate structured evidence against a server-pinned policy and save the case (owner)."""
    submitPlayback(requestJson: String!): Receipt!
}

"""Immutable storage receipt returned after ingestion."""
type Receipt {
    id: ID!
    pin: String!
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

enum CaptureStatus { ok error }
enum SpanKind { model tool step }
'''

_SCHEMA = build_schema(SCHEMA_SDL)


def schema_sdl() -> str:
    """Return the documented GraphQL SDL for embedded docs and tooling."""
    return SCHEMA_SDL.strip() + "\n"


def _bounded(selection: SelectionSetNode, depth: int = 1) -> bool:
    # Check before schema validation: no fragment expansion, introspection, or
    # multiplying the same list/column under many different response aliases.
    if depth > 3:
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


def execute(body: Json, role: str, root: Json) -> Json:
    query = body.get("query")
    variables = body.get("variables")
    name = body.get("operationName")
    if (
        body.keys() - {"query", "variables", "operationName"}
        or not isinstance(query, str)
        or len(query) > 4096
        or (variables is not None and not isinstance(variables, dict))
        or (name is not None and not isinstance(name, str))
    ):
        raise ValueError

    # Never return graphql-core messages: they can quote variables or internal errors.
    invalid = {"errors": [{"message": "Invalid or unsupported GraphQL operation"}]}
    try:
        document = parse(query, max_tokens=256)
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
    if operation.operation == OperationType.MUTATION:
        if role != "owner" and (
            role != "writer" or operation.selection_set.selections[0].name.value != "submitCapture"
        ):
            raise Forbidden
    elif role == "writer":
        raise Forbidden

    result = execute_sync(
        _SCHEMA, document, root_value=root, variable_values=variables, operation_name=name
    )
    if result.errors:
        error = result.errors[0]
        if not error.path:
            return invalid  # Variable coercion or operation selection failed.
        # Only forward known client errors to Studio's HTTP status mapping.
        cause = error.original_error
        if isinstance(cause, (Unauthorized, Forbidden, NotFound, Conflict, ValueError)):
            raise cause
        raise RuntimeError("Studio resolver unavailable") from None
    return {"data": result.data}
