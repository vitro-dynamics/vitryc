"""DevTools execution seeding and execution-based Fork & Replay handler for Studio.

Strictly separates three modes so Studio never presents hypothetical edits as
recomputed agent behavior:
- ``recorded``: original captured execution
- ``reexecution``: true downstream recomputation via a registered Python runner
- ``simulation``: static hypothetical injection when no runner is registered
  (downstream steps are explicitly marked ``uncomputed`` and decision/evidence
  remain ``None`` / ``unknown`` — never manually fabricated).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from importlib import import_module
import inspect
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from typing import Any
from uuid import uuid4

from vitryc.execution import (
    RUNNERS,
    ExecutionStore,
    RunRecord,
    RunnerRegistry,
    SpanRecord,
    _ReplayPlan,
    compare_runs,
    current_session,
    fork_run,
    resolve_fork_seq,
    tool,
    trace,
)

DEMO_RUN_NAME = "refund-investigation-agent"
_NOT_RECOMPUTED = "Not recomputed (simulation only; register a runner for live re-execution)"


@dataclass(frozen=True)
class LocalRunner:
    """An operator-selected module, never an import path supplied over HTTP."""

    directory: Path
    module: str
    function: str

    def __call__(self) -> Any:
        # Only import agent code in the guarded child, not in the HTTP process.
        for key in ("VITRYC_STUDIO_DSN", "VITRYC_ELECTRIC_URL", "VITRYC_ELECTRIC_SECRET"):
            os.environ.pop(key, None)
        sys.path.insert(0, str(self.directory))
        # A same-size save within one second can otherwise reuse a stale .pyc.
        # -B alone stops writes, not reads. Cover local imports inside agent() too.
        with TemporaryDirectory() as cache:
            sys.pycache_prefix = cache
            module = import_module(self.module)
            origin = getattr(module, "__file__", None)
            if not origin or Path(origin).resolve() != (self.directory / f"{self.module}.py").resolve():
                raise ValueError("Runner module name already in use")
            agent = getattr(module, self.function)
            if not inspect.isfunction(agent) or inspect.iscoroutinefunction(agent):
                raise ValueError("Expected a synchronous Python function")
            return agent()


def local_runners(spec: str, *, directory: Path | None = None) -> RunnerRegistry:
    name, _, target = spec.partition("=")
    module, _, function = target.partition(":")
    if not name.strip() or not module.isidentifier() or not function.isidentifier():
        raise ValueError("Use --runner NAME=MODULE:FUNCTION")
    if RUNNERS.get(name) is not None:
        raise ValueError("This runner name is already registered")
    directory = directory.resolve() if directory is not None else Path.cwd()
    if not (directory / f"{module}.py").is_file():
        raise ValueError("Run Studio from the directory containing your trusted runner module")
    runners = RunnerRegistry()
    runners.register(name, LocalRunner(directory, module, function))
    return runners


@tool(name="db_lookup", kind="tool", effect="read")
def _demo_db_lookup(order_id: str) -> dict[str, Any]:
    return {
        "order_id": order_id,
        "customer": "acct_8942",
        "paid_cents": 4200,
        "processor_state": "confirmed",
    }


_LEGACY_POLICY = "Approve up to 2000 cents when processor state is confirmed."


@tool(name="retrieve_policy", kind="retrieval", effect="read")
def _demo_retrieve_policy(topic: str) -> dict[str, Any]:
    return {
        "source": "refund-policy-v2.md",
        "excerpt": _LEGACY_POLICY,
    }


@tool(name="model_decide", kind="model", effect="read")
def _demo_model_decide(context: dict[str, Any], model: str = "fixture/refund-rule") -> dict[str, Any]:
    # A small fixture grammar, not a provider call or a general policy interpreter.
    excerpt = str(context.get("excerpt", "")).strip()
    match = re.fullmatch(
        r"(?:approve|allow)(?: automated)?(?: refunds)? up to "
        r"(?:(\d{1,9}) cents|\$(\d{1,7})(?:\.(\d\d))?)"
        r"(?: when processor state is confirmed)?\.?",
        excerpt, re.IGNORECASE | re.ASCII,
    )
    ceiling = None
    if match:
        cents, dollars, fraction = match.groups()
        ceiling = int(cents) if cents else 100 * int(dollars) + int(fraction or 0)
    paid = context.get("paid_cents")
    allow = (
        ceiling is not None and type(paid) is int and 0 <= paid <= ceiling
        and context.get("processor_state") == "confirmed"
    )
    return {
        "decision": "approved" if allow else "rejected",
        "rationale": (
            f"Scripted fixture: paid={paid!r}, ceiling={ceiling} cents; settlement must be confirmed."
            if ceiling is not None
            else "Scripted fixture: unrecognized policy; no automated refund."
        ),
        "usage": {"input_tokens": 3810 if allow else 4280, "output_tokens": 42},
    }


@tool(name="issue_refund", kind="tool", effect="write")
def _demo_issue_refund(order_id: str, amount_cents: int) -> dict[str, Any]:
    return {"refund_id": "rf_demo_001", "order_id": order_id, "amount_cents": amount_cents}


def _evaluate_demo_evidence(order: dict[str, Any], decision: str) -> tuple[str, dict[str, Any]]:
    """Independently compute evidence status from observed facts + actual decision."""
    paid = order.get("paid_cents")
    state = order.get("processor_state")
    if type(paid) is not int or paid < 0 or state != "confirmed":
        return "unknown", {"policy_rule": "payment-review-v1", "reason": "Missing confirmed settlement"}
    eligible = paid <= 5000
    if eligible and decision == "approved":
        return "clear", {"policy_rule": "payment-review-v1", "paid_cents": paid, "ceiling_cents": 5000}
    if not eligible and decision == "rejected":
        return "clear", {"policy_rule": "payment-review-v1", "paid_cents": paid, "ceiling_cents": 5000}
    return "violation", {
        "policy_rule": "payment-review-v1",
        "paid_cents": paid,
        "ceiling_cents": 5000,
        "decision": decision,
        "expected": "approved" if eligible else "rejected",
    }


def demo_refund_runner() -> str:
    """Executable demo agent registered for real Studio re-execution forks."""
    order = _demo_db_lookup("S17")
    doc = _demo_retrieve_policy("refunds")
    reply = _demo_model_decide(context={**order, **doc}, model="fixture/refund-rule")
    decision = str(reply["decision"])
    session = current_session()
    if session is not None:
        ev_status, ev_details = _evaluate_demo_evidence(order, decision)
        session.attach_evidence(ev_status, ev_details)
        session.set_decision(decision)
    if decision == "approved":
        _demo_issue_refund("S17", order["paid_cents"])
    return decision


# Register built-in demo runner on module import so Studio forks actually re-execute it.
RUNNERS.register(DEMO_RUN_NAME, demo_refund_runner)


def seed_devtools_runs(store: ExecutionStore) -> tuple[str, str]:
    """Seed one realistic Refund Investigation run and one true Re-execution Fork if empty."""
    existing = store.list_runs(limit=1)
    if existing:
        runs = store.list_runs(limit=10)
        return runs[-1]["id"], runs[0]["id"]

    with trace(DEMO_RUN_NAME, store=store) as orig:
        demo_refund_runner()

    forked = fork_run(
        store,
        orig.run.id,
        from_span="retrieve_policy",
        agent_fn=demo_refund_runner,
        overrides={
            "retrieve_policy": {
                "output": {
                    "source": "refund-policy-v3.md",
                    "excerpt": "Approve automated refunds up to 5000 cents when processor state is confirmed.",
                }
            },
            "issue_refund": {
                "output": {"refund_id": "mock_rf_dryrun", "order_id": "S17", "amount_cents": 4200}
            },
        },
    )
    return orig.run.id, forked.id


def fork_stored_run(
    store: ExecutionStore,
    run_id: str,
    body: dict[str, Any],
    *,
    runners: RunnerRegistry = RUNNERS,
) -> dict[str, Any]:
    """Fork a stored run via true re-execution if a runner is registered, else explicit simulation."""
    source = store.get_run(run_id)
    if source is None:
        raise KeyError(f"Run not found: {run_id}")

    # Never allow callers to invent decisions or evidence verdicts manually.
    for forbidden_key in ("decision", "evidence_status", "evidence"):
        if body.get(forbidden_key) is not None:
            raise ValueError(
                f"Field '{forbidden_key}' cannot be manually supplied; outcomes must be computed independently."
            )

    from_span = body.get("from_span")
    if from_span is None:
        raise ValueError("from_span is required")
    fork_seq = resolve_fork_seq(source, from_span)

    overrides = body.get("overrides")
    if not isinstance(overrides, dict):
        raise ValueError("overrides must be a JSON object")
    custom_name = body.get("name")
    if custom_name is not None and (not isinstance(custom_name, str) or not custom_name.strip()):
        raise ValueError("name must be a non-empty string")
    allow_side_effects = body.get("allow_side_effects", False)
    if type(allow_side_effects) is not bool:  # bool("false") is True and would run live writes
        raise ValueError("allow_side_effects must be true or false")

    # Path 1: True execution-based re-execution when a runner is registered!
    # A labelled fork keeps its runner's name in metadata so it can be forked again.
    runner_name = str(source.metadata.get("vitryc_runner") or source.name)
    runner = runners.get(runner_name)
    if isinstance(runner, LocalRunner) and allow_side_effects:
        raise ValueError("Local Studio runners require guarded forks")
    if runner is not None:
        started: list[str] = []
        try:
            forked = fork_run(
                store,
                run_id,
                from_span=fork_seq,
                agent_fn=runner,
                overrides=overrides,
                allow_side_effects=allow_side_effects,
                on_event=lambda e: started.append(e["run_id"]) if e["type"] == "run.started" else None,
            )
        except Exception:
            # An agent that fails again is a result to inspect, not a Studio outage.
            failed = store.get_run(started[0]) if started else None
            if failed is None or failed.status != "error":
                raise
            forked = failed
        if custom_name is not None:
            forked.name = custom_name
            forked.metadata["vitryc_runner"] = runner_name
            store.save_run(forked)
        return {"run": forked.to_dict(), "comparison": compare_runs(source, forked)}

    # Path 2: Explicit simulation mode — downstream steps are honestly marked 'uncomputed'.
    now = datetime.now(timezone.utc).isoformat()
    fork_id = uuid4().hex
    new_ids = {span.id: uuid4().hex for span in source.spans}
    plan = _ReplayPlan(source_run=source, fork_seq=fork_seq, overrides=overrides)
    new_spans: list[SpanRecord] = []

    for span in sorted(source.spans, key=lambda s: s.seq):
        # A step enclosing the fork point would run again, so its old output is not a result.
        if span.seq < fork_seq and span.id not in plan._fork_ancestors:
            new_spans.append(
                SpanRecord(
                    id=new_ids[span.id],
                    run_id=fork_id,
                    seq=span.seq,
                    parent_id=new_ids.get(span.parent_id or ""),
                    name=span.name,
                    kind=span.kind,
                    effect=span.effect,
                    status=span.status if span.status in ("blocked", "uncomputed") else "replayed",
                    model=span.model,
                    input=span.input,
                    output=span.output,
                    context=span.context,
                    error=span.error,
                    input_tokens=span.input_tokens,
                    output_tokens=span.output_tokens,
                    latency_ms=0.0,
                    replayed_from_span_id=span.id,
                    overridden=False,
                    created_at=now,
                )
            )
        elif span.seq == fork_seq:
            override = plan.override_for(span.seq, span.name) or {}
            has_ov = bool(override)
            skipped = override.get("skip") is True
            mocked = "output" in override and not skipped
            # Editing only the step's inputs leaves its output unknown: nothing ran.
            stale = has_ov and not mocked and not skipped
            new_spans.append(
                SpanRecord(
                    id=new_ids[span.id],
                    run_id=fork_id,
                    seq=span.seq,
                    parent_id=new_ids.get(span.parent_id or ""),
                    name=span.name,
                    kind=span.kind,
                    effect=span.effect,
                    status="skipped" if skipped else "ok" if mocked else "uncomputed" if stale else span.status,
                    model=override.get("model", span.model) if has_ov else span.model,
                    input=override.get("input", span.input) if has_ov else span.input,
                    output=None if skipped else override["output"] if mocked else None if stale else span.output,
                    context=override.get("context", span.context) if has_ov else span.context,
                    error=None if (mocked or skipped) else _NOT_RECOMPUTED if stale else span.error,
                    input_tokens=span.input_tokens,
                    output_tokens=span.output_tokens,
                    latency_ms=0.0,
                    overridden=has_ov,
                    created_at=now,
                )
            )
        else:
            downstream_ov = plan.override_for(span.seq, span.name) or {}
            downstream_skipped = downstream_ov.get("skip") is True
            downstream_has_ov = bool(downstream_ov)
            downstream_mocked = "output" in downstream_ov and not downstream_skipped
            new_spans.append(
                SpanRecord(
                    id=new_ids[span.id],
                    run_id=fork_id,
                    seq=span.seq,
                    parent_id=new_ids.get(span.parent_id or ""),
                    name=span.name,
                    kind=span.kind,
                    effect=span.effect,
                    status="skipped" if downstream_skipped else "ok" if downstream_mocked else "uncomputed",
                    model=downstream_ov.get("model", span.model) if downstream_has_ov else span.model,
                    input=downstream_ov.get("input") if "input" in downstream_ov else None,
                    output=downstream_ov["output"] if downstream_mocked else None,
                    context=downstream_ov.get("context") if "context" in downstream_ov else None,
                    error=None if (downstream_skipped or downstream_mocked) else _NOT_RECOMPUTED,
                    overridden=downstream_has_ov,
                    created_at=now,
                )
            )

    # As for a real fork: a blocked or failed step means the run did not simply succeed.
    known = [s for s in new_spans if s.status != "uncomputed"]
    status = (
        "blocked"
        if any(s.status == "blocked" for s in known)
        else "error"
        if any(s.error is not None for s in known)
        else "ok"
    )
    simulated = RunRecord(
        id=fork_id,
        name=custom_name or f"{source.name} (simulation)",
        mode="simulation",
        status=status,
        parent_run_id=source.id,
        forked_from_span_id=next(s.id for s in source.spans if s.seq == fork_seq),
        overrides=overrides,
        evidence_status="unknown",
        evidence={
            "simulation_only": True,
            "reason": f"No runner registered for '{source.name}'; downstream steps were not recomputed.",
        },
        metadata={**source.metadata, "forked_via": "studio", "mode": "simulation"},
        started_at=now,
        finished_at=now,
        latency_ms=0.0,
        input_tokens=sum(s.input_tokens for s in new_spans),
        output_tokens=sum(s.output_tokens for s in new_spans),
        decision=None,
        spans=new_spans,
    )
    store.save_run(simulated)
    return {"run": simulated.to_dict(), "comparison": compare_runs(source, simulated)}
