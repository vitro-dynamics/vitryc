"""Read-only Vitryc tools over MCP stdio. The official SDK is optional.

Supports both policy/bitemporal verification (``list_starters``, ``verify_example``,
``verify_trace``) and—when launched with ``--db <postgresql://... | traces.sqlite3>``
or ``VITRYC_STUDIO_DSN`` / ``VITRYC_DATABASE_URL``—coding-agent execution inspection
(``list_runs``, ``inspect_run``, ``diff_runs``, ``suggest_fixes``).
"""

import argparse
from importlib import import_module
import os
from pathlib import Path
import sys
from typing import Annotated, Optional
from urllib.parse import urlsplit

from vitryc import ExecutionStore, Policy, Vitryc, compare_runs, use_cases
from vitryc.adapters import _fields
from vitryc.execution_store import is_postgres_dsn
from vitryc.integrations import coding as coding_audit
from vitryc.playback import MAX_CLOCK
from vitryc.sdk.suggest import suggest_fixes as rank_suspect_spans
from vitryc.settings import load
from vitryc.types import Document


def _resolve_db_target(db: Optional[str | Path]) -> str | Path | None:
    """Resolve explicit --db (PostgreSQL 17 DSN or local path) or env DSN."""
    if db is not None:
        raw = str(db).strip()
        if not raw:
            return None
        if is_postgres_dsn(raw):
            return raw
        return Path(raw).expanduser().resolve()
    for env_key in ("VITRYC_DATABASE_URL", "VITRYC_STUDIO_DSN", "DATABASE_URL"):
        env_val = os.getenv(env_key, "").strip()
        if env_val and is_postgres_dsn(env_val):
            return env_val
    return None


def _safe_db_label(db: str | Path) -> str:
    """Return a credential-free label for MCP responses (never expose DB passwords)."""
    raw = str(db)
    if not is_postgres_dsn(raw):
        return raw
    parsed = urlsplit(raw)
    host = parsed.hostname or "postgres"
    port = f":{parsed.port}" if parsed.port else ""
    dbname = parsed.path or "/postgres"
    return f"{parsed.scheme}://{host}{port}{dbname}"


def _open_store(db: str | Path) -> ExecutionStore:
    target = str(db).strip() if is_postgres_dsn(db) else Path(db).expanduser().resolve()
    return ExecutionStore(target)


def _verify(
    starters: tuple[str, ...],
    starter: str,
    at: int,
    known: int,
    trace: Optional[Document] = None,
    *,
    parameters: Optional[Document] = None,
) -> Document:
    # Vitryc.starter also accepts paths. Never pass it an unchecked tool argument.
    if starter not in starters or starter not in use_cases.templates():
        raise ValueError("Choose a starter returned by list_starters")
    if type(at) is not int or type(known) is not int or not 0 <= at <= known <= MAX_CLOCK:
        raise ValueError("Expected safe integer cutoffs: 0 <= at <= known")
    client, contract, example = Vitryc.starter(starter, parameters=parameters)
    if trace is not None:
        _fields(trace, "run", "model", "events")
    finding = client.verify(
        example if trace is None else trace, contract=contract, at=at, known=known
    )
    # Label sample results and keep raw event facts out of the model context.
    return {
        "source": "example" if trace is None else "trace",
        **{key: value for key, value in finding.items() if key != "events"},
    }


def _verify_coding_delivery(bundle: Document) -> Document:
    """Verify a coding agent's delivery bundle (allowed paths, frozen test suites, timing)."""
    if not isinstance(bundle, dict):
        raise ValueError("Expected a coding delivery bundle object")
    result = coding_audit.audit(bundle)
    return {key: value for key, value in result.items() if key != "doc"}


def _evaluate_policy_rules(rules: Document, facts: Document) -> Document:
    """Evaluate a facts dict against declarative Vitryc policy rules (3-valued fail-closed)."""
    if not isinstance(rules, dict) or not rules:
        raise ValueError("Expected non-empty policy rules dict")
    if not isinstance(facts, dict):
        raise ValueError("Expected facts dict")
    compiled = Policy.coerce(rules)
    return compiled.evaluate(facts)


def _list_runs(db: str | Path, limit: int = 20) -> Document:
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("Expected integer limit between 1 and 100")
    store = _open_store(db)
    try:
        runs = store.list_runs()[:limit]
        backend = store.backend
    finally:
        store.close()
    return {
        "db": _safe_db_label(db),
        "backend": backend,
        "count": len(runs),
        "runs": [
            {
                "id": r["id"],
                "name": r["name"],
                "mode": r.get("mode", "recorded"),
                "status": r["status"],
                "decision": r.get("decision"),
                "evidence_status": r.get("evidence_status"),
                "parent_run_id": r.get("parent_run_id"),
                "span_count": r.get("span_count", 0),
                "latency_ms": r.get("latency_ms", 0.0),
            }
            for r in runs
        ],
    }


def _inspect_run(db: str | Path, run_id: str) -> Document:
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("Expected non-empty run_id")
    store = _open_store(db)
    try:
        run = store.get_run(run_id)
    finally:
        store.close()
    if run is None:
        raise KeyError(f"Unknown run_id: {run_id}")
    return {
        "id": run.id,
        "name": run.name,
        "mode": run.mode,
        "status": run.status,
        "parent_run_id": run.parent_run_id,
        "forked_from_span_id": run.forked_from_span_id,
        "decision": run.decision,
        "evidence_status": run.evidence_status,
        "latency_ms": run.latency_ms,
        "spans": [
            {
                "seq": s.seq,
                "id": s.id,
                "parent_id": s.parent_id,
                "name": s.name,
                "kind": s.kind,
                "effect": s.effect,
                "status": s.status,
                "model": s.model,
                "overridden": s.overridden,
                "replayed_from_span_id": s.replayed_from_span_id,
                "input": s.input,
                "output": s.output,
                "error": s.error,
            }
            for s in run.spans
        ],
    }


