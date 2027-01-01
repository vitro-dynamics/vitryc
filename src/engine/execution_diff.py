"""Phase-segmented, sequence-aligned diff comparison between an original run and a fork.

Implements goal-directed phase segmentation (retrieve / reason / act / verify) and
Needleman-Wunsch sequence alignment inspired by Zhou et al. (2026, arXiv:2605.11946),
"Counterfactual Trace Auditing of LLM Agent Skills", so inserting or removing a step
never cascades false-positive diffs across every shifted downstream step.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from vitryc.execution_models import RunRecord, SpanRecord, _fingerprint

PHASES = ("retrieve", "reason", "act", "verify")

_VERIFY_TOKENS = ("verify", "check", "audit", "policy", "guard", "assert", "validate", "test", "review")
_ACT_TOKENS = ("deploy", "send", "publish", "refund", "wire", "delete", "create", "update", "write", "post", "exec", "apply")
_REASON_TOKENS = ("plan", "think", "decide", "reason", "judge", "classify", "synth", "summarize", "model")


def classify_span_phase(span: SpanRecord) -> str:
    """Assign a span to a goal-directed semantic phase: retrieve, reason, act, or verify."""
    name = span.name.lower()
    if span.kind == "evidence" or any(tok in name for tok in _VERIFY_TOKENS):
        return "verify"
    if span.effect in ("write", "external") or any(tok in name for tok in _ACT_TOKENS):
        return "act"
    if span.kind == "model" or any(tok in name for tok in _REASON_TOKENS):
        return "reason"
    return "retrieve"


def _pair_score(left: SpanRecord, right: SpanRecord) -> int:
    """Alignment affinity score between two spans for Needleman-Wunsch DP."""
    if left.name == right.name and left.kind == right.kind and left.effect == right.effect:
        bonus = 0
        if left.input == right.input:
            bonus += 2
        if left.output == right.output:
            bonus += 1
        if left.seq == right.seq:
            bonus += 1
        return 6 + bonus
    if left.name == right.name:
        return 3 + (1 if left.seq == right.seq else 0)
    if classify_span_phase(left) == classify_span_phase(right) and left.kind == right.kind:
        # Only pair different tool names if they occupy the same seq slot and phase.
        return 1 if left.seq == right.seq else -1
    return -4


def align_spans(
    original_spans: list[SpanRecord],
    experiment_spans: list[SpanRecord],
) -> list[tuple[SpanRecord | None, SpanRecord | None]]:
    """Align original and forked span sequences via Needleman-Wunsch DP.

    Handles step insertions and deletions cleanly so identical downstream tool calls
    align with each other (marked ``shifted``) instead of being misclassified as
    unrelated ``name`` changes.
    """
    left_sorted = sorted(original_spans, key=lambda s: s.seq)
    right_sorted = sorted(experiment_spans, key=lambda s: s.seq)
    n, m = len(left_sorted), len(right_sorted)
    if n == 0:
        return [(None, s) for s in right_sorted]
    if m == 0:
        return [(s, None) for s in left_sorted]

    gap = -2
    dp: list[list[int]] = [[0] * (m + 1) for _ in range(n + 1)]
    back: list[list[int]] = [[0] * (m + 1) for _ in range(n + 1)]  # 0=diag, 1=up(del), 2=left(ins)

    for i in range(1, n + 1):
        dp[i][0] = i * gap
        back[i][0] = 1
    for j in range(1, m + 1):
        dp[0][j] = j * gap
        back[0][j] = 2

    for i in range(1, n + 1):
        li = left_sorted[i - 1]
        for j in range(1, m + 1):
            rj = right_sorted[j - 1]
            diag = dp[i - 1][j - 1] + _pair_score(li, rj)
            up = dp[i - 1][j] + gap
            left = dp[i][j - 1] + gap
            if diag >= up and diag >= left:
                dp[i][j] = diag
                back[i][j] = 0
            elif up >= left:
                dp[i][j] = up
                back[i][j] = 1
            else:
                dp[i][j] = left
                back[i][j] = 2

    aligned: list[tuple[SpanRecord | None, SpanRecord | None]] = []
    i, j = n, m
    while i > 0 or j > 0:
        move = back[i][j] if i > 0 and j > 0 else (1 if i > 0 else 2)
        if move == 0:
            aligned.append((left_sorted[i - 1], right_sorted[j - 1]))
            i -= 1
            j -= 1
        elif move == 1:
            aligned.append((left_sorted[i - 1], None))
            i -= 1
        else:
            aligned.append((None, right_sorted[j - 1]))
            j -= 1
    aligned.reverse()
    return aligned


def _changed_fields(left: SpanRecord | None, right: SpanRecord | None) -> list[str]:
    if left is None or right is None:
        return ["presence"]
    changed: list[str] = []
    for attr in ("name", "status", "model", "input", "output", "context", "error"):
        if getattr(left, attr) != getattr(right, attr):
            changed.append(attr)
    return changed


def _alignment_kind(
    left: SpanRecord | None,
    right: SpanRecord | None,
    changed: list[str],
) -> str:
    if left is None:
        return "inserted"
    if right is None:
        return "deleted"
    # Ignore pure replay status transition when payloads & names match.
    semantic_changes = [
        f
        for f in changed
        if not (f == "status" and left.status == "ok" and right.status == "replayed")
    ]
    if semantic_changes or right.overridden:
        return "modified"
    if left.seq != right.seq:
        return "shifted"
    return "matched"


def summarize_phases(
    original_spans: list[SpanRecord],
    experiment_spans: list[SpanRecord],
    step_diffs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Summarize step count and alignment shifts per semantic phase."""
    orig_counts = {phase: 0 for phase in PHASES}
    exp_counts = {phase: 0 for phase in PHASES}
    for span in original_spans:
        orig_counts[classify_span_phase(span)] += 1
    for span in experiment_spans:
        exp_counts[classify_span_phase(span)] += 1

    rows: list[dict[str, Any]] = []
    for phase in PHASES:
        phase_steps = [d for d in step_diffs if d["phase"] == phase]
        rows.append(
            {
                "phase": phase,
                "original_steps": orig_counts[phase],
                "experiment_steps": exp_counts[phase],
                "delta": exp_counts[phase] - orig_counts[phase],
                "matched": sum(1 for d in phase_steps if d["alignment"] == "matched"),
                "shifted": sum(1 for d in phase_steps if d["alignment"] == "shifted"),
                "modified": sum(1 for d in phase_steps if d["alignment"] == "modified"),
                "inserted": sum(1 for d in phase_steps if d["alignment"] == "inserted"),
                "deleted": sum(1 for d in phase_steps if d["alignment"] == "deleted"),
            }
        )
    return rows


