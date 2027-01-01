"""Shared, single-responsibility primitives for Vitryc attribution and counterfactual audits.

Keeps run lookup, runner resolution, blocked-write counting, and policy coercion DRY
across ``attribution.py``, ``evidence_audit.py``, ``worker.py``, and ``src/studio/api/server.py``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from vitryc.execution import RUNNERS, ExecutionStore, RunRecord, RunnerRegistry
from vitryc.rules.builder import Policy


def coerce_optional_policy(policy: Policy | Mapping[str, Any] | None) -> Policy | None:
    """Normalize an optional ``Policy`` or shorthand dict via ``Policy.coerce``."""
    return None if policy is None else Policy.coerce(policy)


def blocked_write_count(run: RunRecord) -> int:
    """Return the number of write/external spans stopped by Write Lock in ``run``."""
    return sum(
        1
        for span in run.spans
        if span.effect in ("write", "external") and span.status == "blocked"
    )


def resolve_run(
    run_or_id: RunRecord | str,
    store: ExecutionStore | None = None,
) -> RunRecord:
    """Accept either a ``RunRecord`` directly or a ``run_id`` + ``store``."""
    if isinstance(run_or_id, RunRecord):
        return run_or_id
    if store is None:
        raise ValueError("Supply an ExecutionStore when passing a run_id string")
    found = store.get_run(run_or_id)
    if found is None:
        raise KeyError(f"Unknown run: {run_or_id}")
    return found


def resolve_runner(
    run: RunRecord,
    registry: RunnerRegistry | None = None,
) -> tuple[str, Callable[[], Any] | None]:
    """Look up the registered replay runner for ``run`` by metadata tag or run name."""
    active_registry = registry if registry is not None else RUNNERS
    runner_name = str(run.metadata.get("vitryc_runner") or run.name)
    return runner_name, active_registry.get(runner_name)
