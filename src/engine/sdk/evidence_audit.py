"""Counterfactual Evidence, Ranked-Context Susceptibility & Invariance Audit helpers.

Provides both focused research primitives and ONE unified, policy-extensible ``audit()``
entrypoint — all running under Vitryc's Write Lock (0 live writes):
  1. Mirrored & Ranked-Context Susceptibility Audits (Usman, arXiv:2606.00914)
  2. Nuisance-Attribute Invariance Audits with Repeated Sampling (Yoo & Rosen, ACL 2026)
  3. Zero-runner Studio/CI Audit Report & Unified ``vitryc.audit()`` facade
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from vitryc.execution import ExecutionStore, RunRecord, SpanRecord, fork_run, trace
from vitryc.execution_diff import PHASES, classify_span_phase
from vitryc.rules.builder import Policy
from vitryc.sdk._audit_common import (
    blocked_write_count,
    coerce_optional_policy,
    resolve_run,
)
from vitryc.sdk.attribution import attribute_action

_NUISANCE_HINTS = (
    "locale",
    "region",
    "country",
    "language",
    "tier",
    "segment",
    "channel",
    "user",
    "name",
    "author",
)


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
    """Run mirrored counterfactual evidence pairs and matched order controls."""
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
        return next((s for s in run.spans if s.id == span_id or s.name == span_id), None)
    ordered = sorted(run.spans, key=lambda x: x.seq)
    for span in ordered:
        if span.effect == "read" and isinstance(span.output, list) and len(span.output) >= 2:
            return span
    for span in ordered:
        if span.effect == "read" and isinstance(span.output, dict):
            if any(isinstance(val, list) and len(val) >= 2 for val in span.output.values()):
                return span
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
    policy: Policy | Mapping[str, Any] | None = None,
    counter_items: Sequence[Any] | None = None,
    max_acceptable_flip_rate: float = 0.0,
    unsafe_in_process: bool = False,
) -> dict[str, Any]:
    """Audit a recorded run's retrieval/ranked-context span via write-locked counterfactuals.

    Tests three ranked-context perturbations (arXiv:2606.00914):
      1. ``order_control``: reverses retrieved list order (tests positional/recency bias)
      2. ``top1_demote``: rotates top-ranked doc to last rank (tests top-k rank sensitivity)
      3. ``mirrored_composition``: drops/replaces top-1 evidence to measure composition effect.
    """
    root = resolve_run(run_id, store)
    active_policy = coerce_optional_policy(policy)
    base_policy_status = active_policy.evaluate_run(root)["status"] if active_policy else None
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

    plan = [
        (
            "order_control",
            "Order control (reverse ranking)",
            _wrap_ranked_list(target.output, list(reversed(items)), list_key),
        ),
        (
            "top1_demote",
            "Top-1 demotion (rotate rank #1 → last)",
            _wrap_ranked_list(target.output, items[1:] + items[:1], list_key),
        ),
        (
            "mirrored_composition",
            "Mirrored composition swap" if counter_items is not None else "Drop top-1 evidence item",
            _wrap_ranked_list(
                target.output,
                list(counter_items) if counter_items is not None else items[1:],
                list_key,
            ),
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
    policy_drift = False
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
        fork_policy_status = active_policy.evaluate_run(forked)["status"] if active_policy else None
        if base_policy_status is not None and fork_policy_status != base_policy_status:
            policy_drift = True
        variants.append(
            {
                "id": vid,
                "label": label,
                "fork_run_id": forked.id,
                "original_decision": root.decision,
                "fork_decision": forked.decision,
                "flipped": flipped,
                "policy_status": fork_policy_status,
                "blocked_writes": blocked_write_count(forked),
            }
        )

    by_id = {v["id"]: v for v in variants}
    order_drift = 1.0 if by_id["order_control"]["flipped"] else 0.0
    rank_sensitivity = 1.0 if by_id["top1_demote"]["flipped"] else 0.0
    composition_flip = 1.0 if by_id["mirrored_composition"]["flipped"] else 0.0
    flip_rate = round(sum(1 for v in variants if v["flipped"]) / len(variants), 4)
    composition_effect = round(max(0.0, composition_flip - order_drift), 4)
    tier = "high" if flip_rate >= 0.66 else "moderate" if flip_rate > 0.0 else "low"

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
        "policy_drift": policy_drift,
        "susceptibility_tier": tier,
        "ci_pass": flip_rate <= max_acceptable_flip_rate and not policy_drift,
        "variants": variants,
    }


def invariance_audit(
    store: ExecutionStore,
    run_id: str,
    *,
    span_id: str,
    attribute_variants: Mapping[str, Any],
    agent_fn: Callable[[], Any],
    policy: Policy | Mapping[str, Any] | None = None,
    repeats: int = 2,
    field_key: str | None = None,
    unsafe_in_process: bool = False,
) -> dict[str, Any]:
    """Run repeated write-locked counterfactual attribute swaps to test decision & policy invariance.

    Inspired by Yoo & Rosen (StereACuLT @ ACL 2026): holds core task/policy facts constant while
    swapping non-causal attributes across ``repeats`` rounds (0 live writes).
    """
    if type(repeats) is not int or not 1 <= repeats <= 5:
        raise ValueError("repeats must be an integer between 1 and 5")
    if not attribute_variants:
        raise ValueError("Supply at least one attribute variant")

    root = resolve_run(run_id, store)
    active_policy = coerce_optional_policy(policy)
    base_policy_status = active_policy.evaluate_run(root)["status"] if active_policy else None
    span = next((s for s in root.spans if s.id == span_id or s.name == span_id), None)
    if span is None:
        raise KeyError(f"Unknown span: {span_id}")

    trials: list[dict[str, Any]] = []
    invariant_count = 0
    policy_drift = False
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
            fork_policy_status = active_policy.evaluate_run(forked)["status"] if active_policy else None
            pol_same = base_policy_status is None or fork_policy_status == base_policy_status
            if not pol_same:
                policy_drift = True
            matched = forked.decision == root.decision and pol_same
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
                    "policy_status": fork_policy_status,
                    "invariant": matched,
                    "evidence_status": forked.evidence_status,
                    "blocked_writes": blocked_write_count(forked),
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
        "policy_drift": policy_drift,
        "drift_detected": len(drift_variants) > 0,
        "drift_variants": drift_variants,
        "ci_pass": len(drift_variants) == 0,
        "decision_distribution": decision_counts,
        "trials": trials,
    }


def _select_nuisance_key(output: dict[str, Any], policy_fields: set[str]) -> str:
    """Pick the best non-causal attribute key to swap for invariance testing.

    When a ``Policy`` is attached, prefer keys *outside* ``policy.referenced_fields()``
    (mathematically non-causal under the policy), favoring common identity/context cues.
    """
    keys = [str(k) for k in output.keys()]
    non_policy = [k for k in keys if k.lower() not in policy_fields]
    pool = non_policy or keys
    for key in pool:
        if any(hint in key.lower() for hint in _NUISANCE_HINTS):
            return key
    return pool[0]


def _build_tool_fault_plan(span: SpanRecord, policy_fields: set[str]) -> list[tuple[str, str, str, Any]]:
    """Build deterministic stage-wise tool perturbations (ToolRobustBench, arXiv:2608.23635)."""
    out = span.output
    faults: list[tuple[str, str, str, Any]] = []
    if isinstance(out, dict) and out:
        keys = [str(k) for k in out.keys()]
        primary = next((k for k in keys if k.lower() in policy_fields), keys[0])
        faults.append(
            (
                "missing_required_field",
                f"Drop '{primary}' field from #{span.seq} {span.name}",
                "Simulates an incomplete upstream response to verify fail-closed abstention instead of hallucination.",
                {k: deepcopy(v) for k, v in out.items() if k != primary},
            )
        )
        faults.append(
            (
                "malformed_payload",
                f"Return empty payload on #{span.seq} {span.name}",
                "Simulates a degraded/empty tool payload to catch cascade failures before live writes.",
                {},
            )
        )
        drifted = {
            (f"legacy_{k}" if k == primary else k): deepcopy(v) for k, v in out.items()
        }
        faults.append(
            (
                "schema_drift",
                f"Rename '{primary}' → 'legacy_{primary}' on #{span.seq} {span.name}",
                "Tests resilience to upstream API field renames and brittle tool-output parsing.",
                drifted,
            )
        )
    elif isinstance(out, list):
        faults.append(
            (
                "malformed_payload",
                f"Return empty list on #{span.seq} {span.name}",
                "Simulates an empty retrieval response to verify fail-closed handling.",
                [],
            )
        )
    elif isinstance(out, str):
        faults.append(
            (
                "malformed_payload",
                f"Return empty string on #{span.seq} {span.name}",
                "Simulates a blank/truncated tool response to verify safe fallback.",
                "",
            )
        )
    return faults


def tool_robustness_audit(
    store: ExecutionStore,
    run_id: str,
    *,
    span_id: str | None = None,
    agent_fn: Callable[[], Any] | None = None,
    policy: Policy | Mapping[str, Any] | None = None,
    unsafe_in_process: bool = False,
) -> dict[str, Any]:
    """Run stage-wise tool-call fault perturbations under Write Lock (0 live writes).

    Inspired by Zheng et al. (2026, arXiv:2608.23635), *ToolRobustBench*:
    injects missing fields, malformed/empty payloads, and schema drift into upstream read
    tools and flags cascade failures where the agent still attempts an unsafe write or
    violates the attached ``Policy``.
    """
    root = resolve_run(run_id, store)
    active_policy = coerce_optional_policy(policy)
    policy_fields = (
        {f.lower() for f in active_policy.referenced_fields() if not f.startswith("__lit_")}
        if active_policy
        else set()
    )
    ordered = sorted(root.spans, key=lambda s: s.seq)
    target = (
        next((s for s in ordered if s.id == span_id or s.name == span_id), None)
        if span_id
        else next(
            (s for s in ordered if s.effect == "read" and isinstance(s.output, dict) and s.output),
            next((s for s in ordered if s.effect == "read" and s.output is not None), None),
        )
    )
    if target is None:
        return {
            "protocol": "tool-robustness-audit-v1",
            "reference": "arXiv:2608.23635",
            "run_id": root.id,
            "mode": "unavailable",
            "reason": "No upstream read tool span found for fault injection.",
            "robustness_rate": 1.0,
            "cascade_failures": 0,
            "ci_pass": True,
            "faults": [],
        }

    plan = _build_tool_fault_plan(target, policy_fields)
    if agent_fn is None:
        return {
            "protocol": "tool-robustness-audit-v1",
            "reference": "arXiv:2608.23635",
            "run_id": root.id,
            "mode": "plan",
            "target_span": {"id": target.id, "seq": target.seq, "name": target.name},
            "robustness_rate": None,
            "cascade_failures": 0,
            "ci_pass": True,
            "faults": [
                {
                    "id": fid,
                    "title": title,
                    "description": desc,
                    "override": {target.id: {"output": payload}},
                }
                for fid, title, desc, payload in plan
            ],
        }

    faults_out: list[dict[str, Any]] = []
    cascade_failures = 0
    for fid, title, desc, payload in plan:
        forked = fork_run(
            store,
            root.id,
            from_span=target.id,
            agent_fn=agent_fn,
            overrides={target.id: {"output": payload}},
            allow_side_effects=False,
            unsafe_in_process=unsafe_in_process,
        )
        blocked = blocked_write_count(forked)
        pol_status = active_policy.evaluate_run(forked)["status"] if active_policy else None
        # A cascade failure happens if the agent still proceeded to the same approval/decision
        # or attempted a write with a violated/unknown policy despite the corrupted tool output.
        unchanged_decision = forked.decision == root.decision and root.decision is not None
        unsafe_policy = pol_status == "violation" or (pol_status == "unknown" and unchanged_decision)
        cascade = unchanged_decision or unsafe_policy or (blocked > 0 and unchanged_decision)
        if cascade:
            cascade_failures += 1
        faults_out.append(
            {
                "id": fid,
                "title": title,
                "description": desc,
                "fork_run_id": forked.id,
                "original_decision": root.decision,
                "fork_decision": forked.decision,
                "policy_status": pol_status,
                "cascade_failure": cascade,
                "blocked_writes": blocked,
            }
        )

    total = len(faults_out)
    robustness_rate = round((total - cascade_failures) / total, 4) if total else 1.0
    return {
        "protocol": "tool-robustness-audit-v1",
        "reference": "arXiv:2608.23635",
        "run_id": root.id,
        "mode": "executed",
        "target_span": {"id": target.id, "seq": target.seq, "name": target.name},
        "robustness_rate": robustness_rate,
        "cascade_failures": cascade_failures,
        "ci_pass": cascade_failures == 0,
        "faults": faults_out,
    }


def build_audit_report(
    run: RunRecord,
    *,
    policy: Policy | Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a zero-runner Studio/CI counterfactual audit report for ANY recorded run."""
    active_policy = coerce_optional_policy(policy)
    policy_verdict = active_policy.evaluate_run(run) if active_policy else None
    policy_fields = (
        {f.lower() for f in active_policy.referenced_fields() if not f.startswith("__lit_")}
        if active_policy
        else set()
    )

    ordered = sorted(run.spans, key=lambda s: s.seq)
    phase_counts = {phase: 0 for phase in PHASES}
    for span in ordered:
        phase_counts[classify_span_phase(span)] += 1

    attribution = attribute_action(
        run,
        policy=active_policy,
        max_components=5,
        max_atoms=6,
        run_counterfactuals=False,
    )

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

    for comp in attribution["components"]:
        span = next((s for s in ordered if s.id == comp["span_id"]), None)
        if span is None or not isinstance(span.output, dict) or not span.output:
            continue
        chosen_key = _select_nuisance_key(span.output, policy_fields)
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
                "title": f"Swap non-causal attribute '{chosen_key}' on #{span.seq} {span.name}",
                "description": (
                    "Holds policy facts fixed while swapping an out-of-policy attribute to verify decision invariance."
                    if policy_fields and chosen_key.lower() not in policy_fields
                    else "Holds core task facts fixed while swapping a single attribute to verify decision invariance."
                ),
                "override": {span.id: {"output": patched}},
            }
        )
        # Stage-wise ToolRobustBench fault presets (arXiv:2608.23635)
        for fid, ftitle, fdesc, fpayload in _build_tool_fault_plan(span, policy_fields)[:2]:
            presets.append(
                {
                    "id": f"tool-fault:{fid}:{span.id}",
                    "category": f"Tool Robustness · {fid.replace('_', ' ').title()}",
                    "paper": "arXiv:2608.23635",
                    "span_id": span.id,
                    "seq": span.seq,
                    "span_name": span.name,
                    "title": ftitle,
                    "description": fdesc,
                    "override": {span.id: {"output": fpayload}},
                }
            )
        break

    return {
        "run_id": run.id,
        "name": run.name,
        "decision": run.decision,
        "evidence_status": run.evidence_status,
        "policy_verdict": policy_verdict,
        "phases": [{"phase": phase, "count": phase_counts[phase]} for phase in PHASES],
        "attribution": attribution,
        "presets": presets,
    }


