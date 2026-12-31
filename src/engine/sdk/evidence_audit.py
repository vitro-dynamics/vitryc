"""Mirrored Counterfactual Evidence Audit helper for LLM agents.

Inspired by Rana Muhammad Usman (2026, arXiv:2606.00914),
"Counterfactual Evidence Audits Predict LLM-Agent Susceptibility to Ranked Context":
runs compact mirrored evidence pairs plus order-matched controls inside write-locked
Vitryc traces to measure whether upstream context composition (vs. mere ordering)
flips downstream agent decisions.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Sequence

from vitryc.execution import ExecutionStore, trace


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

    return {
        "protocol": "mirrored-counterfactual-evidence-audit-v1",
        "reference": "arXiv:2606.00914",
        "pairs_tested": total,
        "flips": flips,
        "flip_rate": flip_rate,
        "order_control_drift": order_control_drift,
        "composition_effect": composition_effect,
        "invariant_breaches": invariant_breaches,
        "material_susceptibility": composition_effect > 0.0 or invariant_breaches > 0,
        "cases": cases,
    }
