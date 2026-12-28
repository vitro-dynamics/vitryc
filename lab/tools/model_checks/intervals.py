"""All contiguous subwindows of the study 95 region; preregistered shortest-set replication."""

from pathlib import Path
import argparse
from . import groups as g

INTERVALS = {f"b{i}-{j}": frozenset(range(i, j + 1)) for i in range(16, 24) for j in range(i, 24)}
FRESH = (5173, 8264)
ROOT = g.ROOT.parent / "intervals-101"
ENDPOINTS = dict(native=None, identity=frozenset(), full=g.ALL)


def finalists(results):
    rows = g.paired(g.SEED)
    choices = [
        k for k in INTERVALS if g.stats(rows, results, k) == {"exchanges": 8, "control_errors": 0}
    ]
    length = min(len(INTERVALS[k]) for k in choices)
    return [k for k in choices if len(INTERVALS[k]) == length]


def sites(selected):
    return list(dict.fromkeys(["b16-23", *selected]))


def tests(selected):
    groups = {k: INTERVALS[k] for k in sites(selected)}
    return {**groups, **{"except-" + k: g.ALL - v for k, v in groups.items()}}


def run(runner, split, amounts, selected=None):
    rows = g.paired(amounts)
    batch = runner.encode(rows)
    stop = g.split_prefix(batch)
    scores = {"native": runner.measure(rows, split + "/native", batch, capture=True)}
    prefix = g.prefix_cache(runner.cache, stop, len(g.ALL))

    def measure(name, layers):
        suffix = dict(
            input_ids=batch["input_ids"][:, stop:],
            attention_mask=batch["attention_mask"],
            past_key_values=g.exchange_cache(prefix, layers, layers),
        )
        scores[name] = runner.measure(rows, split + "/" + name, suffix)
        print(split, name, flush=True)

    for name, mask in ENDPOINTS.items():
        if mask is not None:
            measure(name, mask)
    g.check_endpoints(scores, g.discovery_labels() if selected is None else None)
    if selected is None:
        for k, v in INTERVALS.items():
            measure(k, v)
        selected = finalists(scores)
        for k in selected:
            measure("except-" + k, g.ALL - INTERVALS[k])
    else:
        for k, v in tests(selected).items():
            measure(k, v)
    return selected


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    with parser.parse_args().log.open("x") as stream:
        runner = g.Runner(stream)
        selected = run(runner, "discovery", g.SEED)
        run(runner, "replication", FRESH, selected)
