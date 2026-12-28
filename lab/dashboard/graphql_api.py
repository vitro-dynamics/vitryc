"""Local GraphQL transport. Journal writes are opt-in at server startup."""

from functools import lru_cache
import sqlite3
from typing import Any

from graphql import (
    GraphQLError,
    build_schema,
    execute_sync,
    parse,
    validate,
    value_from_ast_untyped,
    FragmentDefinitionNode,
    FragmentSpreadNode,
    OperationDefinitionNode,
)

from vitryc.journal import archive, history
from lab import bridge
from vitryc.integrations import coding
from vitryc.authorization import chains
from vitryc.rules import contracts, investigation
from lab.studies import phase4, phase5, phase6
from vitryc.rules.policy import _kind
from vitryc.adapters import _int
from lab.dashboard.schema import sdl
from vitryc.sdk import ingest_trace


def _tick(value):
    if _int(value) > 9007199254740991:
        raise ValueError("Tick must be a safe integer")
    return value


def _facts(value):
    if not isinstance(value, dict):
        raise ValueError("Expected a facts object")
    return value


def _scalar(schema, name, convert):
    scalar = schema.get_type(name)
    scalar.parse_value = convert
    scalar.serialize = convert
    scalar.parse_literal = lambda node, variables=None: convert(
        value_from_ast_untyped(node, variables)
    )


def _choice(value):
    _kind(value)
    return value


def _finding(view):
    return {
        **view,
        "evidenceState": view.get("evidence_state", "declared_only"),
        "missingLinks": view.get("missing_links", []),
        "next": view.get("next", []),
        "conflicts": view.get("conflicts", []),
    }


def _runs():
    return [{**r, "savedUtc": r["saved_utc"]} for r in archive.catalog()]


def _coding_cases():
    for name, bundle in phase6.variations():
        view = coding.audit(bundle)
        yield {
            **view,
            "name": name,
            "timingBasis": view["timing_basis"],
            "executionStatus": view["execution_status"],
        }


def _suggest(contract, trace, at, known, offers, exact, objective):
    doc = contracts.bind(trace, contract)
    result = investigation.suggest(doc, doc["root"], at, known, offers, objective, exact=exact)
    status = result["status"]
    gaps = [*result.get("records", []), *result.get("requests", [])]
    gaps.extend(f"{node}.{field}" for node, field in result.get("unmodeled", []))
    stop = result.get("stop")
    if stop is None and not result.get("next"):
        stop = "no decisive permitted read" if status == "unknown" else "decided"
    return {
        **result,
        "observedStatus": result.get("observed_status", status),
        "basis": result.get("basis", "unknown" if status == "unknown" else "observed"),
        "gaps": gaps,
        "stop": stop,
    }


def _chain_cases():
    return [
        {"name": name, "finding": chains.trace(doc)} for name, doc in phase4.chain_cases().items()
    ]


_QUERIES = {
    "chainCases": _chain_cases,
    "traceChain": lambda document: chains.trace(document),
    "codingCases": _coding_cases,
    "suggest": _suggest,
    "contracts": contracts.catalog,
    "demo": lambda at, known: _finding(
        history.snapshot(phase5.contract_demo(), "settle", at, known)
    ),
    "verify": lambda contract, trace, at, known: _finding(
        contracts.claim(trace, contract, at, known)
    ),
    "runs": _runs,
    "snapshot": lambda run, version, target, at, known: _finding(
        history.snapshot(archive.load(run, version), target, at, known)
    ),
    "compare": lambda run, version, target, at, before, after: history.compare(
        archive.load(run, version), target, at, before, after
    ),
    "paymentCases": bridge.catalog,
    "payment": lambda caseId, through=None: bridge.replay(caseId, through),
}


def _resolve(root, info, **kwargs):
    try:
        if info.field_name == "ingest":
            return ingest_trace(kwargs["trace"], kwargs["contract"], kwargs["expectedVersion"])
        return _QUERIES[info.field_name](**kwargs)
    except archive.VersionConflict as err:
        raise GraphQLError(str(err), extensions={"code": "VERSION_CONFLICT"}) from err
    except ValueError as err:
        raise GraphQLError(str(err), extensions={"code": "INVALID_INPUT"}) from err
    except (sqlite3.Error, OSError, OverflowError) as err:
        raise GraphQLError(
            "Local archive unavailable", extensions={"code": "STORAGE_ERROR"}
        ) from err


@lru_cache(maxsize=2)
def _schema(allow_ingest: bool):
    schema = build_schema(sdl(allow_ingest))
    _scalar(schema, "Tick", _tick)
    _scalar(schema, "Facts", _facts)
    _scalar(schema, "Choice", _choice)
    for field in schema.query_type.fields.values():
        field.resolve = _resolve
    if schema.mutation_type:
        schema.mutation_type.fields["ingest"].resolve = _resolve
    return schema


def _limit(doc):
    # Bound expanded selections as well as bytes/tokens. Permit ordinary introspection.
    fragments = {d.name.value: d for d in doc.definitions if isinstance(d, FragmentDefinitionNode)}
    remaining = 512

    def count(node, depth):
        nonlocal remaining
        if not node or not node.selection_set:
            return
        if depth > 32:
            raise ValueError("Query is too deep")
        for child in node.selection_set.selections:
            remaining -= 1
            if remaining < 0:
                raise ValueError("Too many selections")
            if isinstance(child, FragmentSpreadNode):
                count(fragments.get(child.name.value), depth + 1)
            else:
                count(child, depth + 1)

    for item in doc.definitions:
        if isinstance(item, OperationDefinitionNode):
            count(item, 0)


def execute(payload: dict[str, Any], *, allow_ingest: bool = False) -> dict[str, Any]:
    """Accept a standard GraphQL JSON request. HTTP request validation lives in dashboard."""
    try:
        if not isinstance(payload, dict) or set(payload) - {
            "query",
            "variables",
            "operationName",
            "extensions",
        }:
            raise ValueError("Expected a GraphQL request object")
        query = payload.get("query")
        variables = payload.get("variables")
        name = payload.get("operationName")
        if (
            not isinstance(query, str)
            or (variables is not None and not isinstance(variables, dict))
            or (name is not None and not isinstance(name, str))
        ):
            raise ValueError(
                "Expected query string, optional variables object and operationName string"
            )
        doc = parse(query, max_tokens=4096)
        _limit(doc)
        schema = _schema(allow_ingest)
        errors = validate(schema, doc, max_errors=8)
        if errors:
            return {"errors": [err.formatted for err in errors]}
        return execute_sync(schema, doc, variable_values=variables, operation_name=name).formatted
    except GraphQLError as exc:
        return {"errors": [exc.formatted]}
    except (ValueError, RecursionError) as exc:
        return {"errors": [{"message": str(exc)}]}
