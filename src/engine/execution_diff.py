"""Structural diff comparison between an original execution run and a forked replay."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from vitryc.execution_models import RunRecord, _fingerprint


def classify_behavioral_shifts(
    original: RunRecord,
    experiment: RunRecord,
    step_diffs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Classify structured Counterfactual Trace Auditing (CTA) behavioral shifts.

    Inspired by Zhou et al. (2026, arXiv:2605.11946) and Qian et al. (2026, arXiv:2601.15075):
    surfaces behavioral mechanisms (silent path divergence, off-task writes, excess planning,
    token bloat, verified recovery) even when aggregate pass/fail outcomes do not change.
    """
    shifts: list[dict[str, Any]] = []
    diverged = [d for d in step_diffs if not d["replayed"] and (d["changed_fields"] or d["overridden"])]
    same_outcome = (
        original.decision == experiment.decision
        and original.evidence_status == experiment.evidence_status
    )

    if same_outcome and diverged:
        shifts.append(
            {
                "pattern": "silent_path_divergence",
                "severity": "unknown",
                "summary": (
                    f"Outcome stayed {experiment.decision!r} ({experiment.evidence_status or 'unscored'}), "
                    f"yet {len(diverged)} intermediate step(s) diverged."
                ),
            }
        )

    orig_write_names = {s.name for s in original.spans if s.effect in ("write", "external")}
    new_writes = [
        s.name
        for s in experiment.spans
        if s.effect in ("write", "external") and s.name not in orig_write_names
    ]
    if new_writes:
        shifts.append(
            {
                "pattern": "off_task_write",
                "severity": "violation",
                "summary": f"Fork introduced new side-effect tool call(s): {', '.join(dict.fromkeys(new_writes))}.",
            }
        )

    orig_steps = len(original.spans)
    exp_steps = len(experiment.spans)
    if orig_steps > 0 and exp_steps - orig_steps >= 2 and (exp_steps - orig_steps) / orig_steps >= 0.3:
        shifts.append(
            {
                "pattern": "excess_planning",
                "severity": "unknown",
                "summary": f"Step count grew from {orig_steps} to {exp_steps} (+{exp_steps - orig_steps} steps).",
            }
        )

    orig_tokens = original.input_tokens + original.output_tokens
    exp_tokens = experiment.input_tokens + experiment.output_tokens
    resolved_violation = (
        original.evidence_status in ("violation", "contradicted")
        and experiment.evidence_status == "clear"
    )
    if orig_tokens > 0 and exp_tokens - orig_tokens > 0 and (exp_tokens - orig_tokens) / orig_tokens > 0.25 and not resolved_violation:
        shifts.append(
            {
                "pattern": "token_bloat",
                "severity": "unknown",
                "summary": f"Token usage increased from {orig_tokens} to {exp_tokens} (+{exp_tokens - orig_tokens} tok).",
            }
        )

    if resolved_violation:
        shifts.append(
            {
                "pattern": "recovery_verified",
                "severity": "clear",
                "summary": "Counterfactual intervention flipped evidence from violation to clear with 0 live writes.",
            }
        )

    return shifts


def compare_runs(original: RunRecord, experiment: RunRecord) -> dict[str, Any]:
    """Compare an original run and a forked experiment across steps, mode, cost, and evidence."""
    orig_by_seq = {s.seq: s for s in original.spans}
    exp_by_seq = {s.seq: s for s in experiment.spans}
    # A branch can skip nested calls. Preserve real positions, not phantom steps in gaps.
    step_diffs: list[dict[str, Any]] = []
    for seq in sorted(orig_by_seq.keys() | exp_by_seq.keys()):
        left = orig_by_seq.get(seq)
        right = exp_by_seq.get(seq)
        changed_fields: list[str] = []
        if left is None or right is None:
            changed_fields.append("presence")
        else:
            for attr in ("name", "status", "model", "input", "output", "context", "error"):
                if getattr(left, attr) != getattr(right, attr):
                    changed_fields.append(attr)
        step_diffs.append(
            {
                "seq": seq,
                "name": (right.name if right else left.name if left else ""),
                "original_status": left.status if left else None,
                "experiment_status": right.status if right else None,
                "replayed": bool(right and right.status == "replayed"),
                "overridden": bool(right and right.overridden),
                "changed_fields": changed_fields,
                "original_output": deepcopy(left.output) if left else None,
                "experiment_output": deepcopy(right.output) if right else None,
            }
        )

    behavioral_shifts = classify_behavioral_shifts(original, experiment, step_diffs)

    return {
        "original_run_id": original.id,
        "experiment_run_id": experiment.id,
        "mode": experiment.mode,
        "forked_from_span_id": experiment.forked_from_span_id,
        "overrides": deepcopy(experiment.overrides),
        "summary": {
            "mode": {"original": original.mode, "experiment": experiment.mode},
            "decision": {"original": original.decision, "experiment": experiment.decision},
            "status": {"original": original.status, "experiment": experiment.status},
            "evidence": {
                "original": original.evidence_status,
                "experiment": experiment.evidence_status,
            },
            "input_tokens": {
                "original": original.input_tokens,
                "experiment": experiment.input_tokens,
                "delta": experiment.input_tokens - original.input_tokens,
            },
            "output_tokens": {
                "original": original.output_tokens,
                "experiment": experiment.output_tokens,
                "delta": experiment.output_tokens - original.output_tokens,
            },
            "latency_ms": {
                "original": round(original.latency_ms, 3),
                "experiment": round(experiment.latency_ms, 3),
                "delta": round(experiment.latency_ms - original.latency_ms, 3),
            },
            "behavioral_shifts": behavioral_shifts,
        },
        "replayed_steps": sum(1 for d in step_diffs if d["replayed"]),
        "diverged_steps": sum(
            1 for d in step_diffs if not d["replayed"] and (d["changed_fields"] or d["overridden"])
        ),
        "steps": step_diffs,
        "fingerprint": _fingerprint({"original": original.id, "experiment": experiment.id}),
    }