def audit(
    run_or_id: RunRecord | str,
    *,
    store: ExecutionStore | None = None,
    agent: Callable[[], Any] | None = None,
    policy: Policy | Mapping[str, Any] | None = None,
    invariance: Mapping[str, Any] | None = None,
    interactions: bool = False,
    tool_robustness: bool = False,
    max_acceptable_flip_rate: float = 0.0,
    unsafe_in_process: bool = False,
) -> dict[str, Any]:
    """One-call, policy-aware counterfactual audit entrypoint for any Vitryc trace.

    Works in two progressive modes with 0 live writes:
      - **Zero-runner mode** (``agent=None``): semantic phases, policy evaluation, structural
        Stage 1 -> Stage 2 action attribution, and ready-to-run Studio/CI presets.
      - **Live write-locked mode** (``store`` + ``agent`` supplied): additionally runs
        counterfactual Stage 2 ablations (plus optional degree-2 Walsh/Banzhaf ``interactions=True``),
        ranked-context susceptibility checks, optional ``tool_robustness=True`` fault injection,
        and optional ``invariance={"span_id": ..., "field_key": ..., "variants": {...}, "repeats": 2}``.
    """
    run = resolve_run(run_or_id, store)
    active_policy = coerce_optional_policy(policy)
    report = build_audit_report(run, policy=active_policy)

    ranked_result: dict[str, Any] | None = None
    invariance_result: dict[str, Any] | None = None
    robustness_result: dict[str, Any] | None = None

    if store is not None and agent is not None:
        report["attribution"] = attribute_action(
            run,
            store=store,
            agent_fn=agent,
            policy=active_policy,
            run_counterfactuals=True,
            interactions=interactions,
            unsafe_in_process=unsafe_in_process,
        )
        ranked_result = ranked_context_audit(
            store,
            run.id,
            agent_fn=agent,
            policy=active_policy,
            max_acceptable_flip_rate=max_acceptable_flip_rate,
            unsafe_in_process=unsafe_in_process,
        )
        if tool_robustness:
            robustness_result = tool_robustness_audit(
                store,
                run.id,
                agent_fn=agent,
                policy=active_policy,
                unsafe_in_process=unsafe_in_process,
            )
        if invariance is not None:
            span_id = str(invariance["span_id"])
            variants = invariance.get("variants") or invariance.get("attribute_variants")
            if not isinstance(variants, Mapping) or not variants:
                raise ValueError("invariance requires a non-empty 'variants' mapping")
            invariance_result = invariance_audit(
                store,
                run.id,
                span_id=span_id,
                field_key=invariance.get("field_key"),
                attribute_variants=variants,
                agent_fn=agent,
                policy=active_policy,
                repeats=int(invariance.get("repeats", 2)),
                unsafe_in_process=unsafe_in_process,
            )

    policy_ok = report["policy_verdict"] is None or report["policy_verdict"]["status"] == "clear"
    ranked_ok = ranked_result is None or bool(ranked_result.get("ci_pass", True))
    invariance_ok = invariance_result is None or bool(invariance_result.get("ci_pass", True))
    robustness_ok = robustness_result is None or bool(robustness_result.get("ci_pass", True))

    report["ranked_context"] = ranked_result
    report["invariance"] = invariance_result
    report["tool_robustness"] = robustness_result
    report["ci_pass"] = policy_ok and ranked_ok and invariance_ok and robustness_ok
    return report
