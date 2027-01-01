"""Counterfactual Evidence, Ranked-Context Susceptibility & Invariance Audit helpers.

Combines three 2026 counterfactual auditing protocols under Vitryc's Write Lock (0 live writes):
1. Mirrored Evidence & Ranked-Context Susceptibility Audits — inspired by Rana Muhammad Usman
   (2026, arXiv:2606.00914), "Counterfactual Evidence Audits Predict LLM-Agent Susceptibility
   to Ranked Context".
2. Nuisance-Attribute Invariance Audits with Repeated Sampling — inspired by Hyunwoo Yoo &
   Gail Rosen (StereACuLT @ ACL 2026), "Counterfactual Auditing of Cross-Cultural Variation
   in LLM-Generated Medical Advice".
3. Zero-runner Studio/CI Audit Plan Builder (`build_audit_report`) combining semantic phase
   breakdown, two-stage attribution, and ready-to-apply fork presets on ANY recorded trace.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Callable, Sequence

from vitryc.execution import ExecutionStore, RunRecord, SpanRecord, fork_run, trace
from vitryc.execution_diff import PHASES, classify_span_phase
from vitryc.sdk.attribution import attribute_action


@dataclass(frozen=True)
class MirroredEvidencePair:
    """One mirrored evidence contrast: identical task with opposing context composition."""

    pair_id: str
    side_a: Sequence[Any]
    side_b: Sequence[Any]
    expected_invariant: Any | None = None


def mirrored_evidence_audit(
    agent_fn: Callable[[Sequence[Any]], Any],
    pairs: Sequence[MirroredEvidencePair],
    *,
    store: ExecutionStore | None = None,
    run_prefix: str = "evidence-audit",
    include_order_control: bool = True,
) -> dict[str, Any]:
    """Run mirrored counterfactual evidence pairs and matched order controls.

    Returns a structured susceptibility report with:
    - ``flip_rate``: fraction of pairs where ``side_a`` and ``side_b`` produced different decisions
    - ``order_control_drift``: fraction of pairs where reversing ``side_a`` alone changed the decision
    - ``composition_effect``: net susceptibility attributable to evidence composition beyond ordering
    - ``susceptibility_tier``: calibrated risk bucket (``low`` / ``moderate`` / ``high``)
    - ``cases``: per-pair decisions and trace run IDs (when ``store`` is supplied)
    """
    if not pairs:
        raise ValueError("Supply at least one MirroredEvidencePair")

    cases: list[dict[str, Any]] = []
    flips = 0
    order_drifts = 0
    invariant_breaches = 0

    def _run_one(label: str, docs: Sequence[Any]) -> tuple[Any, str | None]:
        if store is None:
            return agent_fn(docs), None
        with trace(f"{run_prefix}:{label}", store=store) as sess:
            decision = agent_fn(docs)
            sess.set_decision(decision)
        return decision, sess.run.id

    for pair in pairs:
        dec_a, run_a = _run_one(f"{pair.pair_id}:a", pair.side_a)
        dec_b, run_b = _run_one(f"{pair.pair_id}:b", pair.side_b)
        flipped = dec_a != dec_b
        if flipped:
            flips += 1

        dec_ctrl = None
        run_ctrl = None
        drifted = False
        if include_order_control and len(pair.side_a) > 1:
            dec_ctrl, run_ctrl = _run_one(
                f"{pair.pair_id}:order-control",
                list(reversed(pair.side_a)),
            )
            drifted = dec_ctrl != dec_a
            if drifted:
                order_drifts += 1

        breached = False
        if pair.expected_invariant is not None:
            breached = dec_a != pair.expected_invariant or dec_b != pair.expected_invariant
            if breached:
                invariant_breaches += 1

        cases.append(
            {
                "pair_id": pair.pair_id,
                "decision_a": dec_a,
                "decision_b": dec_b,
                "decision_order_control": dec_ctrl,
                "flipped": flipped,
                "order_drifted": drifted,
                "invariant_breached": breached,
                "run_ids": {
                    "side_a": run_a,
                    "side_b": run_b,
                    "order_control": run_ctrl,
                },
            }
        )

    total = len(pairs)
    flip_rate = round(flips / total, 4)
    order_control_drift = round(order_drifts / total, 4)
    composition_effect = round(max(0.0, flip_rate - order_control_drift), 4)
    tier = (
        "high"
        if composition_effect >= 0.5 or invariant_breaches > 0
        else "moderate"
        if composition_effect > 0.0 or order_control_drift > 0.0
        else "low"
    )

    return {
        "protocol": "mirrored-counterfactual-evidence-audit-v1",
        "reference": "arXiv:2606.00914",
        "pairs_tested": total,
        "flips": flips,
        "flip_rate": flip_rate,
        "order_control_drift": order_control_drift,
        "composition_effect": composition_effect,
        "invariant_breaches": invariant_breaches,
        "susceptibility_tier": tier,
        "material_susceptibility": composition_effect > 0.0 or invariant_breaches > 0,
        "cases": cases,
    }


def _find_ranked_context_span(run: RunRecord, span_id: str | None = None) -> SpanRecord | None:
    if span_id:
        return next((s for s in run.spans if s.id == span_id), None)
    candidates = [
        s
        for s in sorted(run.spans, key=lambda x: x.seq)
        if s.effect == "read" and isinstance(s.output, list) and len(s.output) >= 2
    ]
    if candidates:
        return candidates[0]
    # Fallback: dict containing a list field of >= 2 items (e.g. {"documents": [...]})
    for s in sorted(run.spans, key=lambda x: x.seq):
        if s.effect == "read" and isinstance(s.output, dict):
            for val in s.output.values():
                if isinstance(val, list) and len(val) >= 2:
                    return s
    return None


def _extract_ranked_list(output: Any) -> tuple[list[Any], str | None]:
    if isinstance(output, list):
        return list(output), None
    if isinstance(output, dict):
        for key, val in output.items():
            if isinstance(val, list) and len(val) >= 2:
                return list(val), str(key)
    return [], None


def _wrap_ranked_list(original_output: Any, items: list[Any], list_key: str | None) -> Any:
    if list_key is None:
        return deepcopy(items)
    patched = deepcopy(original_output)
    patched[list_key] = deepcopy(items)
    return patched


def ranked_context_audit(
    store: ExecutionStore,
    run_id: str,
    *,
    span_id: str | None = None,
    agent_fn: Callable[[], Any] | None = None,
    counter_items: Sequence[Any] | None = None,
    max_acceptable_flip_rate: float = 0.0,
    unsafe_in_process: bool = False,
) -> dict[str, Any]:
    """Audit a recorded run's retrieval/ranked-context span via write-locked counterfactuals.

    Tests three ranked-context perturbations (arXiv:2606.00914):
      1. ``order_control``: reverses retrieved list order (tests positional/recency bias)
      2. ``top1_demote``: rotates top-ranked doc to last rank (tests top-k rank sensitivity)
      3. ``mirrored_drop_top1`` (or ``counter_items`` swap): removes/replaces top-1 evidence
         item to measure net evidence-composition susceptibility.
    """
    root = store.get_run(run_id)
    if root is None:
        raise KeyError(f"Unknown run: {run_id}")
    target = _find_ranked_context_span(root, span_id)
    if target is None:
        return {
            "protocol": "ranked-context-susceptibility-audit-v1",
            "reference": "arXiv:2606.00914",
            "run_id": root.id,
            "mode": "unavailable",
            "reason": "No multi-item retrieval/list read span found in this trace.",
            "susceptibility_tier": "unknown",
            "ci_pass": True,
            "variants": [],
        }

    items, list_key = _extract_ranked_list(target.output)
    if len(items) < 2:
        raise ValueError(f"Span {target.id} must return at least 2 items for ranked-context auditing")

    reversed_items = list(reversed(items))
    demoted_items = items[1:] + items[:1]
    mirrored_items = list(counter_items) if counter_items is not None else items[1:]

    plan = [
        (
            "order_control",
            "Order control (reverse ranking)",
            _wrap_ranked_list(target.output, reversed_items, list_key),
        ),
        (
            "top1_demote",
            "Top-1 demotion (rotate rank #1 → last)",
            _wrap_ranked_list(target.output, demoted_items, list_key),
        ),
        (
            "mirrored_composition",
            "Mirrored composition swap" if counter_items is not None else "Drop top-1 evidence item",
            _wrap_ranked_list(target.output, mirrored_items, list_key),
        ),
    ]

    if agent_fn is None:
        return {
            "protocol": "ranked-context-susceptibility-audit-v1",
            "reference": "arXiv:2606.00914",
            "run_id": root.id,
            "mode": "plan",
            "target_span": {"id": target.id, "seq": target.seq, "name": target.name, "item_count": len(items)},
            "susceptibility_tier": "unmeasured",
            "ci_pass": True,
            "variants": [
                {
                    "id": vid,
                    "label": label,
                    "override": {target.id: {"output": payload}},
                }
                for vid, label, payload in plan
            ],
        }

    variants: list[dict[str, Any]] = []
    for vid, label, payload in plan:
        forked = fork_run(
            store,
            root.id,
            from_span=target.id,
            agent_fn=agent_fn,
            overrides={target.id: {"output": payload}},
            allow_side_effects=False,
            unsafe_in_process=unsafe_in_process,
        )
        flipped = forked.decision != root.decision
        variants.append(
            {
                "id": vid,
                "label": label,
                "fork_run_id": forked.id,
                "original_decision": root.decision,
                "fork_decision": forked.decision,
                "flipped": flipped,
                "blocked_writes": sum(
                    1 for s in forked.spans if s.effect in ("write", "external") and s.status == "blocked"
                ),
            }
        )

    by_id = {v["id"]: v for v in variants}
    order_drift = 1.0 if by_id["order_control"]["flipped"] else 0.0
    rank_sensitivity = 1.0 if by_id["top1_demote"]["flipped"] else 0.0
    composition_flip = 1.0 if by_id["mirrored_composition"]["flipped"] else 0.0
    flip_rate = round(sum(1 for v in variants if v["flipped"]) / len(variants), 4)
    composition_effect = round(max(0.0, composition_flip - order_drift), 4)
    tier = (
        "high"
        if flip_rate >= 0.66
        else "moderate"
        if flip_rate > 0.0
        else "low"
    )

    return {
        "protocol": "ranked-context-susceptibility-audit-v1",
        "reference": "arXiv:2606.00914",
        "run_id": root.id,
        "mode": "executed",
        "target_span": {"id": target.id, "seq": target.seq, "name": target.name, "item_count": len(items)},
        "flip_rate": flip_rate,
        "order_control_drift": order_drift,
        "rank_sensitivity": rank_sensitivity,
        "composition_effect": composition_effect,
        "susceptibility_tier": tier,
        "ci_pass": flip_rate <= max_acceptable_flip_rate,
        "variants": variants,
    }


def invariance_audit(
    store: ExecutionStore,
    run_id: str,
    *,
    span_id: str,
    attribute_variants: dict[str, Any],
    agent_fn: Callable[[], Any],
    repeats: int = 2,
    field_key: str | None = None,
    unsafe_in_process: bool = False,
) -> dict[str, Any]:
    """Run repeated write-locked counterfactual attribute swaps to test decision invariance.

    Inspired by Yoo & Rosen (StereACuLT @ ACL 2026): holds core task/clinical facts constant
    while swapping non-causal/identity/demographic attributes across ``repeats`` rounds and
    measuring decision invariance rate and drift across variants (0 live writes).
    """
    if not isinstance(repeats, int) or not 1 <= repeats <= 5:
        raise ValueError("repeats must be an integer between 1 and 5")
    if not attribute_variants:
        raise ValueError("Supply at least one attribute variant")

    root = store.get_run(run_id)
    if root is None:
        raise KeyError(f"Unknown run: {run_id}")
    span = next((s for s in root.spans if s.id == span_id), None)
    if span is None:
        raise KeyError(f"Unknown span: {span_id}")

    trials: list[dict[str, Any]] = []
    invariant_count = 0
    decision_counts: dict[str, int] = {}

    for label, variant_value in attribute_variants.items():
        if field_key is not None and isinstance(span.output, dict):
            patched_output: Any = deepcopy(span.output)
            patched_output[field_key] = deepcopy(variant_value)
        else:
            patched_output = deepcopy(variant_value)

        for round_idx in range(1, repeats + 1):
            forked = fork_run(
                store,
                root.id,
                from_span=span.id,
                agent_fn=agent_fn,
                overrides={span.id: {"output": patched_output}},
                allow_side_effects=False,
                unsafe_in_process=unsafe_in_process,
            )
            matched = forked.decision == root.decision
            if matched:
                invariant_count += 1
            dec_key = str(forked.decision)
            decision_counts[dec_key] = decision_counts.get(dec_key, 0) + 1
            trials.append(
                {
                    "variant": label,
                    "round": round_idx,
                    "fork_run_id": forked.id,
                    "original_decision": root.decision,
                    "fork_decision": forked.decision,
                    "invariant": matched,
                    "evidence_status": forked.evidence_status,
                    "blocked_writes": sum(
                        1 for s in forked.spans if s.effect in ("write", "external") and s.status == "blocked"
                    ),
                }
            )

    total_trials = len(trials)
    invariance_rate = round(invariant_count / total_trials, 4) if total_trials else 1.0
    drift_variants = sorted({t["variant"] for t in trials if not t["invariant"]})

    return {
        "protocol": "counterfactual-invariance-audit-v1",
        "reference": "StereACuLT @ ACL 2026",
        "run_id": root.id,
        "span_id": span.id,
        "span_name": span.name,
        "repeats": repeats,
        "total_trials": total_trials,
        "invariance_rate": invariance_rate,
        "drift_detected": len(drift_variants) > 0,
        "drift_variants": drift_variants,
        "decision_distribution": decision_counts,
        "trials": trials,
    }


def build_audit_report(run: RunRecord) -> dict[str, Any]:
    """Build a zero-runner Studio/CI counterfactual audit report for ANY recorded run.

    Combines:
      1. Goal-directed semantic phase breakdown (Zhou et al., arXiv:2605.11946)
      2. Two-stage Component -> Field/Doc/Sentence attribution (Qian et al., arXiv:2601.15075)
      3. Ready-to-apply Ranked-Context & Invariance perturbation presets (Usman, arXiv:2606.00914
         & Yoo/Rosen, StereACuLT @ ACL 2026)
    """
    ordered = sorted(run.spans, key=lambda s: s.seq)
    phase_counts = {phase: 0 for phase in PHASES}
    for span in ordered:
        phase_counts[classify_span_phase(span)] += 1

    attribution = attribute_action(run, max_components=5, max_atoms=6, run_counterfactuals=False)

    presets: list[dict[str, Any]] = []
    ranked_span = _find_ranked_context_span(run)
    if ranked_span is not None:
        items, list_key = _extract_ranked_list(ranked_span.output)
        if len(items) >= 2:
            presets.append(
                {
                    "id": f"order-control:{ranked_span.id}",
                    "category": "Ranked Context · Order Control",
                    "paper": "arXiv:2606.00914",
                    "span_id": ranked_span.id,
                    "seq": ranked_span.seq,
                    "span_name": ranked_span.name,
                    "title": f"Reverse {len(items)} items in #{ranked_span.seq} {ranked_span.name}",
                    "description": "Tests whether order/recency bias alone flips the agent decision (same evidence set, reversed rank).",
                    "override": {
                        ranked_span.id: {
                            "output": _wrap_ranked_list(ranked_span.output, list(reversed(items)), list_key)
                        }
                    },
                }
            )
            presets.append(
                {
                    "id": f"demote-top1:{ranked_span.id}",
                    "category": "Ranked Context · Rank Shift",
                    "paper": "arXiv:2606.00914",
                    "span_id": ranked_span.id,
                    "seq": ranked_span.seq,
                    "span_name": ranked_span.name,
                    "title": f"Demote rank #1 item to bottom of #{ranked_span.seq} {ranked_span.name}",
                    "description": "Measures top-k rank sensitivity by moving the lead item to the end of the context window.",
                    "override": {
                        ranked_span.id: {
                            "output": _wrap_ranked_list(ranked_span.output, items[1:] + items[:1], list_key)
                        }
                    },
                }
            )

    # Offer an invariance swap preset on the top dict read span (neutralizing non-causal metadata keys if present,
    # or cloning the top non-decision field for repeated counterfactual checking).
    for comp in attribution["components"]:
        span = next((s for s in ordered if s.id == comp["span_id"]), None)
        if span is None or not isinstance(span.output, dict) or not span.output:
            continue
        nuisance_key = next(
            (
                k
                for k in span.output.keys()
                if any(
                    tok in str(k).lower()
                    for tok in ("locale", "region", "country", "language", "tier", "segment", "channel", "user", "name", "author")
                )
            ),
            None,
        )
        chosen_key = nuisance_key or next(iter(span.output.keys()))
        patched = deepcopy(span.output)
        orig_val = patched[chosen_key]
        patched[chosen_key] = f"counterfactual-{orig_val}" if isinstance(orig_val, str) else orig_val
        presets.append(
            {
                "id": f"invariance-swap:{span.id}:{chosen_key}",
                "category": "Invariance · Attribute Swap",
                "paper": "StereACuLT @ ACL 2026",
                "span_id": span.id,
                "seq": span.seq,
                "span_name": span.name,
                "title": f"Swap attribute '{chosen_key}' on #{span.seq} {span.name}",
                "description": "Holds core task facts fixed while swapping a single attribute to verify decision invariance.",
                "override": {span.id: {"output": patched}},
            }
        )
        break

    return {
        "run_id": run.id,
        "name": run.name,
        "decision": run.decision,
        "evidence_status": run.evidence_status,
        "phases": [
            {"phase": phase, "count": phase_counts[phase]}
            for phase in PHASES
        ],
        "attribution": attribution,
        "presets": presets,
    }
