"""Bounded single-variable experiments over trusted, instrumented runners."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from copy import deepcopy
import json

from vitryc.adapters import _id
from vitryc.execution import ExecutionStore, RunRecord, SpanRecord, fork_run
from vitryc.sdk import Vitryc
from .differential import Question, compare, measured, path


def _same(a, b) -> bool:
    # Python equality collapses True and 1. Compare the actual recorded JSON types.
    return json.dumps(a, sort_keys=True, allow_nan=False) == json.dumps(
        b, sort_keys=True, allow_nan=False
    )


def _target(root: RunRecord, span_id: str) -> SpanRecord:
    if not measured(root) or root.mode != "recorded":
        raise ValueError("Choose a completed original")
    span = next((s for s in root.spans if s.id == span_id), None)
    if (
        not span
        or span.effect != "read"
        or span.parent_id is not None
        or any(s.parent_id == span_id for s in root.spans)
    ):
        raise ValueError("Choose an exact top-level read span without children")
    return span


def _check_trial(root: RunRecord, trial: RunRecord, span: SpanRecord, change: dict) -> str | None:
    """Check observable comparability; this cannot rule out hidden state or a lying provider."""
    if trial.mode != "reexecution" or not measured(trial):
        return "incomplete"
    if trial.parent_run_id != root.id or trial.forked_from_span_id != span.id:
        return "wrong_fork"
    if not _same(trial.overrides, {span.id: change} if change else {}):
        return "unexpected_override"
    if [s.seq for s in trial.spans if s.overridden] != ([span.seq] if change else []):
        return "intervention_not_applied"
    prefix = [s for s in root.spans if s.seq < span.seq]
    replay = [s for s in trial.spans if s.seq < span.seq]
    if len(prefix) != len(replay) or any(
        b.replayed_from_span_id != a.id
        or b.status != "replayed"
        or a.seq != b.seq
        or not _same([a.input, a.output, a.context], [b.input, b.output, b.context])
        for a, b in zip(prefix, replay)
    ):
        return "prefix_drift"
    step = next((s for s in trial.spans if s.seq == span.seq), None)
    if (
        not step
        or step.status != "ok"
        or step.parent_id is not None
        or (step.name, step.kind, step.effect) != (span.name, span.kind, span.effect)
    ):
        return "target_drift"
    expected = span.input
    if "model" in change:
        expected = {**span.input, "kwargs": {**span.input["kwargs"], "model": change["model"]}}
    if step.model != change.get("model", span.model) or not _same(
        [step.input, step.context], [expected, span.context]
    ):
        return "input_drift"
    if "output" in change and not _same(step.output, change["output"]):
        return "output_drift"
    if not change and (
        not _same(trial.decision, root.decision)
        or path(trial) != path(root)
        # Provider envelopes include fresh IDs and timestamps even on stable decisions.
        or (span.kind != "model" and not _same(step.output, span.output))
    ):
        return "control_drift"
    return None


def _trial(store, root, agent, span, change):
    failed_id = None

    def capture_failure(event):
        nonlocal failed_id
        if event["type"] == "run.finished" and event["payload"]["status"] == "error":
            failed_id = event["run_id"]

    try:
        return fork_run(
            store,
            root.id,
            agent_fn=agent,
            from_span=span.id,
            overrides={span.id: change} if change else {},
            allow_side_effects=False,
            on_event=capture_failure,
        )
    except Exception:
        # fork_run saves the trace and emits its ID before re-raising a runner error.
        # Never guess from the latest run or swallow a fork/storage failure.
        trial = store.get_run(failed_id) if failed_id else None
        if trial is None or trial.status != "error":
            raise
        return trial


def model_matrix(
    store: ExecutionStore,
    run_id: str,
    *,
    agent: Callable,
    span_id: str,
    models: Sequence[str],
    client: Vitryc,
    question: Question,
    evidence: dict,
    repeats: int = 1,
) -> dict:
    """Run an unchanged control and 1–8 alternative model requests per round.

    Calls the supplied agent, including downstream reads. These may be billable.
    Recorded runner errors are incomplete trials. A failed control stops further calls
    and invalidates the whole series.
    """
    if type(repeats) is not int or not 1 <= repeats <= 5:
        raise ValueError("Choose 1–5 rounds")
    if not isinstance(models, (list, tuple)) or not 1 <= len(models) <= 8:
        raise ValueError("Supply 1–8 model IDs")
    choices = [_id(m) for m in models]
    root = store.get_run(run_id)
    if root is None:
        raise KeyError(run_id)
    evidence = deepcopy(evidence)
    compare(client, question, evidence, root)
    span = _target(root, span_id)
    if (
        span.kind != "model"
        or not span.model
        or not isinstance(span.input, dict)
        or not isinstance(span.input.get("kwargs"), dict)
        or span.input["kwargs"].get("model") != span.model
    ):
        raise ValueError("The recorded call must pass model by keyword")
    if len(set([span.model, *choices])) != len(choices) + 1:
        raise ValueError("Use distinct alternatives; the original is already the control")
    trials = []
    observations = []
    stop = False
    for index in range(repeats):
        for model in [span.model, *choices]:
            change = {} if model == span.model else {"model": model}
            trial = _trial(store, root, agent, span, change)
            reason = _check_trial(root, trial, span, change)
            output = next((s.output for s in trial.spans if s.seq == span.seq), None)
            reported = output.get("model") if isinstance(output, dict) else None
            trials.append(trial)
            observations.append(
                {
                    "round": index + 1,
                    "requested": model,
                    "reported": reported if isinstance(reported, str) else None,
                    "control": not change,
                    "run": trial.id,
                    "excluded": reason,
                }
            )
            if reason and not change:
                stop = True
                break
        if stop:
            break
    report = compare(client, question, evidence, root, *trials)
    if stop:
        for observation in observations:
            observation["excluded"] = observation["excluded"] or "unstable_control"
    return {
        "comparison": report,
        "trials": observations,
        "stopped": stop,
        "planned": repeats * (1 + len(choices)),
    }
