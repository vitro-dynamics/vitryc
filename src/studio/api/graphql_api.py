"""A bounded, project-scoped GraphQL projection of Studio's HTTP operations."""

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

from .store import Conflict, Forbidden, NotFound, Unauthorized

Json = dict[str, Any]
MAX_BODY = 128 * 1024
_SCHEMA = build_schema("""
    type Query {
        overview: Overview!
        case(id: ID!): Case!
    }
    type Overview { revision: Int!, items: [Item!]! }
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
    type Case { item: Item!, pin: String!, reviews: [Review!]! }
    type Review { version: Int!, actor: String!, created: String!, disposition: String! }

    type Mutation {
        submitCapture(input: CaptureInput!): Receipt!
        submitPlayback(requestJson: String!): Receipt!
    }
    type Receipt { id: ID!, pin: String! }
    input CaptureInput {
        format: String!
        run: String!
        source: String!
        status: CaptureStatus!
        duration_ms: Int!
        spans: [SpanInput!]!
    }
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
""")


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