def _detect_surface_anchoring(original: RunRecord, experiment: RunRecord) -> str | None:
    """Flag when an upstream span was overridden yet a downstream model repeated the original output unchanged."""
    overridden_seqs = [s.seq for s in experiment.spans if s.overridden]
    if not overridden_seqs:
        return None
    earliest_override = min(overridden_seqs)
    orig_models = {s.name: s for s in original.spans if s.kind == "model" and s.seq > earliest_override}
    for exp_span in experiment.spans:
        if exp_span.kind != "model" or exp_span.seq <= earliest_override:
            continue
        orig_span = orig_models.get(exp_span.name)
        if orig_span is None:
            continue
        if (
            exp_span.input != orig_span.input
            and exp_span.output == orig_span.output
            and exp_span.status == "ok"
        ):
            return (
                f"Model step #{exp_span.seq} ({exp_span.name}) received altered upstream context "
                f"after override, yet produced the exact same output unchanged (surface anchoring)."
            )
    return None


def classify_behavioral_shifts(
    original: RunRecord,
    experiment: RunRecord,
    step_diffs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Classify structured Counterfactual Trace Auditing (CTA) behavioral shifts.

    Inspired by Zhou et al. (2026, arXiv:2605.11946) and Qian et al. (2026, arXiv:2601.15075):
    surfaces alignment-aware behavioral mechanisms (silent path divergence, step insertion,
    surface anchoring, off-task writes, excess planning, token bloat, verified recovery)
    even when aggregate pass/fail outcomes do not change.
    """
    shifts: list[dict[str, Any]] = []
    # Only count genuinely diverged steps (modified/inserted/deleted), never pure index shifts.
    diverged = [
        d
        for d in step_diffs
        if d.get("alignment") in ("modified", "inserted", "deleted")
        or (
            "alignment" not in d
            and not d["replayed"]
            and (d["changed_fields"] or d["overridden"])
        )
    ]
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
                    f"yet {len(diverged)} aligned step(s) diverged."
                ),
            }
        )

    inserted = [d["name"] for d in step_diffs if d.get("alignment") == "inserted"]
    deleted = [d["name"] for d in step_diffs if d.get("alignment") == "deleted"]
    shifted_count = sum(1 for d in step_diffs if d.get("alignment") == "shifted")
    if inserted or deleted:
        parts: list[str] = []
        if inserted:
            parts.append(f"+{len(inserted)} inserted ({', '.join(dict.fromkeys(inserted))})")
        if deleted:
            parts.append(f"-{len(deleted)} removed ({', '.join(dict.fromkeys(deleted))})")
        if shifted_count:
            parts.append(f"{shifted_count} downstream step(s) aligned without false diff")
        shifts.append(
            {
                "pattern": "trajectory_shape_shift",
                "severity": "unknown",
                "summary": "; ".join(parts) + ".",
            }
        )

    anchoring_note = _detect_surface_anchoring(original, experiment)
    if anchoring_note:
        shifts.append(
            {
                "pattern": "surface_anchoring",
                "severity": "unknown",
                "summary": anchoring_note,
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
    """Compare an original run and a forked experiment across steps, phase alignment, cost, and evidence."""
    orig_by_seq = {s.seq: s for s in original.spans}
    exp_by_seq = {s.seq: s for s in experiment.spans}
    # Preserve seq-indexed step diff rows for backward compatibility with existing callers/tests.
    step_diffs: list[dict[str, Any]] = []
    for seq in sorted(orig_by_seq.keys() | exp_by_seq.keys()):
        left = orig_by_seq.get(seq)
        right = exp_by_seq.get(seq)
        changed = _changed_fields(left, right)
        anchor = right or left
        assert anchor is not None
        step_diffs.append(
            {
                "seq": seq,
                "name": anchor.name,
                "phase": classify_span_phase(anchor),
                "original_status": left.status if left else None,
                "experiment_status": right.status if right else None,
                "replayed": bool(right and right.status == "replayed"),
                "overridden": bool(right and right.overridden),
                "changed_fields": changed,
                "original_output": deepcopy(left.output) if left else None,
                "experiment_output": deepcopy(right.output) if right else None,
            }
        )

    # Needleman-Wunsch phase-segmented sequence alignment (Zhou et al., arXiv:2605.11946)
    # prevents +1 step insertions from cascading false diffs across every downstream step.
    aligned_pairs = align_spans(original.spans, experiment.spans)
    aligned_steps: list[dict[str, Any]] = []
    for left, right in aligned_pairs:
        changed = _changed_fields(left, right)
        kind = _alignment_kind(left, right, changed)
        anchor = right or left
        assert anchor is not None
        aligned_steps.append(
            {
                "original_seq": left.seq if left is not None else None,
                "experiment_seq": right.seq if right is not None else None,
                "name": anchor.name,
                "phase": classify_span_phase(anchor),
                "alignment": kind,
                "original_status": left.status if left else None,
                "experiment_status": right.status if right else None,
                "replayed": bool(right and right.status == "replayed"),
                "overridden": bool(right and right.overridden),
                "changed_fields": changed,
            }
        )

    phase_alignment = summarize_phases(original.spans, experiment.spans, aligned_steps)
    alignment_counts = {
        key: sum(1 for d in aligned_steps if d["alignment"] == key)
        for key in ("matched", "shifted", "modified", "inserted", "deleted")
    }
    behavioral_shifts = classify_behavioral_shifts(original, experiment, aligned_steps)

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
            "phase_alignment": phase_alignment,
            "alignment_counts": alignment_counts,
            "aligned_steps": aligned_steps,
            "behavioral_shifts": behavioral_shifts,
        },
        "replayed_steps": sum(1 for d in step_diffs if d["replayed"]),
        "diverged_steps": sum(
            1 for d in step_diffs if not d["replayed"] and (d["changed_fields"] or d["overridden"])
        ),
        "steps": step_diffs,
        "fingerprint": _fingerprint({"original": original.id, "experiment": experiment.id}),
    }
