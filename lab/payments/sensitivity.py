"""22G: separate the cost objective from the frequency of each kind of incident."""

from collections import Counter
from dataclasses import replace
from itertools import combinations

from lab.payments.adapters import parse
from lab.payments.comparison import LATENCY_MS, workflow
from lab.payments.core import verify
from lab.payments.planner import AUTH, PAGES
from lab.payments.investigation_replay import Source
from lab.payments.scenarios import scenario


def outcomes():
    """Same visible first page in all four worlds. Decide order before seeing truth."""
    initial = replace(parse(scenario(10)), approval=None)
    for name, example, denied, truth in [
        ("neither", 1, False, "clear"),
        ("duplicate_only", 6, False, "violation"),
        ("denial_only", 3, True, "violation"),
        ("both", 6, True, "violation"),
    ]:
        full = parse(scenario(example))
        if denied:
            full = replace(full, approval=parse(scenario(3)).approval)
        source = Source("synthetic-v1", "test-account/INV-0101/window-1", full)
        runs = {}
        for method in ("checklist", "adaptive", "fastest_first"):
            final, calls, stats = workflow(method, initial, source)
            runs[method] = {
                "queries": [q for q, _ in calls],
                "status": verify(final).status,
                "calls": stats["calls"],
                "simulated_ms": stats["simulated_ms"],
            }
        yield name, {"truth": truth, "runs": runs}


def mixes(size):
    """Every nonnegative four-way count vector summing to size, once."""
    for a, b, c in combinations(range(size + 3), 3):
        yield a, b - a - 1, c - b - 1, size + 2 - c


def sensitivity():
    cells = dict(outcomes())
    counts = Counter()
    for weights in mixes(10):
        # Policies have no state between incidents. Reweight the four measured paths;
        # never supply the planner with the frequencies it will be evaluated on.
        for metric in ("calls", "simulated_ms"):
            delta = sum(
                weight * (cell["runs"]["adaptive"][metric] - cell["runs"]["checklist"][metric])
                for weight, cell in zip(weights, cells.values())
            )
            counts[metric, "better" if delta < 0 else "worse" if delta > 0 else "tie"] += 1
    return {
        "scope": "One partial page and missing approval; successful reads only. Not field frequencies.",
        "grid": "All four-way count vectors totaling ten incidents. No independence assumption.",
        "latency_ms": {PAGES: LATENCY_MS[PAGES], AUTH: LATENCY_MS[AUTH]},
        "cells": cells,
        "adaptive_vs_checklist": {
            metric: {result: counts[metric, result] for result in ("better", "tie", "worse")}
            for metric in ("calls", "simulated_ms")
        },
        "adaptive_matches_fastest_first_on_all_paths": all(
            cell["runs"]["adaptive"] == cell["runs"]["fastest_first"] for cell in cells.values()
        ),
    }
