"""Screen explicit upstream edits. Results are leads for inspection, not causal proofs."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
import json

from vitryc.execution import ExecutionStore, RunRecord, SpanRecord
from vitryc.sdk import Vitryc
from .differential import Question, compare, path, support
from .experiments import _check_trial, _same, _target, _trial


def _requests(run: RunRecord, after: int) -> list:
    return [
        [s.name, s.model, s.input, s.context]
        for s in run.spans
        if s.seq > after and s.kind == "model" and s.status == "ok"
    ]


def _envelope(output: dict) -> str | None:
    # SDK adapters mark compatible clients that omit the native object/type tag.
    provider = output.get("_provider")
    if provider in (None, "openai", "open_weights"):
        obj = output.get("object")
        tagged = provider in ("openai", "open_weights") and "object" not in output
        if (obj == "chat.completion" or tagged) and isinstance(output.get("choices"), list):
            return "chat.completion"
        if (obj == "response" or tagged) and (
            isinstance(output.get("output"), list) or isinstance(output.get("output_text"), str)
        ):
            return "response"
    if provider == "google" and (
        isinstance(output.get("candidates"), list) or isinstance(output.get("text"), str)
    ):
        return "google.generate_content"
    if isinstance(output.get("content"), list):
        if provider == "anthropic" and output.get("type", "message") == "message":
            return "message"
        if (
            provider is None
            and output.get("type") == "message"
            and output.get("role") == "assistant"
        ):
            return "message"
    return None


def _comparison_output(span: SpanRecord):
    """Ignore only per-call metadata, never recursively strip keys from model content."""
    output = span.output
    if span.kind != "model" or not isinstance(output, dict):
        return output
    envelope = _envelope(output)
    if envelope is None:
        return output
    volatile = {"id", "_request_id", "request_id", "usage"}
    if envelope == "chat.completion":
        volatile.add("created")
    elif envelope == "response":
        volatile.update(("created_at", "completed_at"))
    elif envelope == "google.generate_content":
        volatile.update(("response_id", "usage_metadata", "create_time"))
    result = {key: value for key, value in output.items() if key not in volatile}
    if envelope == "response" and isinstance(output.get("output"), list):
        # Responses also assigns fresh IDs to generated messages. Leave tool references intact.
        result["output"] = [
            {k: v for k, v in item.items() if k != "id"}
            if isinstance(item, dict) and item.get("type") == "message"
            else item
            for item in output["output"]
        ]
    return result


def _observations(run: RunRecord, after: int) -> list:
    # Strict on purpose. A noisy downstream read is a confounder, not proof of a fix.
    return [[s.input, s.context, _comparison_output(s)] for s in run.spans if s.seq > after]


def _plan(root: RunRecord, candidates: dict) -> list:
    if type(candidates) is not dict or not 1 <= len(candidates) <= 4:
        raise ValueError("Supply 1–4 span ID to replacement output pairs")
    result = []
    for span_id, replacement in candidates.items():
        span = _target(root, span_id)
        if span.kind not in ("retrieval", "tool") or not _requests(root, span.seq):
            raise ValueError("Choose a read before an observed model call")
        # Snapshot all proposals before spending the first replay, including nested data.
        snapshot = json.loads(json.dumps(replacement, allow_nan=False))
        if snapshot != replacement or _same(snapshot, span.output):
            raise ValueError("Use a different JSON output with string object keys")
        result.append((span, snapshot))
    return result


def screen(
    store: ExecutionStore,
    run_id: str,
    *,
    agent: Callable,
    client: Vitryc,
    question: Question,
    evidence: dict,
    candidates: dict,
) -> dict:
    """Run two rounds per candidate, each with a no-op, a same-output sham and one edit.

    Up to 24 forks. Downstream reads may execute live. Only use authorized, deterministic
    runners and non-sensitive inputs. A recorded runner error makes that candidate inconclusive.
    """
    root = store.get_run(run_id)
    if root is None:
        raise KeyError(run_id)
    evidence = deepcopy(evidence)
    base = compare(client, question, evidence, root)
    if base["runs"][0]["support"] != "contradicted":
        return {
            "status": "abstained",
            "reason": "need_contradicted_baseline",
            "candidates": [],
            "comparison": base,
        }
    plan = _plan(root, candidates)
    trials = []
    results = []
    for span, replacement in plan:
        entry = {
            "span": span.id,
            "seq": span.seq,
            "name": span.name,
            "status": "inconclusive",
            "reason": None,
            "trials": [],
        }
        results.append(entry)
        edits = []
        for index in range(2):
            # Reverse the order in round two. The final fresh control can expose carry-over.
            conditions = [
                ("control", {}),
                ("sham", {"output": span.output}),
                ("edit", {"output": replacement}),
            ]
            if index:
                conditions.reverse()
            for kind, change in conditions:
                trial = _trial(store, root, agent, span, change)
                trials.append(trial)
                problem = _check_trial(root, trial, span, change)
                if (
                    problem is None
                    and kind != "edit"
                    and (
                        not _same(root.decision, trial.decision)
                        or path(root) != path(trial)
                        or not _same(_observations(root, span.seq), _observations(trial, span.seq))
                    )
                ):
                    problem = "unstable_control"
                entry["trials"].append(
                    {"round": index + 1, "condition": kind, "run": trial.id, "excluded": problem}
                )
                if problem:
                    entry["reason"] = problem
                    break
                if kind == "edit":
                    edits.append(trial)
            if entry["reason"]:
                break
        if entry["reason"]:
            continue
        first, second = edits
        if (
            path(first) != path(second)
            or not _same(first.decision, second.decision)
            or not _same(_observations(first, span.seq), _observations(second, span.seq))
        ):
            entry["reason"] = "unstable_edit"
        elif _same(first.decision, root.decision):
            entry["status"] = "decision_unchanged"
        elif support(first.decision, base["reference"]["status"], question) != "supported":
            entry["reason"] = "unsupported_change"
        elif not _requests(first, span.seq) or _same(
            _requests(first, span.seq), _requests(root, span.seq)
        ):
            entry["reason"] = "no_changed_model_request"
        else:
            entry["status"] = "lead"
    report = compare(client, question, evidence, root, *trials)
    return {"status": "screened", "candidates": results, "comparison": report}


# Developer-facing name for sham-controlled counterfactual bisect across recorded steps.
causal_bisect = screen