def _diff_runs(db: str | Path, original_run_id: str, experiment_run_id: str) -> Document:
    if not isinstance(original_run_id, str) or not isinstance(experiment_run_id, str):
        raise ValueError("Expected string run IDs")
    store = _open_store(db)
    try:
        left = store.get_run(original_run_id)
        right = store.get_run(experiment_run_id)
    finally:
        store.close()
    if left is None:
        raise KeyError(f"Unknown original_run_id: {original_run_id}")
    if right is None:
        raise KeyError(f"Unknown experiment_run_id: {experiment_run_id}")
    return compare_runs(left, right)


def _suggest_fixes(db: str | Path, run_id: str, limit: int = 5) -> Document:
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("Expected non-empty run_id")
    if type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError("Expected integer limit between 1 and 20")
    store = _open_store(db)
    try:
        run = store.get_run(run_id)
    finally:
        store.close()
    if run is None:
        raise KeyError(f"Unknown run_id: {run_id}")
    suggestions = rank_suspect_spans(run, limit=limit)
    return {
        "run_id": run.id,
        "name": run.name,
        "decision": run.decision,
        "evidence_status": run.evidence_status,
        "suggestions": suggestions,
    }


def main(config: Optional[Path] = None, db: Optional[str | Path] = None) -> int:
    """Run until the local client closes stdin. Reserve stdout for MCP messages."""
    try:
        settings = load(config)
        starters = settings.starters
    except (OSError, ValueError) as exc:
        print(f"Invalid Vitryc configuration: {exc}", file=sys.stderr)
        return 2
    try:
        fastmcp = import_module("mcp.server.fastmcp")
    except ModuleNotFoundError as exc:
        if exc.name != "mcp":
            raise
        print("Install the optional MCP SDK: python -m pip install 'mcp>=1.30,<2'", file=sys.stderr)
        return 2

    server = fastmcp.FastMCP("Vitryc")
    hints = import_module("mcp.types").ToolAnnotations(readOnlyHint=True, openWorldHint=False)
    # Prevent Pydantic from coercing true or false into a time of 1 or 0.
    cutoff = import_module("pydantic").Field(strict=True, ge=0, le=MAX_CLOCK)
    limit_field = import_module("pydantic").Field(strict=True, ge=1, le=100)
    suggest_limit_field = import_module("pydantic").Field(strict=True, ge=1, le=20)

    @server.tool(annotations=hints)
    def list_starters() -> Document:
        """List the built-in starter names allowed by the local operator."""
        return {"starters": list(starters)}

    @server.tool(annotations=hints)
    def verify_example(
        starter: str, at: Annotated[int, cutoff], known: Annotated[int, cutoff]
    ) -> Document:
        """Check a built-in sample at inclusive occurrence (at) and observation (known) cutoffs."""
        return _verify(starters, starter, at, known, parameters=settings.policies.get(starter))

    @server.tool(annotations=hints)
    def verify_trace(
        starter: str, trace: Document, at: Annotated[int, cutoff], known: Annotated[int, cutoff]
    ) -> Document:
        """Check {run, model, events} against a starter's contract.

        Occurrence (at) and observation (known) cutoffs are inclusive.
        """
        return _verify(
            starters, starter, at, known, trace, parameters=settings.policies.get(starter)
        )

    @server.tool(annotations=hints)
    def verify_coding_delivery(bundle: Document) -> Document:
        """Audit a coding agent's git diff and test receipts against approved paths & frozen suites."""
        return _verify_coding_delivery(bundle)

    @server.tool(annotations=hints)
    def evaluate_policy_rules(rules: Document, facts: Document) -> Document:
        """Evaluate a facts dict against declarative Vitryc policy rules (clear / violation / unknown)."""
        return _evaluate_policy_rules(rules, facts)

    db_target = _resolve_db_target(db)
    if db_target is not None:

        @server.tool(annotations=hints)
        def list_runs(limit: Annotated[int, limit_field] = 20) -> Document:
            """List recorded agent runs and guarded forks from PostgreSQL 17 or local store."""
            return _list_runs(db_target, limit=limit)

        @server.tool(annotations=hints)
        def inspect_run(run_id: str) -> Document:
            """Inspect every span, side-effect label, override, and decision in one recorded run."""
            return _inspect_run(db_target, run_id)

        @server.tool(annotations=hints)
        def diff_runs(original_run_id: str, experiment_run_id: str) -> Document:
            """Compare an original run against a forked replay side by side (decisions, path, spans)."""
            return _diff_runs(db_target, original_run_id, experiment_run_id)

        @server.tool(annotations=hints)
        def suggest_fixes(
            run_id: str, limit: Annotated[int, suggest_limit_field] = 5
        ) -> Document:
            """Rank suspect upstream spans and return candidate counterfactual fix overrides."""
            return _suggest_fixes(db_target, run_id, limit=limit)

    server.run(transport="stdio")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, help="Operator-owned Vitryc configuration")
    parser.add_argument(
        "--db",
        type=str,
        default=None,
        help="PostgreSQL 17 DSN (or VITRYC_STUDIO_DSN env) or local traces DB for run inspection",
    )
    parsed = parser.parse_args()
    raise SystemExit(main(parsed.config, parsed.db))
