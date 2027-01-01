"""Two-Stage "Why This Action?" Agentic Attribution for any recorded run (clear or violation).

Inspired by Chen Qian, Peng Wang, Dongrui Liu et al. (2026, arXiv:2601.15075),
"The Why Behind the Action: Unveiling Internal Drivers via Agentic Attribution":
  - Stage 1 (Component-level): ranks upstream reads, retrievals, tools, and pre-decision
    context spans by structural coupling to downstream model inputs, the final decision,
    and any attached ``Policy`` — working on NORMAL, NON-CRASHING, PASSING runs as well
    as violations.
  - Stage 2 (Field / Document / Sentence-level): decomposes top-ranked components into
    atomic evidence drivers (dict keys, retrieved list items, or sentences) with ready-to-run
    ablation overrides and optional write-locked counterfactual verification (0 live writes).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from copy import deepcopy
from itertools import combinations
import re
from typing import Any

from vitryc.execution import ExecutionStore, RunRecord, SpanRecord, fork_run
from vitryc.execution_diff import classify_span_phase
from vitryc.rules.builder import Policy
from vitryc.sdk._audit_common import (
    blocked_write_count,
    coerce_optional_policy,
    resolve_run,
)

_WORD_RE = re.compile(r"[a-z0-9][a-z0-9_\-:.]{1,}")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "that",
        "with",
        "this",
        "from",
        "true",
        "false",
        "null",
        "none",
        "status",
        "type",
        "args",
        "kwargs",
        "result",
        "output",
        "input",
    }
)


def _extract_tokens(value: Any, *, max_tokens: int = 240) -> set[str]:
    tokens: set[str] = set()

    def _walk(node: Any) -> None:
        if len(tokens) >= max_tokens:
            return
        if isinstance(node, dict):
            for k, v in node.items():
                ks = str(k).lower()
                if len(ks) >= 2 and ks not in _STOPWORDS:
                    tokens.add(ks)
                _walk(v)
        elif isinstance(node, (list, tuple)):
            for item in node[:40]:
                _walk(item)
        elif node is not None:
            for match in _WORD_RE.findall(str(node).lower()):
                if match not in _STOPWORDS:
                    tokens.add(match)
                    if len(tokens) >= max_tokens:
                        return

    _walk(value)
    return tokens


def _preview(value: Any, limit: int = 120) -> str:
    text = value if isinstance(value, str) else repr(value)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _policy_fields(policy: Policy | None) -> set[str]:
    if policy is None:
        return set()
    return {f.lower() for f in policy.referenced_fields() if not f.startswith("__lit_")}


def decompose_span_atoms(
    span: SpanRecord,
    *,
    decision_tokens: set[str],
    downstream_tokens: set[str],
    policy_fields: set[str] | None = None,
    max_atoms: int = 6,
) -> list[dict[str, Any]]:
    """Stage 2: decompose a span's output into atomic fields, list items, or sentences.

    Each atom carries a relevance score, ``policy_relevant`` flag (when a ``Policy`` is
    supplied), and a ready-to-apply write-locked ablation override payload.
    """
    out = span.output
    pfields = policy_fields or set()
    atoms: list[dict[str, Any]] = []

    if isinstance(out, dict) and out:
        for key, val in out.items():
            key_lower = str(key).lower()
            atom_tokens = _extract_tokens({key: val})
            dec_hits = sorted(atom_tokens & decision_tokens)
            down_hits = sorted(atom_tokens & downstream_tokens)
            is_policy_field = key_lower in pfields
            raw_score = (
                len(dec_hits) * 0.45
                + len(down_hits) * 0.25
                + (0.35 if is_policy_field else 0.0)
                + (0.15 if val not in (None, "", [], {}) else 0.0)
            )
            ablated = {k: deepcopy(v) for k, v in out.items() if k != key}
            atoms.append(
                {
                    "atom_id": f"{span.id}:field:{key}",
                    "kind": "field",
                    "label": str(key),
                    "preview": _preview(val),
                    "score": round(min(1.0, raw_score), 3),
                    "policy_relevant": is_policy_field,
                    "matched_terms": (dec_hits + [t for t in down_hits if t not in dec_hits])[:5],
                    "ablation_override": {span.id: {"output": ablated}},
                }
            )
    elif isinstance(out, list) and out:
        for idx, item in enumerate(out[:20]):
            atom_tokens = _extract_tokens(item)
            dec_hits = sorted(atom_tokens & decision_tokens)
            down_hits = sorted(atom_tokens & downstream_tokens)
            is_policy_item = bool(atom_tokens & pfields)
            rank_bonus = max(0.0, 0.2 - idx * 0.03)
            raw_score = (
                len(dec_hits) * 0.45
                + len(down_hits) * 0.25
                + (0.25 if is_policy_item else 0.0)
                + rank_bonus
            )
            ablated = [deepcopy(el) for i, el in enumerate(out) if i != idx]
            atoms.append(
                {
                    "atom_id": f"{span.id}:doc:{idx}",
                    "kind": "document",
                    "label": f"item[{idx}] (rank #{idx + 1})",
                    "preview": _preview(item),
                    "score": round(min(1.0, raw_score), 3),
                    "policy_relevant": is_policy_item,
                    "matched_terms": (dec_hits + [t for t in down_hits if t not in dec_hits])[:5],
                    "ablation_override": {span.id: {"output": ablated}},
                }
            )
    elif isinstance(out, str) and out.strip():
        parts = [p.strip() for p in _SENTENCE_SPLIT_RE.split(out.strip()) if p.strip()]
        if len(parts) > 1:
            for idx, sentence in enumerate(parts[:20]):
                atom_tokens = _extract_tokens(sentence)
                dec_hits = sorted(atom_tokens & decision_tokens)
                down_hits = sorted(atom_tokens & downstream_tokens)
                is_policy_sent = bool(atom_tokens & pfields)
                raw_score = (
                    len(dec_hits) * 0.45
                    + len(down_hits) * 0.25
                    + (0.25 if is_policy_sent else 0.0)
                    + 0.1
                )
                remaining = " ".join(p for i, p in enumerate(parts) if i != idx)
                atoms.append(
                    {
                        "atom_id": f"{span.id}:sent:{idx}",
                        "kind": "sentence",
                        "label": f"sentence[{idx}]",
                        "preview": _preview(sentence),
                        "score": round(min(1.0, raw_score), 3),
                        "policy_relevant": is_policy_sent,
                        "matched_terms": (dec_hits + [t for t in down_hits if t not in dec_hits])[:5],
                        "ablation_override": {span.id: {"output": remaining}},
                    }
                )
        else:
            atom_tokens = _extract_tokens(out)
            dec_hits = sorted(atom_tokens & decision_tokens)
            down_hits = sorted(atom_tokens & downstream_tokens)
            is_policy_scalar = bool(atom_tokens & pfields)
            raw_score = (
                len(dec_hits) * 0.5
                + len(down_hits) * 0.25
                + (0.25 if is_policy_scalar else 0.0)
                + 0.2
            )
            atoms.append(
                {
                    "atom_id": f"{span.id}:scalar:0",
                    "kind": "scalar",
                    "label": "output value",
                    "preview": _preview(out),
                    "score": round(min(1.0, raw_score), 3),
                    "policy_relevant": is_policy_scalar,
                    "matched_terms": (dec_hits + [t for t in down_hits if t not in dec_hits])[:5],
                    "ablation_override": {span.id: {"output": ""}},
                }
            )

    atoms.sort(key=lambda a: (-a["score"], a["label"]))
    return atoms[: max(1, max_atoms)]


def _solve_linear(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    """Solve Ax = b via Gaussian elimination with partial pivoting (zero external deps)."""
    n = len(rhs)
    aug = [list(matrix[i]) + [rhs[i]] for i in range(n)]
    for col in range(n):
        pivot_row = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot_row][col]) < 1e-12:
            continue
        aug[col], aug[pivot_row] = aug[pivot_row], aug[col]
        pivot = aug[col][col]
        for j in range(col, n + 1):
            aug[col][j] /= pivot
        for r in range(n):
            if r == col:
                continue
            factor = aug[r][col]
            if factor != 0.0:
                for j in range(col, n + 1):
                    aug[r][j] -= factor * aug[col][j]
    return [aug[i][n] for i in range(n)]


def walsh_banzhaf_degree2(
    n_features: int,
    samples: Sequence[tuple[Sequence[int], float]],
    *,
    ridge: float = 1e-6,
) -> dict[str, Any]:
    """Fit a degree-2 pseudo-Boolean Walsh-Hadamard model & convert to Banzhaf indices.

    Based on Grabisch, Marichal & Roubens (2000), *Equivalent Representations of Set Functions*
    (Math. Oper. Res. 25(2), Section 7): maps removal masks ``d_i in {0, 1}`` to Walsh
    coordinates ``z_i = 1 - 2*d_i in {-1, +1}``, fits global L2 least-squares coefficients
    ``[w_0, w_i, w_ij]``, and converts linearly to Banzhaf main effects ``I_B({i}) = 2*w_i``
    and pairwise interaction indices ``I_B({i,j}) = 4*w_ij``.
    """
    if n_features < 1:
        raise ValueError("n_features must be >= 1")
    if not samples:
        raise ValueError("Supply at least one (mask, value) sample")

    pairs = list(combinations(range(n_features), 2))
    p = 1 + n_features + len(pairs)

    def _basis(mask: Sequence[int]) -> list[float]:
        if len(mask) != n_features:
            raise ValueError(f"Expected mask of length {n_features}, got {len(mask)}")
        z = [1.0 - 2.0 * float(bit) for bit in mask]
        row = [1.0, *z]
        for i, j in pairs:
            row.append(z[i] * z[j])
        return row

    rows = [_basis(mask) for mask, _ in samples]
    ys = [float(val) for _, val in samples]

    xtx = [[0.0] * p for _ in range(p)]
    xty = [0.0] * p
    for row, y in zip(rows, ys):
        for a in range(p):
            xty[a] += row[a] * y
            ra = row[a]
            for b in range(p):
                xtx[a][b] += ra * row[b]
    for a in range(p):
        xtx[a][a] += ridge

    weights = _solve_linear(xtx, xty)
    preds = [sum(w * r for w, r in zip(weights, row)) for row in rows]
    mean_y = sum(ys) / len(ys)
    ss_tot = sum((y - mean_y) ** 2 for y in ys)
    ss_res = sum((y - pr) ** 2 for y, pr in zip(ys, preds))
    r2 = 1.0 if ss_tot < 1e-12 else max(0.0, round(1.0 - ss_res / ss_tot, 4))

    return {
        "protocol": "walsh-banzhaf-degree2-v1",
        "reference": "Grabisch, Marichal & Roubens (2000), Math. Oper. Res. 25(2)",
        "intercept": round(weights[0], 4),
        "main_effects": [round(2.0 * weights[1 + i], 4) for i in range(n_features)],
        "pairwise_interactions": [
            {
                "pair": [i, j],
                "banzhaf_interaction": round(4.0 * weights[1 + n_features + idx], 4),
            }
            for idx, (i, j) in enumerate(pairs)
        ],
        "r2": r2,
    }


def _combine_atom_ablation(span: SpanRecord, atom_a: dict[str, Any], atom_b: dict[str, Any]) -> Any | None:
    """Build a joint output removing both ``atom_a`` and ``atom_b`` from ``span.output``."""
    out = span.output
    if isinstance(out, dict) and atom_a["kind"] == "field" and atom_b["kind"] == "field":
        drop = {atom_a["label"], atom_b["label"]}
        return {k: deepcopy(v) for k, v in out.items() if k not in drop}
    if isinstance(out, list) and atom_a["kind"] == "document" and atom_b["kind"] == "document":
        idx_a = int(atom_a["atom_id"].rsplit(":", 1)[-1])
        idx_b = int(atom_b["atom_id"].rsplit(":", 1)[-1])
        return [deepcopy(el) for i, el in enumerate(out) if i not in (idx_a, idx_b)]
    if isinstance(out, str) and atom_a["kind"] == "sentence" and atom_b["kind"] == "sentence":
        parts = [p.strip() for p in _SENTENCE_SPLIT_RE.split(out.strip()) if p.strip()]
        idx_a = int(atom_a["atom_id"].rsplit(":", 1)[-1])
        idx_b = int(atom_b["atom_id"].rsplit(":", 1)[-1])
        return " ".join(p for i, p in enumerate(parts) if i not in (idx_a, idx_b))
    return None


def attribute_action(
    run_or_id: RunRecord | str,
    *,
    store: ExecutionStore | None = None,
    agent_fn: Callable[[], Any] | None = None,
    policy: Policy | Mapping[str, Any] | None = None,
    max_components: int = 5,
    max_atoms: int = 6,
    run_counterfactuals: bool = False,
    interactions: bool = False,
    unsafe_in_process: bool = False,
) -> dict[str, Any]:
    """Run two-stage Component -> Field/Doc/Sentence attribution on ANY recorded run.

    Accepts a ``RunRecord`` directly or a ``run_id`` + ``store``, plus an optional ``Policy``
    (or shorthand dict) to highlight policy-referenced fields and track policy verdict changes
    during write-locked counterfactual ablations (0 live writes).
    """
    run = resolve_run(run_or_id, store)
    active_policy = coerce_optional_policy(policy)
    pfields = _policy_fields(active_policy)
    ordered = sorted(run.spans, key=lambda s: s.seq)
    decision_tokens = _extract_tokens(run.decision)
    evidence_tokens = _extract_tokens(run.evidence) if run.evidence else set()
    model_spans = [s for s in ordered if s.kind == "model"]
    last_model_seq = model_spans[-1].seq if model_spans else (ordered[-1].seq + 1 if ordered else 0)

    components: list[dict[str, Any]] = []
    for span in ordered:
        if span.effect in ("write", "external") or span.status == "blocked":
            continue
        out_tokens = _extract_tokens(span.output) | _extract_tokens(span.context)
        downstream_models = [m for m in model_spans if m.seq > span.seq]
        downstream_tokens: set[str] = set()
        for m in downstream_models:
            downstream_tokens |= _extract_tokens(m.input) | _extract_tokens(m.context)

        dec_overlap = sorted(out_tokens & decision_tokens)
        down_overlap = sorted(out_tokens & downstream_tokens)
        ev_overlap = sorted(out_tokens & evidence_tokens)
        pol_overlap = sorted(out_tokens & pfields) if pfields else []

        score = 0.0
        reasons: list[str] = []
        if span.kind == "retrieval" or span.effect == "read":
            score += 0.2
            reasons.append("upstream context boundary")
        elif span.kind == "model":
            score += 0.15
            reasons.append("decision synthesis step")

        if pol_overlap:
            score += min(0.4, 0.2 * len(pol_overlap))
            reasons.append(f"supplies policy fields ({', '.join(pol_overlap[:3])})")
        if dec_overlap:
            score += min(0.4, 0.18 * len(dec_overlap))
            reasons.append(f"shares decision terms ({', '.join(dec_overlap[:3])})")
        if down_overlap:
            score += min(0.35, 0.12 * len(down_overlap))
            reasons.append(f"fed into downstream model input ({', '.join(down_overlap[:3])})")
        if ev_overlap:
            score += min(0.2, 0.08 * len(ev_overlap))
            reasons.append(f"overlaps recorded evidence ({', '.join(ev_overlap[:3])})")
        if span.seq < last_model_seq and downstream_models:
            score += 0.08

        atoms = decompose_span_atoms(
            span,
            decision_tokens=decision_tokens,
            downstream_tokens=downstream_tokens,
            policy_fields=pfields,
            max_atoms=max_atoms,
        )

        components.append(
            {
                "span_id": span.id,
                "seq": span.seq,
                "name": span.name,
                "kind": span.kind,
                "effect": span.effect,
                "phase": classify_span_phase(span),
                "influence_score": round(min(1.0, score), 3),
                "reasons": reasons or ["recorded upstream step"],
                "atoms": atoms,
            }
        )

    components.sort(key=lambda c: (-c["influence_score"], c["seq"]))
    top_components = components[: max(1, max_components)]

    counterfactual_trials: list[dict[str, Any]] = []
    pairwise_interactions: list[dict[str, Any]] = []
    walsh_summary: dict[str, Any] | None = None
    if run_counterfactuals and store is not None and agent_fn is not None and top_components:
        lead = top_components[0]
        lead_span = next((s for s in ordered if s.id == lead["span_id"]), None)
        base_policy_status = active_policy.evaluate_run(run)["status"] if active_policy else None
        tested_atoms = lead["atoms"][: (4 if interactions else 3)]
        single_kept: list[float] = []
        for atom in tested_atoms:
            override = atom.get("ablation_override")
            if not override:
                single_kept.append(1.0)
                continue
            forked = fork_run(
                store,
                run.id,
                from_span=lead["span_id"],
                agent_fn=agent_fn,
                overrides=override,
                allow_side_effects=False,
                unsafe_in_process=unsafe_in_process,
            )
            flipped = forked.decision != run.decision
            fork_policy_status = active_policy.evaluate_run(forked)["status"] if active_policy else None
            policy_flipped = (
                base_policy_status is not None
                and fork_policy_status is not None
                and fork_policy_status != base_policy_status
            )
            blocked = blocked_write_count(forked)
            single_kept.append(0.0 if (flipped or policy_flipped) else 1.0)
            atom["counterfactual_verified"] = True
            atom["flipped_decision"] = flipped
            atom["fork_run_id"] = forked.id
            atom["fork_decision"] = forked.decision
            atom["blocked_writes"] = blocked
            if fork_policy_status is not None:
                atom["fork_policy_status"] = fork_policy_status
                atom["flipped_policy"] = policy_flipped
            if flipped or policy_flipped:
                atom["score"] = 1.0
            counterfactual_trials.append(
                {
                    "span_id": lead["span_id"],
                    "seq": lead["seq"],
                    "atom_id": atom["atom_id"],
                    "label": atom["label"],
                    "fork_run_id": forked.id,
                    "original_decision": run.decision,
                    "fork_decision": forked.decision,
                    "flipped_decision": flipped,
                    "fork_policy_status": fork_policy_status,
                    "flipped_policy": policy_flipped,
                    "blocked_writes": blocked,
                }
            )

        # Optional degree-2 Walsh/Banzhaf pairwise interaction check (Grabisch, Marichal & Roubens, 2000)
        # exposes redundant-evidence backups (OR-gates) and joint drivers (AND-gates) missed by leave-one-out.
        if interactions and lead_span is not None and len(tested_atoms) >= 2:
            k = len(tested_atoms)
            samples: list[tuple[list[int], float]] = [([0] * k, 1.0)]
            for idx in range(k):
                mask = [1 if m == idx else 0 for m in range(k)]
                samples.append((mask, single_kept[idx]))

            pair_meta: list[dict[str, Any]] = []
            for i, j in combinations(range(k), 2):
                joint_out = _combine_atom_ablation(lead_span, tested_atoms[i], tested_atoms[j])
                if joint_out is None:
                    continue
                forked_pair = fork_run(
                    store,
                    run.id,
                    from_span=lead["span_id"],
                    agent_fn=agent_fn,
                    overrides={lead["span_id"]: {"output": joint_out}},
                    allow_side_effects=False,
                    unsafe_in_process=unsafe_in_process,
                )
                pair_flipped = forked_pair.decision != run.decision
                pair_pol = active_policy.evaluate_run(forked_pair)["status"] if active_policy else None
                pair_pol_flipped = (
                    base_policy_status is not None
                    and pair_pol is not None
                    and pair_pol != base_policy_status
                )
                y_pair = 0.0 if (pair_flipped or pair_pol_flipped) else 1.0
                mask = [1 if m in (i, j) else 0 for m in range(k)]
                samples.append((mask, y_pair))

                # Discrete pairwise interaction: delta > 0 => redundant backup pair (OR-gate),
                # delta < 0 => joint/synergistic requirement (AND-gate).
                delta = (1.0 - y_pair) - (1.0 - single_kept[i]) - (1.0 - single_kept[j])
                relation = (
                    "redundant_pair"
                    if delta > 0.0
                    else "joint_pair"
                    if delta < 0.0
                    else "independent"
                )
                pair_meta.append(
                    {
                        "pair": [tested_atoms[i]["label"], tested_atoms[j]["label"]],
                        "indices": [i, j],
                        "relation": relation,
                        "discrete_interaction": round(delta, 4),
                        "flipped_together": pair_flipped or pair_pol_flipped,
                        "fork_run_id": forked_pair.id,
                        "blocked_writes": blocked_write_count(forked_pair),
                    }
                )

            if pair_meta:
                walsh_summary = walsh_banzhaf_degree2(k, samples)
                banzhaf_by_pair = {
                    tuple(item["pair"]): item["banzhaf_interaction"]
                    for item in walsh_summary["pairwise_interactions"]
                }
                for item in pair_meta:
                    item["banzhaf_interaction"] = banzhaf_by_pair.get(tuple(item["indices"]), 0.0)
                    del item["indices"]
                pairwise_interactions = sorted(
                    pair_meta,
                    key=lambda x: (-abs(x["discrete_interaction"]), -abs(x["banzhaf_interaction"])),
                )

        lead["atoms"].sort(
            key=lambda a: (
                -(1 if a.get("flipped_decision") or a.get("flipped_policy") else 0),
                -a["score"],
                a["label"],
            )
        )

    return {
        "protocol": "two-stage-agentic-attribution-v1",
        "reference": "arXiv:2601.15075",
        "run_id": run.id,
        "decision": run.decision,
        "evidence_status": run.evidence_status,
        "mode": "counterfactual" if counterfactual_trials else "structural",
        "components": top_components,
        "counterfactual_trials": counterfactual_trials,
        "pairwise_interactions": pairwise_interactions,
        "walsh_banzhaf": walsh_summary,
    }
