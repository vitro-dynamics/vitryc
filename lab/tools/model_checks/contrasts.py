"""Verify logged variants against the frozen roster. Never infer a pass from a missing row."""

import json
from math import isfinite

from .localize import LABELS, WORDS, attempts, panel, predict


def batches(raw, plan):
    events = iter(map(json.loads, raw.splitlines()))
    results = {}
    costs = {}
    for variant, rows in plan:
        specs = list(attempts(rows, variant))
        starts = [next(events, None) for _ in specs]
        ends = [next(events, None) for _ in specs]
        if not all(starts + ends) or variant in results:
            raise ValueError("Incomplete or repeated variant")
        for spec, a, b in zip(specs, starts, ends):
            if (
                a != dict(kind="start", time=a["time"], **spec)
                or b["id"] != a["id"]
                or b["kind"] != "finish"
                or b["time"] < a["time"]
                or len(b["logits"]) != 3
                or not all(map(isfinite, b["logits"]))
                or b["batch_seconds"] != ends[0]["batch_seconds"]
            ):
                raise ValueError("Mismatched start, outcome or logits")
        results[variant] = [e["logits"] for e in ends]
        costs[variant] = dict(
            planned=len(rows),
            started=len(starts),
            finished=len(ends),
            failed=0,
            retried=0,
            missing=0,
            input_tokens=sum(e["input_tokens"] for e in ends),
            seconds=round(ends[0]["batch_seconds"], 3),
            hosted_usd=0,
        )
    if next(events, None) is not None:
        raise ValueError("Unexpected extra attempts")
    return results, costs


def margin(scores, label):
    index = LABELS.index(label)
    return scores[index] - max(z for j, z in enumerate(scores) if j != index)


def screen(raw):
    results, costs = batches(raw, [(w, panel(w)) for w in WORDS])
    rows = panel("hold")
    errors = {
        w: [r["id"] for r, z in zip(rows, scores) if predict(z) != r["label"]]
        for w, scores in results.items()
    }
    targets = [r["id"] for r in rows if r["id"].endswith("-target")]
    choice = None
    if errors["hold"] == targets:
        choice = next((w for w in WORDS[1:] if not errors[w]), None)
    return dict(
        selected=choice,
        errors=errors,
        accounting=costs,
        margins={
            w: [round(margin(z, "B"), 4) for r, z in zip(rows, scores) if r["id"] in targets]
            for w, scores in results.items()
        },
    )
