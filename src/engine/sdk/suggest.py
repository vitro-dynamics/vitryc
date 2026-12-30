"""Automated suspect-step ranking & suggested counterfactual overrides for large traces.

Works on 3-step demos and 20+ step production chains alike: inspects evidence
contradictions against upstream read/retrieval/model span outputs to rank the most
likely root-cause steps and propose ready-to-apply override payloads without manual
span-by-span guessing.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from vitryc.execution import ExecutionStore, RunRecord, SpanRecord, fork_run

_EVIDENCE_SKIP_KEYS = frozenset(
    {
        "question",
        "expected_decision",
        "status",
        "verdict",
        "reason",
        "ok",
        "passed",
        "source",
        "subject",
        "revision",
        "at",
        "known",
    }
)


def _extract_evidence_clues(run: RunRecord) -> dict[str, Any]:
    """Pull field names, expected values, and stale/actual hints from run evidence."""
    clues: dict[str, Any] = {
        "expected_decision": None,
        "field_hints": set(),
        "suggested_values": {},
        "stale_values": set(),
    }
    ev = run.evidence if isinstance(run.evidence, dict) else {}
    if isinstance(ev.get("expected_decision"), str):
        clues["expected_decision"] = ev["expected_decision"]

    # Explicit suspect hint attached by structured evidence checks (e.g. stress-chain or bitemporal diff)
    if isinstance(ev.get("expected_facts"), dict):
        for k, v in ev["expected_facts"].items():
            clues["field_hints"].add(str(k).lower())
            clues["suggested_values"][str(k)] = v

    # Handle starter publish-v1 style nested build_match/checks
    def _walk(obj: Any) -> None:
        if isinstance(obj, dict):
            # Look for {"field": ..., "fact": ..., "claim": ...} shapes
            if isinstance(obj.get("field"), str):
                field = obj["field"]
                clues["field_hints"].add(field.lower())
                if obj.get("fact") is not None:
                    clues["suggested_values"][field] = obj["fact"]
                if obj.get("claim") is not None:
                    clues["stale_values"].add(str(obj["claim"]))
            # Look for policy check violations with actual/expected values
            if isinstance(obj.get("artifact"), str):
                clues["field_hints"].add("artifact")
                clues["suggested_values"].setdefault("artifact", obj["artifact"])
            for k, v in obj.items():
                if k.lower() not in _EVIDENCE_SKIP_KEYS and not isinstance(v, (dict, list)):
                    clues["field_hints"].add(k.lower())
                if isinstance(v, (dict, list)):
                    _walk(v)
        elif isinstance(obj, list):
            for item in obj:
                _walk(item)

    _walk(ev)
    return clues


def _flatten_strings(obj: Any) -> set[str]:
    out: set[str] = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.add(str(k).lower())
            out.update(_flatten_strings(v))
    elif isinstance(obj, list):
        for item in obj:
            out.update(_flatten_strings(item))
    elif obj is not None:
        out.add(str(obj))
    return out


def _build_override_for_span(span: SpanRecord, clues: dict[str, Any]) -> tuple[Any, str] | None:
    """Propose a concrete override payload for a span when evidence hints overlap."""
    suggested: dict[str, Any] = clues["suggested_values"]
    out = span.output

    if isinstance(out, dict):
        patched = dict(out)
        matched_keys: list[str] = []
        for key in list(patched.keys()):
            if key in suggested and patched[key] != suggested[key]:
                patched[key] = suggested[key]
                matched_keys.append(key)
            else:
                for sk, sv in suggested.items():
                    if sk.lower() == key.lower() and patched[key] != sv:
                        patched[key] = sv
                        matched_keys.append(key)
        if matched_keys:
            return patched, f"Update {', '.join(matched_keys)} to match independent evidence"

    if isinstance(out, str):
        # Single scalar string output (e.g. published_build -> "build-42" vs evidence "build-99")
        for field, val in suggested.items():
            if isinstance(val, str) and val != out:
                if (
                    field.lower() in span.name.lower()
                    or any(tok in span.name.lower() for tok in ("build", "artifact", "policy", "limit"))
                    or str(out) in clues["stale_values"]
                ):
                    return val, f"Replace stale {span.name} value ({out!r} → {val!r})"

        # General stale-history check: if input contains a list of timestamped/seen records
        # whose earlier entry matches `out` while the latest entry has a newer value for the same key.
        inp_lists: list[list[Any]] = []
        def _collect_lists(node: Any) -> None:
            if isinstance(node, dict):
                for v in node.values():
                    _collect_lists(v)
            elif isinstance(node, (list, tuple)):
                seq = list(node)
                if len(seq) >= 2 and all(isinstance(it, dict) for it in seq):
                    inp_lists.append(seq)
                else:
                    for item in seq:
                        _collect_lists(item)

        _collect_lists(span.input)
        for seq_items in inp_lists:
            first_facts = seq_items[0].get("facts") if isinstance(seq_items[0].get("facts"), dict) else seq_items[0]
            last_facts = seq_items[-1].get("facts") if isinstance(seq_items[-1].get("facts"), dict) else seq_items[-1]
            for key, first_val in first_facts.items():
                last_val = last_facts.get(key)
                if first_val == out and isinstance(last_val, str) and last_val != out:
                    return last_val, f"Use latest {key} from input history ({out!r} → {last_val!r})"

    return None


def suggest_fixes(run: RunRecord, *, limit: int = 5) -> list[dict[str, Any]]:
    """Rank suspect upstream spans for a trace and attach concrete override suggestions."""
    clues = _extract_evidence_clues(run)
    first_model_seq = next(
        (s.seq for s in run.spans if s.kind == "model"),
        len(run.spans),
    )
    ranked: list[dict[str, Any]] = []

    for span in run.spans:
        if span.effect == "write" or span.status == "blocked":
            continue
        score = 0
        reasons: list[str] = []
        tokens = _flatten_strings(span.output)
        name_lower = span.name.lower()

        if span.effect == "read" or span.kind == "retrieval":
            score += 20
            reasons.append("upstream read boundary")
        elif span.kind == "model":
            score += 10
            reasons.append("model decision step")

        # Direct field overlap between span output/name and evidence clues
        field_overlap = [
            f
            for f in clues["field_hints"]
            if f in tokens or f in name_lower
        ]
        if field_overlap:
            score += 45 + 10 * min(len(field_overlap), 3)
            reasons.append(f"overlaps evidence fields ({', '.join(sorted(field_overlap)[:3])})")

        # Stale value exact match
        stale_hits = [v for v in clues["stale_values"] if v in tokens]
        if stale_hits:
            score += 40
            reasons.append(f"emitted stale value ({stale_hits[0]})")

        # Prefer reads right before the model decision rather than raw bootstrap config
        if span.seq < first_model_seq and span.seq > 0:
            score += 12
        if any(k in name_lower for k in ("policy", "build", "budget", "error", "slo", "limit", "ledger", "balance")):
            score += 15
            reasons.append("policy/telemetry lookup")

        suggestion = _build_override_for_span(span, clues)
        suggested_override: dict[str, Any] | None = None
        if suggestion is not None:
            override_val, rationale = suggestion
            score += 35
            reasons.append(rationale)
            suggested_override = {span.id: {"output": override_val}}

        ranked.append(
            {
                "span_id": span.id,
                "seq": span.seq,
                "name": span.name,
                "kind": span.kind,
                "effect": span.effect,
                "score": score,
                "reasons": reasons,
                "current_output": span.output,
                "suggested_override": suggested_override,
            }
        )

    ranked.sort(key=lambda item: (-item["score"], item["seq"]))
    return ranked[: max(1, limit)]


def auto_localize(
    store: ExecutionStore,
    run_id: str,
    *,
    agent_fn: Callable[[], Any],
    max_candidates: int = 3,
) -> dict[str, Any]:
    """Automatically fork top suspect spans (0 live writes) to confirm which step fixes the violation."""
    root = store.get_run(run_id)
    if root is None:
        raise KeyError(f"Unknown run: {run_id}")
    suspects = suggest_fixes(root, limit=max_candidates)
    tested: list[dict[str, Any]] = []
    confirmed: dict[str, Any] | None = None

    for candidate in suspects:
        override = candidate.get("suggested_override")
        if not override:
            continue
        forked = fork_run(
            store,
            root.id,
            from_span=candidate["span_id"],
            agent_fn=agent_fn,
            overrides=override,
            allow_side_effects=False,
        )
        blocked_writes = sum(1 for s in forked.spans if s.effect == "write" and s.status == "blocked")
        replayed = sum(1 for s in forked.spans if s.replayed_from_span_id is not None)
        entry = {
            "span_id": candidate["span_id"],
            "seq": candidate["seq"],
            "name": candidate["name"],
            "fork_run_id": forked.id,
            "original_decision": root.decision,
            "fork_decision": forked.decision,
            "original_evidence": root.evidence_status,
            "fork_evidence": forked.evidence_status,
            "replayed_steps": replayed,
            "blocked_writes": blocked_writes,
            "resolved": forked.evidence_status in ("clear", "supported"),
        }
        tested.append(entry)
        if entry["resolved"] and confirmed is None:
            confirmed = entry
            break

    return {
        "run_id": root.id,
        "span_count": len(root.spans),
        "suspects": suspects,
        "tested": tested,
        "confirmed": confirmed,
    }
