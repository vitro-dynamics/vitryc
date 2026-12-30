"""Structural diff comparison between an original execution run and a forked replay."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from vitryc.execution_models import RunRecord, _fingerprint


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
        },
        "replayed_steps": sum(1 for d in step_diffs if d["replayed"]),
        "diverged_steps": sum(
            1 for d in step_diffs if not d["replayed"] and (d["changed_fields"] or d["overridden"])
        ),
        "steps": step_diffs,
        "fingerprint": _fingerprint({"original": original.id, "experiment": experiment.id}),
    }
