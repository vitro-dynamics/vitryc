"""Read-only Vitryc tools over MCP stdio. The official SDK is optional.

Supports both policy/bitemporal verification (``list_starters``, ``verify_example``,
``verify_trace``) and—when launched with ``--db <traces.sqlite3>``—coding-agent
execution inspection (``list_runs``, ``inspect_run``, ``diff_runs``).
"""

import argparse
from importlib import import_module
from pathlib import Path
import sys
from typing import Annotated, Optional

from vitryc import ExecutionStore, Vitryc, compare_runs, use_cases
from vitryc.adapters import _fields
from vitryc.playback import MAX_CLOCK
from vitryc.settings import load
from vitryc.types import Document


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


def _list_runs(db: Path, limit: int = 20) -> Document:
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("Expected integer limit between 1 and 100")
    store = ExecutionStore(db)
    runs = store.list_runs()[:limit]
    return {
        "db": str(db),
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


def _inspect_run(db: Path, run_id: str) -> Document:
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("Expected non-empty run_id")
    store = ExecutionStore(db)
    run = store.get_run(run_id)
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


def _diff_runs(db: Path, original_run_id: str, experiment_run_id: str) -> Document:
    if not isinstance(original_run_id, str) or not isinstance(experiment_run_id, str):
        raise ValueError("Expected string run IDs")
    store = ExecutionStore(db)
    left = store.get_run(original_run_id)
    right = store.get_run(experiment_run_id)
    if left is None:
        raise KeyError(f"Unknown original_run_id: {original_run_id}")
    if right is None:
        raise KeyError(f"Unknown experiment_run_id: {experiment_run_id}")
    return compare_runs(left, right)


def main(config: Optional[Path] = None, db: Optional[Path] = None) -> int:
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

    if db is not None:
        db_path = Path(db).expanduser().resolve()

        @server.tool(annotations=hints)
        def list_runs(limit: Annotated[int, limit_field] = 20) -> Document:
            """List recorded agent runs and guarded forks from the local Vitryc SQLite store."""
            return _list_runs(db_path, limit=limit)

        @server.tool(annotations=hints)
        def inspect_run(run_id: str) -> Document:
            """Inspect every span, side-effect label, override, and decision in one recorded run."""
            return _inspect_run(db_path, run_id)

        @server.tool(annotations=hints)
        def diff_runs(original_run_id: str, experiment_run_id: str) -> Document:
            """Compare an original run against a forked replay side by side (decisions, path, spans)."""
            return _diff_runs(db_path, original_run_id, experiment_run_id)

    server.run(transport="stdio")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, help="Operator-owned Vitryc configuration")
    parser.add_argument(
        "--db", type=Path, default=None, help="Local SQLite ExecutionStore for coding-agent run inspection"
    )
    parsed = parser.parse_args()
    raise SystemExit(main(parsed.config, parsed.db))
